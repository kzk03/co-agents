"""人が自分で commit したセッションの判定(DDD1・DDD2 で共通、2026-12-02 改訂、2026-12-07 改訂)。

checkpoint(commit のあるもの)ごとに、結びつく全セッションを見る。
  人の commit の checkpoint = 結びつくどのセッションでもエージェントの commit が通っておらず、commit に bot・エージェントの印も無い
                             (結びつくセッションが 1 つでもツール呼び出しの表に無ければ、分からないので除く)
セッションごとに:
  commit が起きた = 人の commit の checkpoint に結びつく か、エージェントの commit が通った
  self(人が自分で commit した)= 人の commit の checkpoint に結びつき、そのセッションのエージェントの commit が 0

2026-12-07 改訂(YYY3): エージェントの commit の数え方を変えた。
  前: action = 'git_commit' の呼び出しだけ。pipeline/tool_calls.py(lib/actions.classify_command)は 1 つのコマンドの最も重い行為 1 つだけを
      action にするので、「git commit ... && git push」は git_push になり、その中の commit を数えていなかった(Claude Code で 8,594 呼び出し)。
  後(既定、chained=True): action = 'git_commit' に加え、Bash のコマンドを lib/agent_shell.actions_of_command で区切り(&&・;・| など)ごとに分類し、
      どこかに git_commit があればエージェントの commit とする(outcome はその呼び出しの outcome)。
  差: エージェントの commit を見落としていたセッション・checkpoint が人の commit から外れる。
      analyses/generalize/other_agents.py の数え直しでは self 15.3% → 14.4%(Claude Code)。
  直す前の挙動は sessions(con, chained=False)。直す前のファイルは backups/lib_history/self_commit_2026-12-07.py。
"""
import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_shell import actions_of_command  # noqa: E402

BOT = r"(?i)\bbot\b|\[bot\]|github-actions|copilot|codex|cursor|co-authored-by:\s*claude|generated with \[?claude|claude code|noreply@anthropic"


def agent_commit_calls(con, chained=True):
    """セッションごとのエージェントの commit の呼び出し数: ok(通った)・n(全部)・v(止められた・中断)。"""
    if not chained:
        return con.sql("""select session_id, any_value(user_id) user_id, min(timestamp) st,
                                 sum((action = 'git_commit' and outcome = 'ok')::int) ok, sum((action = 'git_commit')::int) n,
                                 sum((action = 'git_commit' and outcome in ('rejected','interrupted'))::int) v
                          from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1""").df()
    base = con.sql("""select session_id, any_value(user_id) user_id, min(timestamp) st
                      from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1""").df()
    c = con.sql("""select session_id, action, tool_name, command, outcome from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and (action = 'git_commit'
                         or (tool_name = 'Bash' and regexp_matches(coalesce(command, ''), '\\bgit\\b') and regexp_matches(coalesce(command, ''), '\\bcommit\\b')))""").df()
    cm = {x: "git_commit" in actions_of_command(x) for x in c.command.dropna().unique()}
    c = c[(c.action == "git_commit") | ((c.tool_name == "Bash") & c.command.map(cm).fillna(False).astype(bool))]
    agg = c.assign(ok=(c.outcome == "ok").astype(int), n=1, v=c.outcome.isin(["rejected", "interrupted"]).astype(int)) \
           .groupby("session_id")[["ok", "n", "v"]].sum().reset_index()
    s = base.merge(agg, on="session_id", how="left")
    s[["ok", "n", "v"]] = s[["ok", "n", "v"]].fillna(0).astype(int)
    return s


def sessions(con=None, chained=True):
    """commit が起きたセッションと self。chained=False で 2026-12-07 改訂前(action = 'git_commit' だけ)の数え方。"""
    con = con or duckdb.connect()
    s = agent_commit_calls(con, chained)
    cp = con.sql("""select checkpoint_pk, unnest(from_json(session_pks, '["VARCHAR"]')) session_id
                    from 'data/swe-chat/checkpoints.parquet' where commit_count > 0""").df()
    cp = cp.merge(s[["session_id", "ok"]], on="session_id", how="left")
    g = cp.groupby("checkpoint_pk").agg(unknown=("ok", lambda x: x.isna().any()), agent=("ok", lambda x: (x.fillna(0) > 0).any()))
    # 2026-12-02 追加: commit の作者名・メッセージに bot・エージェントの印がある checkpoint は人の commit にしない
    # (人の commit としたものの 34% に Co-Authored-By: Claude があった = 記録に結びつかない別のセッションのエージェントの commit)
    marked = set(con.sql(f"""select distinct checkpoint_pk from 'data/swe-chat/commits.parquet'
                             where regexp_matches(coalesce(author_name, '') || ' ' || coalesce(commit_message, ''), '{BOT}')""").df().checkpoint_pk)
    g["marked"] = g.index.isin(marked)
    human = g[~g.unknown & ~g.agent & ~g.marked].index
    hs = set(cp[cp.checkpoint_pk.isin(human)].session_id)
    s["human_cp"] = s.session_id.isin(hs)
    s = s[s.human_cp | (s.ok > 0)].copy()
    s["self"] = s.human_cp & (s.ok == 0)
    s.attrs["human_checkpoints"] = list(human)
    return s

"""人が自分で commit したセッションの判定(DDD1・DDD2 で共通、2026-12-02 改訂)。

checkpoint(commit のあるもの)ごとに、結びつく全セッションを見る。
  人の commit の checkpoint = 結びつくどのセッションでもエージェントの git_commit が通っておらず、commit に bot・エージェントの印も無い
                             (結びつくセッションが 1 つでもツール呼び出しの表に無ければ、分からないので除く)
セッションごとに:
  commit が起きた = 人の commit の checkpoint に結びつく か、エージェントの git_commit が通った
  self(人が自分で commit した)= 人の commit の checkpoint に結びつき、そのセッションのエージェントの git_commit が 0
"""
import duckdb

BOT = r"(?i)\bbot\b|\[bot\]|github-actions|copilot|codex|cursor|co-authored-by:\s*claude|generated with \[?claude|claude code|noreply@anthropic"


def sessions(con=None):
    con = con or duckdb.connect()
    s = con.sql("""select session_id, any_value(user_id) user_id, min(timestamp) st,
                          sum((action = 'git_commit' and outcome = 'ok')::int) ok, sum((action = 'git_commit')::int) n,
                          sum((action = 'git_commit' and outcome in ('rejected','interrupted'))::int) v
                   from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1""").df()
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

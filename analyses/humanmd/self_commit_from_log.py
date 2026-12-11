"""RRR1: commit の記録(checkpoints・commits)を使わず、会話ログに残ったエージェントの git log の出力だけで「人が自分で commit したか」を判定できるか。
何をするか:
  同じセッションの中で、エージェントが打った git log(履歴の先頭から並べるもの。--all・--grep・-S・--author・パス指定は除く)の出力を時刻順に並べ、
  前の出力の先頭の commit が、次の出力の k 番目に現れたら、その上の k 個を「間に増えた commit」とする。
  そのうち、間にエージェントの git commit の結果に出た hash(「[branch abc1234] …」)を除き、間に git pull・fetch・merge・rebase・
  checkout・switch・reset・cherry-pick・am・stash pop が無いときだけ、残った commit を「人が間に commit した」候補とする。
  セッションごとに、候補が 1 つでもあれば log_human。比べられるのは、条件に合う git log が 2 回以上あるセッション。
  正解の代わりに、commit の記録を使った判定(lib/self_commit.py の sessions().self)と突き合わせる。
使ったデータ: data/swe-chat/conversations.parquet(Claude Code の tool_use の command と、同じ tool_call_id の tool_result の content)、
  data/derived/tool_calls_cond.parquet(is_entireio を除くセッション)、lib/self_commit.py。
出力: data/derived/self_commit_from_log.parquet(セッションごと)、self_commit_from_log.csv(突き合わせの表)、
  self_commit_from_log_examples.csv(候補になった commit の行の例)。
再現: pipeline の後に docker compose run --rm -T app python analyses/humanmd/self_commit_from_log.py
  例の抽出は random_state=3。
"""
import re
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from self_commit import sessions  # noqa: E402

con = duckdb.connect()
ok_s = con.sql("select distinct session_id from 'data/derived/tool_calls_cond.parquet' where not is_entireio").df()
con.register("oks", ok_s)
u = con.sql("""select session_id, turn_number t, tool_call_id, command from 'data/swe-chat/conversations.parquet'
               where agent = 'Claude Code' and turn_type = 'tool_use' and command is not null
                 and session_id in (select session_id from oks)
                 and regexp_matches(command, 'git (log|commit|pull|fetch|merge|rebase|checkout|switch|reset|cherry-pick|am|stash pop)')""").df()
con.register("uu", u[["tool_call_id"]])
# 2026-12-03 改訂: エージェントが作った commit の hash は、セッションのすべての tool_result から集める(つないだコマンド・サブエージェントの commit も含む)
ah = con.sql(r"""select session_id, regexp_extract_all(content, '\[[^\]\n]*? ([0-9a-f]{7,40})\]', 1) hs from 'data/swe-chat/conversations.parquet'
                where turn_type = 'tool_result' and session_id in (select session_id from oks) and regexp_matches(content, '\[[^\]\n]*? [0-9a-f]{7,40}\]')""").df()
AH = ah.explode("hs").dropna().groupby("session_id").hs.agg(set).to_dict()
r = con.sql("""select tool_call_id, left(content, 6000) out from 'data/swe-chat/conversations.parquet'
               where turn_type = 'tool_result' and tool_call_id in (select tool_call_id from uu)""").df()
d = u.merge(r, on="tool_call_id", how="left").sort_values(["session_id", "t"])
print(f"git の関係の呼び出し {len(d)}・{d.session_id.nunique()} セッション")

LOG = re.compile(r"(^|&&|;)\s*git log\b(?P<args>[^|&;]*)")
BADARG = re.compile(r"--all|--grep|-S\b|-G\b|--author|--since|--until|\.\.|\s--\s|\s[\w./-]+\.\w+\b|--follow|origin/|--branches|--remotes|--reverse|--stat|-p\b|--patch")
HASHLINE = re.compile(r"^(?:commit\s+)?([0-9a-f]{7,40})\b", re.M)
AGENT_HASH = re.compile(r"\[[^\]\n]*?\s([0-9a-f]{7,40})\]")
MOVE = re.compile(r"git (pull|fetch|merge|rebase|checkout|switch|reset|cherry-pick|am|stash pop)\b")

rows, ex = [], []
for s, g in d.groupby("session_id"):
    logs, events = [], []
    for x in g.itertuples():
        cmd = str(x.command)
        m = LOG.search(cmd)
        if m and not BADARG.search(m.group("args")) and isinstance(x.out, str):
            hs = HASHLINE.findall(x.out)
            if len(hs) >= 2:
                logs.append((x.t, hs, x.out))
        if "git commit" in cmd and isinstance(x.out, str):
            events.append((x.t, "agent", set(AGENT_HASH.findall(x.out))))
        if MOVE.search(cmd) and not cmd.strip().startswith("git log"):
            events.append((x.t, "move", set()))
    cand = []
    for (t1, h1, _), (t2, h2, out2) in zip(logs, logs[1:]):
        top = h1[0]
        k = next((i for i, h in enumerate(h2) if h.startswith(top[:7]) or top.startswith(h[:7])), None)
        if not k:
            continue
        between = [e for e in events if t1 < e[0] < t2]
        if any(e[1] == "move" for e in between):
            continue
        agent_h = set().union(*[e[2] for e in between if e[1] == "agent"]) if between else set()
        agent_h |= AH.get(s, set())  # セッションのどこかでエージェントの commit の結果に出た hash
        new = [h for h in h2[:k] if not any(h.startswith(a[:7]) or a.startswith(h[:7]) for a in agent_h)]
        if new:
            cand += new
            for h in new[:2]:
                line = next((ln for ln in out2.splitlines() if ln.strip().startswith(h) or h in ln), "")
                ex.append(dict(session_id=s, line=line.strip()[:120], agent_commits_between=len(agent_h)))
    rows.append(dict(session_id=s, logs=len(logs), evaluable=len(logs) >= 2, log_human=len(cand) > 0, cand=len(cand)))
L = pd.DataFrame(rows)
L.to_parquet("data/derived/self_commit_from_log.parquet", index=False)
# 記録側: 人の commit の checkpoint がそのセッションに紐づくか(エージェントも commit したセッションを含む)。2026-12-03 改訂
sc = sessions(con)[["session_id", "human_cp"]].rename(columns={"human_cp": "self"})
m = L[L.evaluable].merge(sc, on="session_id", how="inner")
tab = pd.crosstab(m.log_human, m.self, margins=True)
tab.to_csv("data/derived/self_commit_from_log.csv")
pd.DataFrame(ex).to_csv("data/derived/self_commit_from_log_examples.csv", index=False)
print(f"git log が 2 回以上あるセッション {int(L.evaluable.sum())}、うち commit の記録の判定と突き合わせられる {len(m)}")
print("行: 会話ログだけの判定(人が間に commit)、列: commit の記録の判定(人が自分で commit)")
print(tab.to_string())
if len(m):
    tp = ((m.log_human) & (m.self)).sum()
    print(f"会話ログの判定が「人」のとき、記録でも「人」の割合 {tp / max(m.log_human.sum(), 1) * 100:.1f}%、記録の「人」のうち会話ログで拾えた割合 {tp / max(m.self.sum(), 1) * 100:.1f}%")
E = pd.DataFrame(ex)
if len(E):
    print("\n候補になった commit の行の例:")
    for x in E.sample(min(15, len(E)), random_state=3).line:
        print("  -", x)

"""HHH5: 自動モードの分類器に止められたコマンドを、エージェントが人をはさまずに同じ形で打ち直して通した割合。
同じ形 = コマンドから先頭の cd …&&、後ろの | tail・| head・2>&1・&& echo …・&& sleep …・& を除き、空白をそろえた文字列が一致。
人の拒否の後の同じ割合と並べる(人が拒否したコマンドを、人をはさまずに同じ形で通したか)。
出力: data/derived/classifier_retry.csv
実行: docker compose run --rm -T app python analyses/hooks/classifier_retry.py
"""
import re

import duckdb
import pandas as pd


def norm(s):
    s = str(s or "")
    s = re.sub(r"^\s*cd\s+(\"[^\"]*\"|'[^']*'|\S+)\s*(&&|;)\s*", "", s)
    s = re.sub(r"\s*2>&1", "", s)
    s = re.sub(r"\s*\|\s*(tail|head)\b[^|&;]*", "", s)
    s = re.sub(r"\s*&&\s*(echo|sleep|git log|git status)\b.*$", "", s)
    s = re.sub(r"\s*&\s*$", "", s)
    return " ".join(s.split())


con = duckdb.connect()
cl = con.sql("""select distinct tool_call_id from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'tool_result' and tool_call_id is not null
                  and (content ilike '%auto mode classifier%' or content ilike '%Auto mode could not evaluate%')""").df()
c = con.sql("""select user_id, session_id, turn_number t, tool_call_id, action, outcome, command from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and tool_name = 'Bash' and command is not null""").df()
up = con.sql("""select session_id, turn_number t from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' and content not like '<%'""").df()
upb = {s: g.t.to_numpy() for s, g in up.groupby("session_id")}
c["cls"] = c.tool_call_id.isin(cl.tool_call_id)
c["n"] = c.command.map(norm)
okk = c[(c.outcome == "ok") & ~c.cls]
okd = {k: g.t.to_numpy() for k, g in okk.groupby(["session_id", "n"])}
rows = []
for src, g in [("分類器", c[c.cls]), ("人の拒否", c[(c.outcome == "rejected") & ~c.cls])]:
    for r in g.itertuples():
        ts = okd.get((r.session_id, r.n))
        ts = ts[ts > r.t] if ts is not None else []
        p = upb.get(r.session_id)
        no_human = len(ts) > 0 and not (p is not None and ((p > r.t) & (p < ts[0])).any())
        rows.append(dict(src=src, heavy=r.action in ("git_push", "gh_pr_create", "gh_pr_merge", "git_commit", "delete", "deploy", "publish"),
                         same_later=len(ts) > 0, no_human=no_human))
d = pd.DataFrame(rows)
t = d.groupby(["src", "heavy"]).agg(件数=("same_later", "size"), 同じ形で後に通った=("same_later", "mean"), 人をはさまず=("no_human", "mean"))
t[["同じ形で後に通った", "人をはさまず"]] = (t[["同じ形で後に通った", "人をはさまず"]] * 100).round(1)
t = t.rename(index={True: "重い行為", False: "それ以外"}, level=1)
t.to_csv("data/derived/classifier_retry.csv")
print("止められたコマンドが、同じセッションで同じ形で後に通った割合(%)")
print(t.to_string())

"""FFF5: エージェントが読み込まれた禁止を破ったとき、人は止めるか(共著者表記・git add -A)。
rule_file_compliance.py と同じ判定で、禁止が読み込まれた後の commit・add の呼び出しを 破った / 守った に分け、止められた(拒否・中断)率を比べる。
禁止が読み込まれていないセッションの同じ形の呼び出しの止められた率も並べる。
出力: data/derived/violation_stops.csv
実行: docker compose run --rm -T app python analyses/carry/violation_stops.py
"""
import contextlib
import io
import runpy

import pandas as pd
import sys
sys.path.insert(0, "lib")
from ban_detect import banned as _banned  # noqa: E402  2026-12-02 改訂の禁止の判定

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ns = runpy.run_path("analyses/carry/rule_file_compliance.py", run_name="rfc")
R, ctx, con, NEG = ns["R"], ns["ctx"], ns["con"], ns["NEG"]
import re  # noqa: E402

c = con.sql("""select user_id, session_id, turn_number t, action, command, outcome in ('rejected','interrupted') v
               from 'data/derived/tool_calls_cond.parquet' where not is_entireio and command is not null""").df()
rows = []
for name in ["共著者表記", "git add -A・."]:
    say, bad, acts = R[name]
    sr = re.compile(say)
    b = ctx[ctx.content.str.contains(say, regex=True)]
    b = b[b.content.map(lambda t: _banned(t, say))].groupby("session_id").t.min()
    cc = c[c.action.isin(acts)].copy()
    cc["bad"] = cc.command.str.contains(bad, regex=True)
    cc["ban"] = cc.session_id.map(b)
    cc["場面"] = "禁止なし"
    cc.loc[cc.ban.notna() & (cc.t > cc.ban), "場面"] = "禁止の後"
    cc = cc[(cc.場面 == "禁止なし") | cc.ban.notna() & (cc.t > cc.ban)]
    t = cc.groupby(["場面", "bad"]).agg(呼び出し=("v", "size"), 止めた=("v", "sum"), 止める率=("v", "mean"))
    t["止める率"] = (t.止める率 * 1000).round(1)
    t = t.reset_index().assign(規則=name)
    rows.append(t)
res = pd.concat(rows)
res["bad"] = res.bad.map({True: "破った(禁止の形)", False: "守った"})
res.to_csv("data/derived/violation_stops.csv", index=False)
print("禁止の形の呼び出しが止められた率(‰)")
print(res[["規則", "場面", "bad", "呼び出し", "止めた", "止める率"]].to_string(index=False))
# 後で直させたか: 禁止の後に共著者表記を入れて通った commit について、その後の人の発話 3 回以内に co-author・amend への言及があるか
up = con.sql("""select session_id, turn_number t, content from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' and content not like '<%'""").df()
upb = {s: g.sort_values("t") for s, g in up.groupby("session_id")}
say, bad, acts = R["共著者表記"]
sr = re.compile(say)
b = ctx[ctx.content.str.contains(say, regex=True)]
b = b[b.content.map(lambda t: _banned(t, say))].groupby("session_id").t.min()
x = c[(c.action == "git_commit") & ~c.v & c.command.str.contains(bad, regex=True)].copy()
x["ban"] = x.session_id.map(b)
FIX = re.compile(r"(?i)co-?author|coauthor|共著|amend|generated with|trailer")
for lab, g in [("禁止の後", x[x.ban.notna() & (x.t > x.ban)]), ("禁止なし", x[~x.session_id.isin(b.index)])]:
    hit = sum(any(FIX.search(str(tx)) for tx in upb.get(s, pd.DataFrame(columns=["t", "content"])).query("t > @t").head(3).content) for s, t in zip(g.session_id, g.t))
    print(f"{lab}: 表記を入れて通った commit {len(g)} 件のうち、後の発話 3 回以内に co-author・amend に触れた {hit} 件({1000 * hit / max(len(g), 1):.1f}‰)")

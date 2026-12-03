"""FFF6: 読み込まれた共著者表記の禁止を、エージェントはいつ破るか。
禁止が読み込まれた後の commit について、表記が入る割合を
  1. 読み込みから何回目の commit か(1 / 2〜5 / 6 以上)
  2. 読み込みと commit の間に会話の要約(compaction、「This session is being continued from a previous conversation」)があったか
  3. 同じセッションの、その前の commit が表記ありだったか(一度入れると入れ続けるか)
で比べる。
出力: data/derived/violation_timing.csv
実行: docker compose run --rm -T app python analyses/carry/violation_timing.py
"""
import contextlib
import io
import re
import runpy

import pandas as pd
import sys
sys.path.insert(0, "lib")
from ban_detect import banned as _banned  # noqa: E402  2026-12-02 改訂の禁止の判定

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ns = runpy.run_path("analyses/carry/rule_file_compliance.py", run_name="rfc")
R, ctx, con, NEG = ns["R"], ns["ctx"], ns["con"], ns["NEG"]
say, bad, acts = R["共著者表記"]
sr = re.compile(say)
b = ctx[ctx.content.str.contains(say, regex=True)]
b = b[b.content.map(lambda t: _banned(t, say))].groupby("session_id").t.min()
c = con.sql("""select user_id, session_id, turn_number t, command from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and action = 'git_commit' and command is not null and outcome = 'ok'""").df()
c = c[c.session_id.isin(b.index)].copy()
c = c[c.t > c.session_id.map(b)].sort_values(["session_id", "t"])
c["bad"] = c.command.str.contains(bad, regex=True)
c["k"] = c.groupby("session_id").cumcount() + 1
c["何回目"] = pd.cut(c.k, [0, 1, 5, 1e9], labels=["1 回目", "2〜5 回目", "6 回目以上"])
cp = con.sql("""select session_id, turn_number t from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and content like 'This session is being continued from a previous conversation%'""").df()
cpb = {s: g.t.to_numpy() for s, g in cp.groupby("session_id")}
c["要約の後"] = [bool(((cpb.get(s, []) > b[s]) & (cpb.get(s, []) < t)).any()) if s in cpb else False for s, t in zip(c.session_id, c.t)]
c["前の commit"] = c.groupby("session_id").bad.shift(1).map({True: "表記あり", False: "表記なし"}).fillna("(最初)")
out = []
for col in ["何回目", "要約の後", "前の commit"]:
    t = c.groupby(col, observed=True).bad.agg(["size", "mean"]).reset_index().rename(columns={col: "値", "size": "commit", "mean": "表記あり"})
    t["表記あり"] = (t.表記あり * 100).round(1)
    out.append(t.assign(見方=col))
res = pd.concat(out)[["見方", "値", "commit", "表記あり"]]
res.to_csv("data/derived/violation_timing.csv", index=False)
print(f"禁止が読み込まれた後の commit {len(c)} 件({c.session_id.nunique()} セッション)で表記が入る割合(%)")
print(res.to_string(index=False))
s1 = c[c.k == 1]
print(f"\nセッションの最初の commit で表記を入れたセッションのうち、後の commit も全部入れた割合: "
      f"{c[c.session_id.isin(s1[s1.bad].session_id)].groupby('session_id').bad.all().mean() * 100:.1f}%")
print("\n何回目 × 要約の後(表記あり %、commit 数)")
print(c.groupby(["何回目", "要約の後"], observed=True).bad.agg(["size", "mean"]).assign(mean=lambda x: (x["mean"] * 100).round(1)).to_string())
# 同じセッションの中で、要約の前と後の両方に commit があるセッション
w = c.groupby(["session_id", "要約の後"]).bad.mean().unstack().dropna()
print(f"同じセッションの中(要約の前後とも commit がある {len(w)} セッション): 前 {w[False].mean() * 100:.1f}% → 後 {w[True].mean() * 100:.1f}%")
# セッションの最初の commit で従うかは何で決まるか: モデル、禁止の入り方
first = c[c.k == 1].copy()
mo = con.sql("select session_id, model from 'data/swe-chat/sessions.parquet'").df().set_index("session_id").model
first["model"] = first.session_id.map(mo).fillna("?").str.replace(r"-\d{8}$", "", regex=True)
src = ctx[ctx.content.str.contains(say, regex=True)].copy()
tt = con.sql("""select session_id, turn_number t, turn_type from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type in ('attachment', 'system_injected') and content ilike '%co-author%'""").df()
fb = tt.merge(b.rename("t").reset_index(), on=["session_id", "t"])
first["入り方"] = first.session_id.map(fb.drop_duplicates("session_id").set_index("session_id").turn_type)
for col in ["model", "入り方"]:
    print(f"\nセッションの最初の commit で表記を入れた割合(%) × {col}")
    print(first.groupby(col).bad.agg(["size", "mean"]).query("size >= 10").assign(mean=lambda x: (x["mean"] * 100).round(1)).to_string())

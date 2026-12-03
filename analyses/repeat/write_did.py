"""YY1: 書き残しの効き目を、同じ (人, 対象) の中の前後で比べる。
(人, 対象) ごとに、最初に止めたセッションの開始時刻を区切りにして、それより前のセッション と 後のセッション での
その対象の呼び出しあたりの止める率を出す(最初に止めたセッション自体は除く)。
止めた後にエージェントが CLAUDE.md・メモリを書き換えた組(write_down_actual.py と同じ判定)と、書き換えていない組で、
後 − 前 の変化を比べる。書き残しが効くなら、書き換えた組の方が後で大きく下がるはず。
出力: data/derived/write_did.csv
実行: docker compose run --rm -T app python analyses/repeat/write_did.py
"""
import contextlib
import io
import runpy

import numpy as np
import pandas as pd

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ns = runpy.run_path("analyses/repeat/write_down_actual.py", run_name="wda")
v, calls = ns["v"], ns["ns"]["calls"]  # calls は write_down.py の中で作られている
first = v.sort_values("ts").groupby(["user_id", "key"]).agg(s0=("session_id", "first"), st0=("start", "first"), edited=("edited", "any")).reset_index()
st = calls.groupby("session_id").ts.min()
k = calls.groupby(["user_id", "session_id", "key"]).agg(n=("veto", "size"), v=("veto", "sum")).reset_index()
k["start"] = k.session_id.map(st)
m = k.merge(first, on=["user_id", "key"])
m = m[m.session_id != m.s0]
m["after"] = m.start > m.st0
g = m.groupby(["user_id", "key", "edited", "after"])[["n", "v"]].sum().reset_index()
w = g.pivot_table(index=["user_id", "key", "edited"], columns="after", values=["n", "v"]).dropna()
w.columns = [f"{a}_{'後' if b else '前'}" for a, b in w.columns]
w = w.reset_index()
w = w[(w.n_前 >= 5) & (w.n_後 >= 5)]  # 前後とも 5 回以上呼んだ組
w["前"] = 1000 * w.v_前 / w.n_前
w["後"] = 1000 * w.v_後 / w.n_後
w["変化"] = w.後 - w.前
rng = np.random.default_rng(21)
rows = []
for e, d in w.groupby("edited"):
    bs = [d.変化.sample(len(d), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)]
    rows.append(dict(組="エージェントが書き換えた" if e else "書き換えていない", 組の数=len(d), 前_pm=round(d.前.mean(), 2), 後_pm=round(d.後.mean(), 2),
                     変化=round(d.変化.mean(), 2), 下限=round(np.percentile(bs, 2.5), 2), 上限=round(np.percentile(bs, 97.5), 2)))
res = pd.DataFrame(rows)
res.to_csv("data/derived/write_did.csv", index=False)
pd.set_option("display.width", 200)
print("同じ (人, 対象) の、最初に止めた時点より前と後の止める率(‰、前後とも 5 回以上呼んだ組)")
print(res.to_string(index=False))

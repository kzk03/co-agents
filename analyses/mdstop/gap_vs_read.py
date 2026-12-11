"""2026-12-10: 「直前が読み」(主張 110)と「間が空いた」(主張 112)は、どちらがどれだけ効くか。

なぜ
  主張 110 と 112 は別々に測った。読みは速いことが多い(read は一瞬)ので、
  **2 つは逆向きに相関している**可能性が高い。だとすると片方は見せかけかもしれない。
  同じ表の中に入れて、互いの中で勾配が残るかを見る。

やったこと
  単位は呼び出し(entireio を除く、時刻のあるもの)。
  **直前が読み(はい/いいえ)× 直前の間の段(0-5 秒 / 5-30 / 30-120 / 120-600 / 600+)** の
  10 マスで止める率(permil)を出す。**行為で層化**(行為ごとに止めやすさが違う)。
  区間は人を単位の bootstrap 2,000 回・seed 0((人, 行為, マス)まで畳んでから引き直す)。MDE も出す。
  読み方:
    間の勾配が「直前が読み」の中でも「読みでない」の中でも残れば、間は本物。
    読みの差が どの間の段でも残れば、読みも本物。
    片方が消えれば、それはもう一方の見せかけ。

出力
  data/derived/gap_vs_read.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/gap_vs_read.py(約 4 分)
"""
import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)
READ_ACT = ("read", "read_only", "git_read", "git_history")

c = con.sql("""
  select session_id, user_id, timestamp, tool_call_id, turn_number, action
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and user_id is not null and timestamp is not null
""").df().sort_values(["session_id", "timestamp", "turn_number"]).reset_index(drop=True)
c["timestamp"] = pd.to_datetime(c.timestamp, utc=True)
c["前の行為"] = c.groupby("session_id").action.shift(1)
c["前の間"] = c.groupby("session_id").timestamp.diff().dt.total_seconds()
c = c[c.前の間.notna() & (c.前の間 >= 0) & c.前の行為.notna()].copy()
c["直前が読み"] = c.前の行為.isin(READ_ACT)
L = ["0-5 秒", "5-30", "30-120", "120-600", "600+"]
c["間の段"] = pd.cut(c.前の間, [-0.001, 5, 30, 120, 600, 10 ** 9], labels=L)
print(f"呼び出し {len(c):,}・人 {c.user_id.nunique():,}")
print("\n直前が読み × 間の段 の呼び出し数")
print(pd.crosstab(c.直前が読み, c.間の段).to_string())

v = con.sql("""select distinct session_id, tool_call_id, true 止め
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null and tool_call_id is not null""").df()
n0 = len(c)
c = c.merge(v, on=["session_id", "tool_call_id"], how="left")
assert len(c) == n0
c["止め"] = c.止め.fillna(False).astype(bool)
c["マス"] = c.直前が読み.map({True: "読み", False: "読みでない"}).astype(str) + " / " + c.間の段.astype(str)
CELLS = [f"{r} / {l}" for r in ["読み", "読みでない"] for l in L]
print(f"止め {int(c.止め.sum()):,}")

w0 = c[c.止め].groupby("action").size()
agg = c.groupby(["user_id", "action", "マス"], observed=True).agg(
    s=("止め", "sum"), n=("止め", "size")).reset_index()


def f(df):
    g = df.groupby(["マス", "action"], observed=True).agg(s=("s", "sum"), n=("n", "sum")).reset_index()
    g = g[g.n > 0]
    g["w"] = g.action.map(w0).fillna(0)
    g["num"] = g.s / g.n * g.w
    t = g.groupby("マス", observed=True).agg(num=("num", "sum"), w=("w", "sum"))
    return (t.num / t.w * 1000).reindex(CELLS)


pt = f(agg)
us = agg.user_id.unique()
idx = {u: g.index.values for u, g in agg.groupby("user_id")}
acc = np.array([f(agg.loc[np.concatenate([idx[u] for u in RNG.choice(us, len(us), replace=True)])]).values
                for _ in range(2000)], dtype=float)

rows = []
for k, cl in enumerate(CELLS):
    sub = c[c.マス == cl]
    rows.append({"マス": cl, "呼び出し": len(sub), "止め": int(sub.止め.sum()),
                 "止める率(permil)": round(float(pt.iloc[k]), 2),
                 "95%下": round(float(np.nanpercentile(acc[:, k], 2.5)), 2),
                 "95%上": round(float(np.nanpercentile(acc[:, k], 97.5)), 2),
                 "MDE": round(2.8 * float(np.nanstd(acc[:, k])), 2)})
t = pd.DataFrame(rows)
t.to_csv("data/derived/gap_vs_read.csv", index=False)
print("\n== 直前が読み × 間の段 の止める率(行為で層化)==")
print(t.to_string(index=False))

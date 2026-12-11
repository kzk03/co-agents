"""2026-12-10: 長く待たされた中断は、短い中断と「言うこと」が違うか。

なぜ
  主張 115 で「確認画面と関係のない中断でも、間が長いほど割り込まれる」と分かった。
  主張 109 では「前もって書けない止めの中身は成果物への判断が最多」と分かっている。
  この 2 つをつなぐ問い: **待たされて割り込んだときと、すぐに割り込んだときで、人の言うことは違うか。**
    違えば → 時機(間)と中身は別の軸で、介入は 2 種類あることになる。
    違わなければ → 間は「いつ言うか」を決めるだけで、中身は変わらない。
  `turn_interrupts.parquet` には中断の場面の言葉のラベルが既に付いている
  (先に別の作業・対象の指定・場所の指定・文面の指定・やり方の指定・不要・待って・自分で・
   誤りの指摘・質問・続けて・中身なし)。これを間の段で分ける。

やったこと
  単位は中断(呼び出しに結びつき、間が取れるもの)。間の段は 0-5 秒 / 5-30 / 30-120 / 120-600 / 600+。
  段ごとに、各ラベルが付いている割合(%)を出す。
  区間は人を単位の bootstrap 2,000 回・seed 0。MDE も出す。
  **たくさんのラベルを一度に見るので**、段 0-5 秒 と 120 秒以上 の差について
  並べ替え検定(ラベルをまたいだ最大統計量、2,000 回)も出す(偶然 1 つだけ出るのを防ぐ)。

出力
  data/derived/interrupt_kind_by_gap.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/interrupt_kind_by_gap.py(約 3 分)
"""
import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)
L = ["0-5 秒", "5-30", "30-120", "120-600", "600+"]
BINS = [-0.001, 5, 30, 120, 600, 10 ** 9]
LAB = ["先に別の作業", "対象の指定", "場所の指定", "文面の指定", "やり方の指定", "不要",
       "待って・自分で", "誤りの指摘", "質問", "続けて", "中身なし"]

c = con.sql("""
  select session_id, user_id, timestamp, turn_number
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and user_id is not null and timestamp is not null
""").df().sort_values(["session_id", "timestamp", "turn_number"]).reset_index(drop=True)
c["timestamp"] = pd.to_datetime(c.timestamp, utc=True)
c["前の間"] = c.groupby("session_id").timestamp.diff().dt.total_seconds()
c = c[c.前の間.notna() & (c.前の間 >= 0)][["session_id", "user_id", "turn_number", "前の間"]]

it = con.sql(f"""select session_id, t_call, {', '.join(f'"{x}"' for x in LAB)}
                 from 'data/derived/turn_interrupts.parquet' where t_call is not null""").df()
it["turn_number"] = it.t_call.astype("int64")
n0 = len(it)
d = it.merge(c, on=["session_id", "turn_number"], how="inner").drop_duplicates(
    subset=["session_id", "turn_number"])
print(f"中断 {n0:,} → 間が取れるもの {len(d):,}・人 {d.user_id.nunique():,}")
d["段"] = pd.cut(d.前の間, BINS, labels=L)
for x in LAB:
    d[x] = d[x].fillna(False).astype(bool)
print(d.段.value_counts().reindex(L).to_string())
print("\nラベルの付き方(全体 %)")
print((d[LAB].mean() * 100).round(1).sort_values(ascending=False).to_string())


def shares(df):
    return df.groupby("段", observed=True)[LAB].mean().reindex(L) * 100


pt = shares(d)
us = d.user_id.unique()
idx = {u: g.index.values for u, g in d.groupby("user_id")}
acc = []
for _ in range(2000):
    pick = RNG.choice(us, len(us), replace=True)
    acc.append(shares(d.loc[np.concatenate([idx[u] for u in pick])]).values)
acc = np.array(acc, dtype=float)

rows = []
for i, lv in enumerate(L):
    for j, lab in enumerate(LAB):
        rows.append({"段": lv, "ラベル": lab, "件数": int(d[d.段 == lv][lab].sum()),
                     "割合(%)": round(float(pt.iloc[i, j]), 1),
                     "95%下": round(float(np.nanpercentile(acc[:, i, j], 2.5)), 1),
                     "95%上": round(float(np.nanpercentile(acc[:, i, j], 97.5)), 1),
                     "MDE": round(2.8 * float(np.nanstd(acc[:, i, j])), 1)})
t = pd.DataFrame(rows)
t.to_csv("data/derived/interrupt_kind_by_gap.csv", index=False)
print("\n== 段 × ラベル の割合(%)==")
print(pt.round(1).to_string())

# 短い(0-5 秒)と長い(120 秒以上)の差 + 並べ替え検定(ラベルをまたいだ最大統計量)
short = d[d.段 == "0-5 秒"]
long_ = d[d.段.isin(["120-600", "600+"])]
obs = (long_[LAB].mean() - short[LAB].mean()) * 100
pool = pd.concat([short.assign(g=0), long_.assign(g=1)], ignore_index=True)
n1 = len(long_)
mx = []
for _ in range(2000):
    p = RNG.permutation(len(pool))
    a, b = pool.iloc[p[:n1]], pool.iloc[p[n1:]]
    mx.append(np.abs((a[LAB].mean() - b[LAB].mean()) * 100).max())
mx = np.array(mx)
print(f"\n== 0-5 秒({len(short)} 件)対 120 秒以上({len(long_)} 件)の差 ==")
res = pd.DataFrame({"ラベル": LAB, "差(長い−短い, pt)": obs.values.round(1)})
res["まとめて見たときの p"] = [round(float((mx >= abs(v)).mean()), 3) for v in obs.values]
print(res.sort_values("差(長い−短い, pt)", ascending=False).to_string(index=False))
res.to_csv("data/derived/interrupt_kind_by_gap_diff.csv", index=False)

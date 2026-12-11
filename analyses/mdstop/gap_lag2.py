"""2026-12-10: 主張 112 の「間」は、確認待ちそのものではないか(因果の向きの確かめ)。

なぜ
  `gap_why.py` で分かったこと: 止め 1,944 のうち **拒否(確認画面で断った)が 1,870 件(96%)**、
  中断(自分から割り込んだ)は 74 件しかない。
  拒否の場合、記録された時刻が「確認画面が解決した時刻」なら、**直前の間には人が考えていた時間が入る**。
  すると「間が長いから止めた」ではなく「止めるか考えていたから間が長い」= **因果が逆**になり、
  主張 112 の読みは成り立たない。

やったこと
  **2 つ前の間**(直前の呼び出しの、そのまた直前からの間)で同じ用量反応を出す。
  2 つ前の間には、この呼び出しの確認画面の待ち時間は入りえない。
    ここでも勾配が残る → 「そこまでの進み方が遅い」ことが効いている(主張 112 は生き残る)
    消える                → 直前の間は確認待ちそのもので、主張 112 は因果が逆(取り下げ)
  あわせて、**直前の間と 2 つ前の間の差**も見る(直前だけが長いなら確認待ちの疑いが濃い)。
  単位は呼び出し、行為で層化、人を単位の bootstrap 2,000 回・seed 0。MDE も出す。

出力
  data/derived/gap_lag2.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/gap_lag2.py(約 4 分)
"""
import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)
L = ["0-5 秒", "5-30", "30-120", "120-600", "600+"]
BINS = [-0.001, 5, 30, 120, 600, 10 ** 9]

c = con.sql("""
  select session_id, user_id, timestamp, tool_call_id, turn_number, action
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and user_id is not null and timestamp is not null
""").df().sort_values(["session_id", "timestamp", "turn_number"]).reset_index(drop=True)
c["timestamp"] = pd.to_datetime(c.timestamp, utc=True)
c["前の間"] = c.groupby("session_id").timestamp.diff().dt.total_seconds()
c["2つ前の間"] = c.groupby("session_id").前の間.shift(1)
c = c[c.前の間.notna() & (c.前の間 >= 0) & c["2つ前の間"].notna() & (c["2つ前の間"] >= 0)].copy()
c["直前の段"] = pd.cut(c.前の間, BINS, labels=L)
c["2つ前の段"] = pd.cut(c["2つ前の間"], BINS, labels=L)

v = con.sql("""select distinct session_id, tool_call_id, true 止め
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null and tool_call_id is not null""").df()
n0 = len(c)
c = c.merge(v, on=["session_id", "tool_call_id"], how="left")
assert len(c) == n0
c["止め"] = c.止め.fillna(False).astype(bool)
print(f"呼び出し {len(c):,}・止め {int(c.止め.sum()):,}・人 {c.user_id.nunique():,}")
print(f"直前の間の中央値 {c.前の間.median():.1f} 秒 / 2 つ前 {c['2つ前の間'].median():.1f} 秒")

w0 = c[c.止め].groupby("action").size()


def dose(seg):
    agg = c.groupby(["user_id", "action", seg], observed=True).agg(
        s=("止め", "sum"), n=("止め", "size")).reset_index()

    def f(d):
        g = d.groupby([seg, "action"], observed=True).agg(s=("s", "sum"), n=("n", "sum")).reset_index()
        g = g[g.n > 0]
        g["w"] = g.action.map(w0).fillna(0)
        g["num"] = g.s / g.n * g.w
        t = g.groupby(seg, observed=True).agg(num=("num", "sum"), w=("w", "sum"))
        return (t.num / t.w * 1000).reindex(L)

    pt = f(agg)
    us = agg.user_id.unique()
    idx = {u: gg.index.values for u, gg in agg.groupby("user_id")}
    acc = np.array([f(agg.loc[np.concatenate([idx[u] for u in RNG.choice(us, len(us), replace=True)])]).values
                    for _ in range(2000)], dtype=float)
    out = []
    for k, lv in enumerate(L):
        sub = c[c[seg] == lv]
        out.append({"切り口": seg, "段": lv, "呼び出し": len(sub), "止め": int(sub.止め.sum()),
                    "止める率(permil)": round(float(pt.iloc[k]), 2),
                    "95%下": round(float(np.nanpercentile(acc[:, k], 2.5)), 2),
                    "95%上": round(float(np.nanpercentile(acc[:, k], 97.5)), 2),
                    "MDE": round(2.8 * float(np.nanstd(acc[:, k])), 2)})
    return out


rows = dose("2つ前の段") + dose("直前の段")
t = pd.DataFrame(rows)
t.to_csv("data/derived/gap_lag2.csv", index=False)
for seg in ["2つ前の段", "直前の段"]:
    print(f"\n== {seg} の用量反応(行為で層化)==")
    print(t[t.切り口 == seg][["段", "呼び出し", "止め", "止める率(permil)", "95%下", "95%上", "MDE"]].to_string(index=False))

print("\n== 直前の間 と 2 つ前の間 の中央値(止められた / られなかった)==")
print(c.groupby("止め")[["前の間", "2つ前の間"]].median().round(1).to_string())

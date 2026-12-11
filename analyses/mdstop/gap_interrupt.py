"""2026-12-10: 中断だけで「間」の用量反応を立て直す(主張 114 の次の問い)。

なぜ
  主張 114 で、主張 112 の「間」の勾配はほぼ全部が**拒否(確認画面で断った)**で立っており、
  拒否の直前の間には人が考えていた時間が入りうる(因果が逆かもしれない)と分かった。
  veto_labels の outcome='interrupted' は **74 件**しかなく、中断だけでは勾配を立てられなかった。
  しかし `turn_interrupts.parquet` には**中断が 3,059 件(うち呼び出しに結びつくもの 2,938)**ある。
  これは「人が自分から割り込んだ」場面で、確認画面とは関係がない。
  ここで間の勾配が残れば、**「待たされたから止めた」は本物**だと言える。

やったこと
  中断の印は `turn_interrupts.parquet` の (session_id, t_call)。
  これを tool_calls の (session_id, turn_number) に合わせて、その呼び出しを「中断された」とする
  (結合の前後で行数が増えていないか assert する)。
  単位は呼び出し。間は直前の呼び出しからの秒。段は 0-5 / 5-30 / 30-120 / 120-600 / 600+。
  **行為で層化**、人を単位の bootstrap 2,000 回・seed 0。MDE も出す。
  あわせて **2 つ前の間**でも同じ用量反応を出す(中断では確認待ちが入らないので、
  直前と 2 つ前がどちらも同じ形なら「そこまでの進み方」が効いていることになる)。
  負の対照: 中断の印を**セッションの中でずらした**(同じセッションの別の呼び出しに付け替えた)版。

出力
  data/derived/gap_interrupt.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/gap_interrupt.py(約 4 分)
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
  select session_id, user_id, timestamp, turn_number, action
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and user_id is not null and timestamp is not null
""").df().sort_values(["session_id", "timestamp", "turn_number"]).reset_index(drop=True)
c["timestamp"] = pd.to_datetime(c.timestamp, utc=True)
c["前の間"] = c.groupby("session_id").timestamp.diff().dt.total_seconds()
c["2つ前の間"] = c.groupby("session_id").前の間.shift(1)
c = c[c.前の間.notna() & (c.前の間 >= 0)].copy()
c["直前の段"] = pd.cut(c.前の間, BINS, labels=L)
c["2つ前の段"] = pd.cut(c["2つ前の間"], BINS, labels=L)

it = con.sql("""select distinct session_id, t_call from 'data/derived/turn_interrupts.parquet'
               where t_call is not null""").df()
it["turn_number"] = it.t_call.astype("int64")
it = it[["session_id", "turn_number"]].drop_duplicates()
it["中断"] = True
n0 = len(c)
c = c.merge(it, on=["session_id", "turn_number"], how="left")
assert len(c) == n0, (len(c), n0)
c["中断"] = c.中断.fillna(False).astype(bool)
print(f"呼び出し {len(c):,}・中断された呼び出し {int(c.中断.sum()):,}・人 {c.user_id.nunique():,}")
if c.中断.sum() < 200:
    raise SystemExit("中断の印が結びつかない。t_call の意味を確かめること")

# 負の対照。2026-12-10: はじめ「印を 1 つずらす」形にしたら、ずらした先は
# **人が割り込みを打ち込んだ直後の呼び出し**になり、直前の間が人の入力時間で埋まる。
# 勾配が本物より強く出て(0.00 → 20.66permil)、負の対照として働かなかった。
# **同じセッションの中で、本物とその前後 2 本を避けて無作為に付け替える**形に直した。
c["_i"] = c.groupby("session_id").cumcount()
rows_t = c[c.中断][["session_id", "_i"]]
fake = {}
for sid, g in rows_t.groupby("session_id"):
    n = int(c.loc[c.session_id == sid, "_i"].max()) + 1
    bad = set()
    for i in g._i:
        bad.update(range(i - 2, i + 3))
    cand = [i for i in range(n) if i not in bad]
    if len(cand) >= len(g):
        fake[sid] = set(RNG.choice(cand, len(g), replace=False).tolist())
c["中断_偽"] = [(_i in fake.get(sid, ())) for sid, _i in zip(c.session_id, c._i)]
print(f"  負の対照(無作為に付け替え) {int(c.中断_偽.sum()):,} 件")

w0 = c[c.中断].groupby("action").size()


def dose(seg, ycol):
    agg = c[c[seg].notna()].groupby(["user_id", "action", seg], observed=True).agg(
        s=(ycol, "sum"), n=(ycol, "size")).reset_index()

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
        sub = c[(c[seg] == lv)]
        out.append({"切り口": f"{seg} / {ycol}", "段": lv, "呼び出し": len(sub), "中断": int(sub[ycol].sum()),
                    "中断される率(permil)": round(float(pt.iloc[k]), 2),
                    "95%下": round(float(np.nanpercentile(acc[:, k], 2.5)), 2),
                    "95%上": round(float(np.nanpercentile(acc[:, k], 97.5)), 2),
                    "MDE": round(2.8 * float(np.nanstd(acc[:, k])), 2)})
    return out


rows = dose("直前の段", "中断") + dose("2つ前の段", "中断") + dose("直前の段", "中断_偽")
t = pd.DataFrame(rows)
t.to_csv("data/derived/gap_interrupt.csv", index=False)
for tag in t.切り口.unique():
    print(f"\n== {tag} ==")
    print(t[t.切り口 == tag][["段", "呼び出し", "中断", "中断される率(permil)", "95%下", "95%上", "MDE"]].to_string(index=False))
print("\n== 間の中央値(中断された / されなかった)==")
print(c.groupby("中断")[["前の間", "2つ前の間"]].median().round(1).to_string())

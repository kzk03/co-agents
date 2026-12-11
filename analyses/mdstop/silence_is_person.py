"""2026-12-10: 黙って止めるかどうかは、人で決まるか。

なぜ
  主張 119 で「黙るかどうかは何を止めているかで決まらない」、主張 116 で「時機でも決まらない」と分かった。
  では何で決まるのか。残る候補は**人**。
  主張 107 では「誰が決めるかを md に書くかどうかは人の習慣」(U 字)だった。同じ形で沈黙を測る。
    人で決まる   → 判断が言語化されるかどうかは「誰がやっているか」で決まる。
                   ログから判断を取り出せる人と取り出せない人が居ることになる(標本の偏りに直結)。
    人で決まらない → その場その場の気分。

やったこと
  単位は中断(`turn_interrupts` の呼び出しに結びつくもの、`action` のあるもの)。
  セッションから user_id を引く(補っていない人だけ)。**2 回以上止めた人**だけを使う。
  指標は主張 107 と同じ:
    同じ人の中で 2 つの中断を選んだとき、黙った/言葉つき が一致する割合
    − 人を無視して 2 つ選んだときの一致率(偶然の水準)
  区間は人を単位の bootstrap 2,000 回・seed 0((人ごとの 件数 n, 黙った数 k)の配列を引き直す)。MDE も出す。
  **正の対照**: 同じ人が同じ行為を止めやすいか(action が read かどうか)で同じ計算をする
  (行為の好みは人の習慣のはずなので、ここで一致が出れば指標の作り方は妥当)。
  あわせて、人ごとの「黙った割合」の分布(U 字か)も出す。

出力
  data/derived/silence_is_person.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/silence_is_person.py(約 1 分)
"""
import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)

it = con.sql("""select session_id, action, "中身なし" nn from 'data/derived/turn_interrupts.parquet'
                where t_call is not null and action is not null""").df()
it["黙って"] = it.nn.fillna(False).astype(bool).astype(int)
u = con.sql("""select session_id, any_value(user_id) user_id from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and user_id is not null group by session_id""").df()
d = it.merge(u, on="session_id", how="inner")
d["read か"] = (d.action == "read").astype(int)
cnt = d.groupby("user_id").size()
m = d[d.user_id.isin(cnt[cnt >= 2].index)].copy()
print(f"中断 {len(d):,}・人 {d.user_id.nunique():,} → 2 回以上止めた人 {m.user_id.nunique():,}・中断 {len(m):,}")
print(f"黙った割合: 全体 {d.黙って.mean()*100:.1f}% / 2 回以上の人 {m.黙って.mean()*100:.1f}%")


def stat(n, k):
    ok = n >= 2
    n2, k2 = n[ok], k[ok]
    den = (n2 * (n2 - 1) / 2).sum()
    if den == 0:
        return np.nan, np.nan, np.nan
    num = (k2 * (k2 - 1) / 2 + (n2 - k2) * (n2 - k2 - 1) / 2).sum()
    within = num / den * 100
    p = k.sum() / n.sum()
    chance = (p ** 2 + (1 - p) ** 2) * 100
    return within - chance, within, chance


rows = []
for col, nm in [("黙って", "黙って止めたか"), ("read か", "[正の対照] read を止めたか")]:
    g = m.groupby("user_id")[col].agg(["size", "sum"])
    n, k = g["size"].values.astype(float), g["sum"].values.astype(float)
    diff, within, chance = stat(n, k)
    i = np.arange(len(n))
    acc = np.array([stat(n[p], k[p])[0] for p in (RNG.choice(i, len(i), replace=True) for _ in range(2000))],
                   dtype=float)
    rows.append({"指標": nm, "人": int((n >= 2).sum()), "中断": len(m),
                 "同じ人の中の一致(%)": round(within, 2), "偶然の水準(%)": round(chance, 2),
                 "差(pt)": round(diff, 2),
                 "95%下": round(float(np.nanpercentile(acc, 2.5)), 2),
                 "95%上": round(float(np.nanpercentile(acc, 97.5)), 2),
                 "MDE": round(2.8 * float(np.nanstd(acc)), 2)})
t = pd.DataFrame(rows)
t.to_csv("data/derived/silence_is_person.csv", index=False)
print("\n== 同じ人の中で一貫するか ==")
print(t.to_string(index=False))

sh = m.groupby("user_id").黙って.mean()
b = pd.cut(sh, [-0.001, 0.0001, 0.3, 0.7, 0.9999, 1.001],
           labels=["0(いつも言葉つき)", "0 より上〜0.3", "0.3-0.7", "0.7 未満〜1 未満", "1(いつも黙る)"])
print("\n== 人ごとの『黙った割合』の分布 ==")
print(b.value_counts().reindex(b.cat.categories).to_frame("人").assign(
    割合=lambda x: (x.人 / len(sh) * 100).round(1)).to_string())

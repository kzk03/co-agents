"""2026-12-11: 人が「直させる」と、どれだけ時間がかかるか(主張 146 の次)。

なぜ
  主張 146 で、人が変更を求めた PR の 68.8% は最終的にマージされる(= 直させている)と分かった。
  では**そのコスト**はどれくらいか。人の判断は「ただで入る」わけではなく、
  直すための時間を生む。これを測れば、**人を残すことの値段**が言える。
  Bot の変更要求と比べれば、「人の判断だから重い」のか「変更要求だから重い」のかも分けられる。

やったこと
  AIDev の**マージされた PR** について、`created_at` から `merged_at` までの時間(時間単位)を出す。
  群は主張 146 と同じ:
    人だけが変更を求めた / Bot だけが求めた / 人のレビューあり・求めず / 人のレビューなし
  分布が大きく歪むので **log10(1+時間)** で比べ、**中央値**も併記する。
  **リポジトリをそろえ**、**リポジトリを単位の bootstrap 2,000 回・seed 0**。
  用量反応として、人の変更要求の回数(1 / 2 / 3 回以上)でも見る。

出力
  data/derived/aidev_change_cost.csv

再現手順
  docker compose run --rm -T app python analyses/aidev/change_cost.py(約 4 分)
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

p = con.sql("""select id, state, created_at, merged_at, repo_id from 'data/aidev/pull_request.parquet'""").df()
p["created_at"] = pd.to_datetime(p.created_at, utc=True, errors="coerce")
p["merged_at"] = pd.to_datetime(p.merged_at, utc=True, errors="coerce")
p = p[p.merged_at.notna() & p.created_at.notna()].copy()
p["時間"] = (p.merged_at - p.created_at).dt.total_seconds() / 3600
p = p[(p.時間 >= 0) & (p.時間 < 24 * 365)].copy()
rv = con.sql("""select pr_id, upper(state) st, coalesce(user_type,'') ut
                from 'data/aidev/pr_reviews.parquet'""").df()
rv["人"] = rv.ut.str.lower() != "bot"
ch = rv[rv.st == "CHANGES_REQUESTED"]
p["人の変更要求"] = p.id.map(ch[ch.人].groupby("pr_id").size()).fillna(0).astype(int)
p["Botの変更要求"] = p.id.map(ch[~ch.人].groupby("pr_id").size()).fillna(0).astype(int)
p["人のレビュー"] = p.id.isin(set(rv[rv.人].pr_id))
p["群"] = np.where(p.人の変更要求 > 0, np.where(p.Botの変更要求 > 0, "両方が求めた", "人だけが求めた"),
                   np.where(p.Botの変更要求 > 0, "Bot だけが求めた",
                            np.where(p.人のレビュー, "人のレビューあり・求めず", "人のレビューなし")))
p["L"] = np.log10(1 + p.時間)
CATS = ["人だけが求めた", "Bot だけが求めた", "人のレビューあり・求めず", "人のレビューなし"]
print(f"== マージされた PR {len(p):,}・リポジトリ {p.repo_id.nunique():,} ==")
print(p.群.value_counts().to_string())


def boot(d, by, cats, B=2000):
    repos = d.repo_id.dropna().unique()
    idx = {r: g.index.values for r, g in d[d.repo_id.notna()].groupby("repo_id")}
    wt = d.repo_id.value_counts(normalize=True)

    def est(x):
        g = x.groupby(["repo_id", by], observed=True).L.mean()
        o = {}
        for k in cats:
            try:
                h = g.xs(k, level=by)
            except KeyError:
                o[k] = np.nan
                continue
            w = wt.reindex(h.index).fillna(0)
            o[k] = float((h * w).sum() / w.sum()) if w.sum() > 0 else np.nan
        return o

    rng = np.random.default_rng(0)
    bs = [est(d.loc[np.concatenate([idx[r] for r in rng.choice(repos, len(repos), replace=True)])])
          for _ in range(B)]
    e = est(d)
    rows = []
    for k in cats:
        a = np.array([x[k] for x in bs])
        a = a[np.isfinite(a)]
        rows.append({by: k, "log10(1+時間)": round(e[k], 3), "95%下": round(np.percentile(a, 2.5), 3),
                     "95%上": round(np.percentile(a, 97.5), 3),
                     "中央値(時間)": round(d[d[by] == k].時間.median(), 1),
                     "PR": int((d[by] == k).sum())})
    return pd.DataFrame(rows), bs, e


t, bs, e = boot(p, "群", CATS)
print("\n== マージまでの時間(リポジトリをそろえた)==")
print(t.to_string(index=False))
for a, b in [("人だけが求めた", "人のレビューあり・求めず"), ("人だけが求めた", "Bot だけが求めた")]:
    d = np.array([x[a] - x[b] for x in bs])
    d = d[np.isfinite(d)]
    print(f"  {a} − {b} = {e[a]-e[b]:+.3f} [{np.percentile(d,2.5):.3f}, {np.percentile(d,97.5):.3f}]"
          f"・MDE {2.8*np.std(d):.3f}(log10。+0.3 で約 2 倍)")

print("\n== 用量反応: 人の変更要求の回数 ==")
q = p[p.人の変更要求 > 0].copy()
q["段"] = pd.cut(q.人の変更要求, [0, 1, 2, 100], labels=["1 回", "2 回", "3 回以上"])
t2, _, _ = boot(q, "段", ["1 回", "2 回", "3 回以上"])
print(t2.to_string(index=False))

pd.concat([t.rename(columns={"群": "切り口"}).assign(表="群"),
           t2.rename(columns={"段": "切り口"}).assign(表="人の回数")],
          ignore_index=True).to_csv(f"{OUT}/aidev_change_cost.csv", index=False)
print(f"\n{OUT}/aidev_change_cost.csv を書いた")

# ---- (2) 逆の因果を避ける: 「要求が出てから」マージまでで測る ----
# 作成からマージまでだと、**長く開いている PR ほどレビューが付く**という逆の向きが混ざる。
# 最後のレビュー(変更要求 / 承認)から マージまで に測り直せば、**直すのにかかった時間**に近づく。
print("\n== (2) 最後のレビューからマージまで ==")
rv2 = con.sql("""select pr_id, upper(state) st, coalesce(user_type,'') ut, submitted_at
                 from 'data/aidev/pr_reviews.parquet' where submitted_at is not null""").df()
rv2["submitted_at"] = pd.to_datetime(rv2.submitted_at, utc=True, errors="coerce")
rv2["人"] = rv2.ut.str.lower() != "bot"
last_hc = rv2[(rv2.st == "CHANGES_REQUESTED") & rv2.人].groupby("pr_id").submitted_at.max()
last_bc = rv2[(rv2.st == "CHANGES_REQUESTED") & ~rv2.人].groupby("pr_id").submitted_at.max()
last_ha = rv2[(rv2.st == "APPROVED") & rv2.人].groupby("pr_id").submitted_at.max()
p["最後"] = np.where(p.群 == "人だけが求めた", p.id.map(last_hc),
                     np.where(p.群 == "Bot だけが求めた", p.id.map(last_bc),
                              np.where(p.群 == "人のレビューあり・求めず", p.id.map(last_ha), pd.NaT)))
p["最後"] = pd.to_datetime(p.最後, utc=True, errors="coerce")
q2 = p[p.最後.notna()].copy()
q2["時間"] = (q2.merged_at - q2.最後).dt.total_seconds() / 3600
q2 = q2[(q2.時間 >= 0) & (q2.時間 < 24 * 365)].copy()
q2["L"] = np.log10(1 + q2.時間)
print(f"  測れた PR {len(q2):,}")
C2 = ["人だけが求めた", "Bot だけが求めた", "人のレビューあり・求めず"]
t3, bs3, e3 = boot(q2, "群", C2)
print(t3.to_string(index=False))
for a, b in [("人だけが求めた", "人のレビューあり・求めず"), ("人だけが求めた", "Bot だけが求めた")]:
    d = np.array([x[a] - x[b] for x in bs3])
    d = d[np.isfinite(d)]
    print(f"  {a} − {b} = {e3[a]-e3[b]:+.3f} [{np.percentile(d,2.5):.3f}, {np.percentile(d,97.5):.3f}]"
          f"・MDE {2.8*np.std(d):.3f}")
t3.to_csv(f"{OUT}/aidev_change_cost_after.csv", index=False)
print(f"{OUT}/aidev_change_cost_after.csv を書いた")

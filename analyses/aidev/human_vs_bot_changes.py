"""2026-12-11: 人の「変更を求める」と Bot の「変更を求める」で、PR の行方が違うか。

なぜ
  主張 142 で、チャットのログでは**見張りの効き目**が内生性のせいで測れないと分かった。
  PR の場なら別の手がある —— **同じ「変更を求める」が、人から出たときと Bot から出たときで、
  その後の行方(マージされたか・マージされずに閉じたか)が違うか**を見れば、
  **人の判断の重み**を Bot を物差しにして測れる。
  人の役割が機械で置き換えられるなら、行方は同じはず。違うなら、人の判断には別の重みがある。

やったこと
  AIDev の PR 361,296 本(うち閉じたもの 332,406)。`pr_reviews` の `state` と `user_type` から、
  その PR に **人が CHANGES_REQUESTED を出したか**・**Bot が出したか**で 4 つに分ける:
    人だけ / Bot だけ / 両方 / どちらも求めず
  さらに参考として「人のレビュー自体が無い」も見る。
  行方は **マージされたか**(`merged_at` が入っているか)。**閉じた PR だけ**を見る(開いたままは除く)。

  **リポジトリをそろえる**(同じリポジトリの中で比べる)—— リポジトリによってマージの作法が違うため。
  区間は**リポジトリを単位の bootstrap 2,000 回・seed 0**(PR はリポジトリの中で相関するため)。
  **用量反応**: 人の変更要求の回数(1 / 2 / 3+)でも見る。

出力
  data/derived/aidev_human_vs_bot.csv

再現手順
  docker compose run --rm -T app python analyses/aidev/human_vs_bot_changes.py(約 3 分)
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

p = con.sql("""select id, agent, state, merged_at, repo_id from 'data/aidev/pull_request.parquet'""").df()
p["マージ"] = p.merged_at.notna() & (p.merged_at.astype(str).str.len() > 4)
p = p[p.state == "closed"].copy()
rv = con.sql("""select pr_id, upper(state) st, coalesce(user_type,'') ut
                from 'data/aidev/pr_reviews.parquet'""").df()
rv["人"] = rv.ut.str.lower() != "bot"
ch = rv[rv.st == "CHANGES_REQUESTED"]
hn = ch[ch.人].groupby("pr_id").size()
bn = ch[~ch.人].groupby("pr_id").size()
p["人の変更要求"] = p.id.map(hn).fillna(0).astype(int)
p["Botの変更要求"] = p.id.map(bn).fillna(0).astype(int)
p["人のレビュー"] = p.id.isin(set(rv[rv.人].pr_id))


def grp(r):
    if r.人の変更要求 and r.Botの変更要求:
        return "両方が求めた"
    if r.人の変更要求:
        return "人だけが求めた"
    if r.Botの変更要求:
        return "Bot だけが求めた"
    return "人のレビューあり・求めず" if r.人のレビュー else "人のレビューなし"


p["群"] = p.apply(grp, axis=1)
CATS = ["人だけが求めた", "Bot だけが求めた", "両方が求めた", "人のレビューあり・求めず", "人のレビューなし"]
print(f"== 閉じた PR {len(p):,}・リポジトリ {p.repo_id.nunique():,} ==")
print(p.群.value_counts().reindex(CATS).to_string())


def boot(d, by, cats, B=2000):
    """リポジトリをそろえた群ごとのマージ率(%)。リポジトリを単位の bootstrap。"""
    repos = d.repo_id.dropna().unique()
    idx = {r: g.index.values for r, g in d[d.repo_id.notna()].groupby("repo_id")}
    wt = d.repo_id.value_counts(normalize=True)

    def est(x):
        g = x.groupby(["repo_id", by], observed=True).マージ.agg(["sum", "count"])
        o = {}
        for k in cats:
            try:
                h = g.xs(k, level=by)
            except KeyError:
                o[k] = np.nan
                continue
            w = wt.reindex(h.index).fillna(0)
            o[k] = float((h["sum"] / h["count"] * w).sum() / w.sum() * 100) if w.sum() > 0 else np.nan
        return o

    rng = np.random.default_rng(0)
    bs = [est(d.loc[np.concatenate([idx[r] for r in rng.choice(repos, len(repos), replace=True)])])
          for _ in range(B)]
    e = est(d)
    rows = []
    for k in cats:
        a = np.array([x[k] for x in bs])
        a = a[np.isfinite(a)]
        rows.append({by: k, "マージ率(%)": round(e[k], 1), "95%下": round(np.percentile(a, 2.5), 1),
                     "95%上": round(np.percentile(a, 97.5), 1),
                     "MDE": round(2.8 * np.std(a), 2), "PR": int((d[by] == k).sum())})
    return pd.DataFrame(rows), bs, e


print("\n== 誰が変更を求めたかと、PR の行方(リポジトリをそろえた)==")
t, bs, e = boot(p, "群", CATS)
print(t.to_string(index=False))
d1 = np.array([x["人だけが求めた"] - x["Bot だけが求めた"] for x in bs])
d1 = d1[np.isfinite(d1)]
print(f"\n  人だけ − Bot だけ = {e['人だけが求めた']-e['Bot だけが求めた']:+.1f}pt "
      f"[{np.percentile(d1,2.5):.1f}, {np.percentile(d1,97.5):.1f}]・MDE {2.8*np.std(d1):.2f}")
d2 = np.array([x["人だけが求めた"] - x["人のレビューあり・求めず"] for x in bs])
d2 = d2[np.isfinite(d2)]
print(f"  人だけ − 人のレビューあり・求めず = {e['人だけが求めた']-e['人のレビューあり・求めず']:+.1f}pt "
      f"[{np.percentile(d2,2.5):.1f}, {np.percentile(d2,97.5):.1f}]")

print("\n== 用量反応: 人の変更要求の回数 ==")
q = p[p.人の変更要求 > 0].copy()
q["段"] = pd.cut(q.人の変更要求, [0, 1, 2, 100], labels=["1 回", "2 回", "3 回以上"])
t2, _, _ = boot(q, "段", ["1 回", "2 回", "3 回以上"])
print(t2.to_string(index=False))

print("\n== 参考: Bot の変更要求の回数 ==")
qb = p[(p.Botの変更要求 > 0) & (p.人の変更要求 == 0)].copy()
qb["段"] = pd.cut(qb.Botの変更要求, [0, 1, 2, 100], labels=["1 回", "2 回", "3 回以上"])
t3, _, _ = boot(qb, "段", ["1 回", "2 回", "3 回以上"])
print(t3.to_string(index=False))

pd.concat([t.rename(columns={"群": "切り口"}).assign(表="誰が求めたか"),
           t2.rename(columns={"段": "切り口"}).assign(表="人の回数"),
           t3.rename(columns={"段": "切り口"}).assign(表="Bot の回数")],
          ignore_index=True).to_csv(f"{OUT}/aidev_human_vs_bot.csv", index=False)
print(f"\n{OUT}/aidev_human_vs_bot.csv を書いた")

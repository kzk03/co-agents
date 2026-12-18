"""案 L の 3:規則が足される前後で、エージェントが規則に従う割合は上がるか(イベントスタディ、偽の日時つき)(2026-12-15、トラック 2)。

何をしたか(comply.py の storyB_t2_rule_use を使う):
  主 = 規則を読み込むエージェント(loads=True)。同じ規則で前・後の両方に場面がある規則だけ。
    規則ごとの従った割合 X/(X+Y) の 後 − 前 を、規則を等しく重みづけした平均(主)と、回数で足した割合(併記)で出す。
  偽の日時 = 規則の日時を 60 日前にずらし、本当の日時より前の場面だけで同じ比べ(上がらないはず)。
  比べ = 読み込まないエージェント(loads=False)で同じ 後 − 前(件数は少ない)。
  時期の形 = 規則の日時からの週(−8〜+8 週)ごとの、読み込むエージェントの従った割合(規則ごとの平均)。
  区間はリポジトリ単位の bootstrap 2,000・seed 0(sessions の user_id は 1/3 空のため)。MDE = 2.8 × 標準誤差。
  確かめ: 従った割合を規則ごとに別の書き方(groupby の後に割り算)で計算し、主の値と一致するか assert。
データ: data/derived/storyB_t2_rule_use.parquet
再現: comply.py の後に docker compose run --rm -T app python analyses/storyB_t2_rules/comply2.py
"""
import numpy as np
import pandas as pd

U = pd.read_parquet("data/derived/storyB_t2_rule_use.parquet")
U["start"] = pd.to_datetime(U.start, utc=True)
U["rule_date"] = pd.to_datetime(U.rule_date, utc=True)
rng = np.random.default_rng(0)


def per_rule(d, col="after"):
    g = d.groupby(["rid", col])[["nx", "ny"]].sum()
    g["p"] = g.nx / (g.nx + g.ny)
    w = g.p.unstack()
    w = w.dropna()
    return w


def stat(d, col="after"):
    w = per_rule(d, col)
    if len(w) == 0:
        return np.nan, np.nan, 0
    pooled = d[d[col]].nx.sum() / (d[d[col]].nx + d[d[col]].ny).sum() - d[~d[col]].nx.sum() / (d[~d[col]].nx + d[~d[col]].ny).sum()
    return (w[True] - w[False]).mean(), pooled, len(w)


def boot(d, col="after"):
    keep = per_rule(d, col).index
    d = d[d.rid.isin(keep)]
    est, pooled, n = stat(d, col)
    reps = d.repo_id.unique()
    G = {k: g for k, g in d.groupby("repo_id")}
    v = [stat(pd.concat([G[k] for k in rng.choice(reps, len(reps))]), col)[0] for _ in range(2000)]
    w = per_rule(d, col)
    alt = (d.groupby(["rid", col]).apply(lambda g: g.nx.sum() / (g.nx.sum() + g.ny.sum())).unstack().loc[w.index])
    assert np.allclose(alt[True] - alt[False], w[True] - w[False])
    return (f"{est*100:+.1f}pt [{np.nanpercentile(v, 2.5)*100:+.1f}, {np.nanpercentile(v, 97.5)*100:+.1f}]・MDE {2.8*np.nanstd(v)*100:.1f}pt"
            f"(規則 {n}・repo {len(reps)}・前 {w[False].mean()*100:.1f}% → 後 {w[True].mean()*100:.1f}%・回数で足すと {pooled*100:+.1f}pt)")


L = U[U.loads == True]  # noqa: E712
print("読み込むエージェント 後 − 前:", boot(L))
# 偽の日時(60 日前)。本当の日時より前の場面だけ
F = L[L.start < L.rule_date].copy()
F["fake_after"] = F.start >= F.rule_date - pd.Timedelta(days=60)
print("偽の日時(60 日前・本当の日時より前だけ):", boot(F, "fake_after"))
N = U[U.loads == False]  # noqa: E712
print("読み込まないエージェント 後 − 前:", boot(N))
print("\nエージェント別(読み込む側):")
for a, g in L.groupby("agent"):
    w = per_rule(g)
    print(f"  {a}: 規則 {len(w)}・後 − 前 {(w[True] - w[False]).mean()*100 if len(w) else float('nan'):+.1f}pt")
print("\n週ごと(読み込む側、規則の日時からの週、規則ごとの平均):")
L = L.assign(wk=((L.start - L.rule_date).dt.days // 7).clip(-9, 9))
g = L.groupby(["wk", "rid"])[["nx", "ny"]].sum()
g["p"] = g.nx / (g.nx + g.ny)
print(g.groupby("wk").p.agg(["mean", "size"]).round(3).to_string())

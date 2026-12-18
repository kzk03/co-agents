"""2026-12-17 確かめ 3 の集計: 条件ごとに acc > rej の割合(平均・合計の対数尤度)、95% 区間は人を単位の bootstrap 2000 回(seed 0)。
C・B では止められた案が文脈にそのまま出るので、それを写す方が尤度が高くなる(写しの偏り)。
そのため同じ組の C → B の動き(言葉を足すと acc − rej の差が acc 側に動くか、shift_BC)も出す。
分けて見る: 却下/中断、固有の部品の前の繰り返しあり(prior_repeat)/なし。
入力 tuning_rank_scores.parquet・tuning_rank_input.parquet、出力 data/derived/tuning_rank_tally.csv
再現 docker compose run --rm -T app python analyses/tuning_scope/tally_rank.py
"""
import numpy as np
import pandas as pd

D = "data/derived"
s = pd.read_parquet(f"{D}/tuning_rank_scores.parquet")
i = pd.read_parquet(f"{D}/tuning_rank_input.parquet")[["pid", "src", "user_id", "prior_repeat", "has_specific"]]
s = s.merge(i, on="pid")
s["win_mean"] = (s.acc_mean > s.rej_mean).astype(float)
s["win_sum"] = (s.acc_sum > s.rej_sum).astype(float)
rng = np.random.default_rng(0)


def ci(g, col):
    by = g.groupby("user_id")[col].agg(["sum", "count"])
    v = []
    for _ in range(2000):
        b = by.sample(len(by), replace=True, random_state=rng.integers(1 << 31))
        v.append(b["sum"].sum() / b["count"].sum())
    return np.percentile(v, [2.5, 97.5]).round(3)


rows = []
groups = [("all", s)] + [(f"src={k}", g) for k, g in s.groupby("src")] + \
         [(f"prior_repeat={k}", g) for k, g in s.groupby("prior_repeat")]
for name, g0 in groups:
    for cond, g in g0.groupby("cond"):
        lo, hi = ci(g, "win_mean")
        rows.append(dict(group=name, cond=cond, n=len(g), users=g.user_id.nunique(), win_mean=round(g.win_mean.mean(), 3),
                         lo=lo, hi=hi, win_sum=round(g.win_sum.mean(), 3)))
w = s.pivot_table(index=["pid", "user_id", "src", "prior_repeat"], columns="cond", values=["acc_mean", "rej_mean"]).dropna().reset_index()
w["shift"] = (((w["acc_mean"]["B"] - w["rej_mean"]["B"]) > (w["acc_mean"]["C"] - w["rej_mean"]["C"]))).astype(float)
w.columns = ["_".join(c).strip("_") for c in w.columns]
for name, g in [("all", w)] + [(f"src={k}", g) for k, g in w.groupby("src")] + [(f"prior_repeat={k}", g) for k, g in w.groupby("prior_repeat")]:
    lo, hi = ci(g.rename(columns={"shift": "v"}), "v")
    rows.append(dict(group=name, cond="shift_BC", n=len(g), users=g.user_id.nunique(), win_mean=round(g["shift"].mean(), 3), lo=lo, hi=hi))
out = pd.DataFrame(rows); out.to_csv(f"{D}/tuning_rank_tally.csv", index=False); print(out.to_string())

"""2026-12-17 調整の試しの集計。評価の組で、調整前(同じ 4bit、LoRA を外す)と調整後の「通った案が上」の割合と、
その差(調整後 − 調整前)。95% 区間は人を単位の bootstrap 2000 回(seed 0)。分けて見る: eval_seen/eval_unseen、generic_only、src。
基準(split.py に書いたもの): eval_seen・eval_unseen それぞれで、調整後の区間が 50% を超えれば「上がった」。
入力 tuning_dpo_eval.parquet・tuning_split.parquet、出力 data/derived/tuning_dpo_tally.csv
再現 docker compose run --rm -T app python analyses/tuning_scope/tally_dpo.py
"""
import numpy as np
import pandas as pd

D = "data/derived"
e = pd.read_parquet(f"{D}/tuning_dpo_eval.parquet").merge(
    pd.read_parquet(f"{D}/tuning_split.parquet")[["pid", "split", "user_id", "src", "generic_only"]], on="pid")
for m in ["base", "tuned"]:
    e[f"{m}_win"] = (e[f"{m}_acc_mean"] > e[f"{m}_rej_mean"]).astype(float)
    e[f"{m}_win_sum"] = (e[f"{m}_acc_sum"] > e[f"{m}_rej_sum"]).astype(float)
e["diff"] = e.tuned_win - e.base_win
rng = np.random.default_rng(0)


def ci(g, col):
    by = g.groupby("user_id")[col].agg(["sum", "count"])
    v = []
    for _ in range(2000):
        b = by.sample(len(by), replace=True, random_state=rng.integers(1 << 31))
        v.append(b["sum"].sum() / b["count"].sum())
    return [round(x, 3) for x in np.percentile(v, [2.5, 97.5])]


rows = []
groups = [("all_eval", e)] + [(f"split={k}", g) for k, g in e.groupby("split")] + \
         [(f"generic_only={k}", g) for k, g in e.groupby("generic_only")] + [(f"src={k}", g) for k, g in e.groupby("src")]
for name, g in groups:
    r = dict(group=name, n=len(g), users=g.user_id.nunique())
    for col in ["base_win", "tuned_win", "diff"]:
        lo, hi = ci(g, col); r.update({col: round(g[col].mean(), 3), f"{col}_lo": lo, f"{col}_hi": hi})
    r.update(base_win_sum=round(g.base_win_sum.mean(), 3), tuned_win_sum=round(g.tuned_win_sum.mean(), 3))
    rows.append(r)
out = pd.DataFrame(rows); out.to_csv(f"{D}/tuning_dpo_tally.csv", index=False)
print(out.to_string())

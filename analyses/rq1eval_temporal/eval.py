"""(1) 判定役の答え(人が止める確率)で、後のセッションの止めを当てられるかを条件ごとに比べる。
指標: AUC(正例が負例より高い確率の割合、同点は 0.5)、50 以上を YES としたときの 当てた − 誤って止めた(Youden)。
区間: 人を単位に bootstrap 2,000 回・seed 0(正例・負例を人ごとに束ねて抜く)、MDE = 2.8 × SE。補っていない人を主、全員も併記。
出力: data/derived/rq1eval_temporal_eval.csv
再現: docker compose run --rm -T app python analyses/rq1eval_temporal/eval.py
"""
import json
import os
import re

import numpy as np
import pandas as pd

D = "data/derived/rq1eval_temporal"
T = pd.read_parquet(f"{D}/targets.parquet")
rows = []
for x in T.itertuples():
    for cond in ["N", "0", "S"]:
        fn = f"{D}/judge_outputs/{x.tid}_{cond}.json"
        if not os.path.exists(fn):
            continue
        res = json.load(open(fn)).get("result", "")
        m = re.search(r"\d+(\.\d+)?", res)
        rows.append({"tid": x.tid, "cond": cond, "p": float(m.group()) if m else np.nan, "y": x.y, "user_id": x.user_id,
                     "補ったuser": x.補ったuser})
J = pd.DataFrame(rows)
print(f"答え {len(J)}・読めない {J.p.isna().sum()}")
print(J.groupby(["cond", "y"]).p.agg(["mean", "median", "count"]).round(1).to_string())


def auc(g):
    a, b = g[g.y == 1].p.dropna().to_numpy(), g[g.y == 0].p.dropna().to_numpy()
    if not len(a) or not len(b):
        return np.nan
    return ((a[:, None] > b[None, :]).mean() + 0.5 * (a[:, None] == b[None, :]).mean())


def youden(g):
    a, b = g[g.y == 1].p, g[g.y == 0].p
    return (a >= 50).mean() - (b >= 50).mean()


W = J.pivot_table(index=["tid", "y", "user_id", "補ったuser"], columns="cond", values="p").dropna().reset_index()
rng = np.random.default_rng(0)
out = []
for scope, w in [("補っていない人", W[~W["補ったuser"]]), ("全員", W)]:
    users = w.user_id.unique()
    idx = {u: np.flatnonzero(w.user_id.values == u) for u in users}
    L = {c: w.assign(p=w[c])[["y", "p"]] for c in ["N", "0", "S"]}
    for name, f in [("AUC", auc), ("Youden", youden)]:
        for c in ["N", "0", "S"]:
            out.append({"範囲": scope, "指標": name, "比べ": c, "人": len(users), "正例": int(w.y.sum()), "負例": int((1 - w.y).sum()),
                        "差": round(f(L[c]), 3)})
        for x, y in [("N", "0"), ("N", "S"), ("S", "0")]:
            est = f(L[x]) - f(L[y])
            bs = []
            for _ in range(2000):
                ii = np.concatenate([idx[u] for u in rng.choice(users, len(users))])
                bs.append(f(L[x].iloc[ii]) - f(L[y].iloc[ii]))
            bs = np.array(bs)
            bs = bs[~np.isnan(bs)]
            lo, hi = np.percentile(bs, [2.5, 97.5])
            out.append({"範囲": scope, "指標": name, "比べ": f"{x}−{y}", "人": len(users), "正例": int(w.y.sum()), "負例": int((1 - w.y).sum()),
                        "差": round(est, 3), "下": round(lo, 3), "上": round(hi, 3), "MDE": round(2.8 * bs.std(), 3)})
o = pd.DataFrame(out)
o.to_csv("data/derived/rq1eval_temporal_eval.csv", index=False)
print(o.to_string(index=False))

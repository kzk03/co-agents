"""まとめの図(Artifact)用の数字を JSON に書き出す。行為の大分類ごとの止められる率(‰)と、ユーザー単位ブートストラップ 95% 区間。"""
import json, sys
import duckdb, numpy as np, pandas as pd
sys.path.insert(0, "lib")
from plotstyle import group
d = duckdb.sql("""select user_id, action, outcome from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and action not in ('plan_approval','question')""").df()
d["grp"] = d.action.map(group)
d["v"] = d.outcome.isin(["rejected", "interrupted"]).astype(int)
lab = pd.read_parquet("data/derived/veto_labels.parquet")
lab = lab[~lab.is_entireio.fillna(False)]
lab["grp"] = lab.act.map(group)
res = lab[lab.label_k3 == "やめさせた"].groupby("grp").size()
agg = d.groupby(["user_id", "grp"]).agg(n=("v", "size"), v=("v", "sum")).reset_index()
users = agg.user_id.unique(); rng = np.random.default_rng(5)
piv_n = agg.pivot(index="user_id", columns="grp", values="n").fillna(0)
piv_v = agg.pivot(index="user_id", columns="grp", values="v").fillna(0)
bs = []
for _ in range(1000):
    ii = rng.integers(0, len(users), len(users))
    bs.append(1000 * piv_v.iloc[ii].sum() / piv_n.iloc[ii].sum())
bs = pd.DataFrame(bs)
tot = agg.groupby("grp").agg(n=("n", "sum"), v=("v", "sum"))
out = []
for g, r in tot.iterrows():
    if r.v < 15: continue
    out.append(dict(grp=g, calls=int(r.n), vetoes=int(r.v), rate=round(1000 * r.v / r.n, 2),
                    lo=round(bs[g].quantile(.025), 2), hi=round(bs[g].quantile(.975), 2),
                    reserve=int(res.get(g, 0)), reserve_rate=round(1000 * res.get(g, 0) / r.n, 2)))
out.sort(key=lambda x: -x["rate"])
json.dump(out, open("data/derived/viz/veto_rate_by_group.json", "w"), ensure_ascii=False, indent=1)
for x in out: print(x)

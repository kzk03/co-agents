"""2026-12-17 文脈を広げる確かめの集計(gpu/rank_long.py の出力)。
入力: data/derived/tuning_rank_long_scores.parquet(pid×cond: L 直前だけ / H 会話全体 / HM 会話全体+md)
      data/derived/tuning_rank_input_long.parquet(pid・user_id・md の有無)
指標: acc > rej になった割合(平均・合計の 2 通り)。HM は md のある組だけ意味があるので、md のある組で L・H・HM を比べる。
信頼区間: user_id 単位のブートストラップ 2,000 回(95%)。条件どうしの差は同じ組の対での差。
出力: data/derived/tuning_long_tally.csv
再現: docker compose run --rm -T app python analyses/tuning_scope/tally_long.py
"""
import numpy as np, pandas as pd
s = pd.read_parquet("data/derived/tuning_rank_long_scores.parquet")
inp = pd.read_parquet("data/derived/tuning_rank_input_long.parquet")
key = "pid" if "pid" in inp else inp.columns[0]
has_md = inp["md"].fillna("").str.len() > 0 if "md" in inp else None
meta = pd.DataFrame({"pid": inp[key], "user_id": inp["user_id"].fillna("na"), "has_md": has_md})
rng = np.random.default_rng(0)
rows = []
for m in ["mean", "sum"]:
    w = s.assign(win=(s[f"acc_{m}"] > s[f"rej_{m}"]).astype(float)).pivot(index="pid", columns="cond", values="win").reset_index().merge(meta, on="pid")
    for subset, d in [("all", w), ("md_only", w[w.has_md])]:
        conds = [c for c in ["L", "H", "HM"] if c in d and d[c].notna().all()]
        users = d.user_id.unique(); g = {u: d.index[d.user_id == u].values for u in users}
        def stat(idx):
            x = d.loc[idx]; out = {c: x[c].mean() for c in conds}
            for a, b in [("H", "L"), ("HM", "H"), ("HM", "L")]:
                if a in conds and b in conds: out[f"{a}-{b}"] = (x[a] - x[b]).mean()
            return out
        point = stat(d.index); boots = []
        for _ in range(2000):
            idx = np.concatenate([g[u] for u in rng.choice(users, len(users))]); boots.append(stat(idx))
        b = pd.DataFrame(boots)
        for k, v in point.items():
            rows.append(dict(metric=m, subset=subset, n=len(d), users=len(users), stat=k, value=round(v * 100, 1),
                             lo=round(b[k].quantile(.025) * 100, 1), hi=round(b[k].quantile(.975) * 100, 1)))
r = pd.DataFrame(rows); r.to_csv("data/derived/tuning_long_tally.csv", index=False); print(r.to_string(index=False))

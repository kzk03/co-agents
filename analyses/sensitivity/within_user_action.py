"""ZZ5: 同じ人の中で、重い行為を止めたときとそれ以外を止めたときで、止めた後の形が違うか。
重い行為・それ以外の両方を 2 件以上止めた人について、人ごとの割合の差(重い − それ以外)の平均と区間。
出力: data/derived/within_user_action.csv
実行: docker compose run --rm -T app python analyses/sensitivity/within_user_action.py
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import HEAVY_GROUPS, group  # noqa: E402

v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外")].copy()
s = pd.read_parquet("data/derived/stop_split.parquet", columns=["tool_call_id", "stop_kind"])
v = v.merge(s, on="tool_call_id", how="left")
v["lab4"] = v.label_k3.where(v.label_k3 != "やめさせた", v.stop_kind.map({"別の作業に移った": "別の作業に変えさせた"}).fillna("止めたまま"))
v["heavy"] = v.act.map(group).isin(HEAVY_GROUPS)
cnt = v.groupby(["user_id", "heavy"]).size().unstack().fillna(0)
users = cnt[(cnt[True] >= 2) & (cnt[False] >= 2)].index
x = v[v.user_id.isin(users)]
rng = np.random.default_rng(22)
rows = []
for lab in ["直させた", "別の作業に変えさせた", "止めたまま", "確認してから通した"]:
    p = x.assign(y=(x.lab4 == lab)).groupby(["user_id", "heavy"]).y.mean().unstack()
    d = (p[True] - p[False]) * 100
    bs = [d.sample(len(d), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)]
    rows.append(dict(止めた後=lab, 重い行為の割合=round(p[True].mean() * 100, 1), それ以外の割合=round(p[False].mean() * 100, 1),
                     差の平均=round(d.mean(), 1), 下限=round(np.percentile(bs, 2.5), 1), 上限=round(np.percentile(bs, 97.5), 1)))
res = pd.DataFrame(rows)
res.to_csv("data/derived/within_user_action.csv", index=False)
print(f"重い行為・それ以外の両方を 2 件以上止めた人 {len(users)} 人(ポイント)")
print(res.to_string(index=False))

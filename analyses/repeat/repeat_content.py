"""I1: 同じ人が同じ行為を別のセッションで繰り返し止めるとき、理由の中身(決まった語の型)まで同じか。

同じ人・同じ行為の、別のセッションでの止めた場面の組について、理由の型の重なり(Jaccard)を出し、
比べる相手として、同じ行為を別の人が止めた場面の組の重なりと比べる。
中身なしの場面(どの型にも当たらない)は除く。
出力: data/derived/repeat_content.csv
実行: docker compose run --rm -T app python analyses/repeat/repeat_content.py
"""
import itertools
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import group  # noqa: E402
from reason_words import RX  # noqa: E402

v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外")].copy()
v["grp"] = v.act.map(group)
TYPES = [k for k in RX if k != "続けて"]
v["types"] = v.reason_text.fillna("").map(lambda s: frozenset(k for k in TYPES if RX[k].search(str(s))))
v = v[v.types.map(len) > 0]
rng = np.random.default_rng(6)


def jac(a, b):
    return len(a & b) / len(a | b)


same, other = [], []
for (u, g), d in v.groupby(["user_id", "grp"]):
    ses = d.groupby("session_id").types.first()
    if len(ses) < 2:
        continue
    for a, b in itertools.combinations(ses.tolist(), 2):
        same.append((g, jac(a, b)))
        # 比べる相手: 同じ行為を止めた別の人の場面を 1 つ無作為に
        pool = v[(v.grp == g) & (v.user_id != u)].types.tolist()
        if pool:
            other.append((g, jac(a, pool[rng.integers(len(pool))])))
s = pd.DataFrame(same, columns=["grp", "j"])
o = pd.DataFrame(other, columns=["grp", "j"])
res = pd.DataFrame({"同じ人の組": s.groupby("grp").j.mean(), "別の人との組": o.groupby("grp").j.mean(),
                    "組の数": s.groupby("grp").size()}).round(3).sort_values("組の数", ascending=False)
res.loc["(全体)"] = [round(s.j.mean(), 3), round(o.j.mean(), 3), len(s)]
res.to_csv("data/derived/repeat_content.csv")
pd.set_option("display.width", 200)
print("理由の型の重なり(Jaccard、0〜1。同じ人・同じ行為の、別のセッションどうし)")
print(res.to_string())
print(f"\nまったく同じ型の組: 同じ人 {(s.j == 1).mean():.0%}、別の人 {(o.j == 1).mean():.0%}")

"""BBB1: 同じ人が計画を繰り返し拒否するとき、理由の型(lib/reason_words.py、続けて を除く)は別の人より重なるか。
別々のセッションでの計画の拒否どうしの Jaccard を、同じ人 / 別の人 で比べる。
出力: data/derived/plan_repeat.csv
実行: docker compose run --rm -T app python analyses/plans/plan_repeat.py
"""
import itertools
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from reason_words import RX  # noqa: E402

T = [k for k in RX if k != "続けて"]
r = pd.read_csv("data/derived/plan_rejects.csv")
u = duckdb.sql("select distinct session_id, user_id from 'data/derived/tool_calls_cond.parquet'").df()
r = r.merge(u, on="session_id")
r["types"] = r.text.fillna("").map(lambda s: frozenset(k for k in T if RX[k].search(str(s))))
r = r[r.types.map(len) > 0]
rng = np.random.default_rng(24)
pool = r.types.tolist()
same, other = [], []
for uid, g in r.groupby("user_id"):
    ses = g.groupby("session_id").types.first()
    if len(ses) < 2:
        continue
    for a, b in itertools.combinations(ses.tolist()[:20], 2):
        same.append(len(a & b) / len(a | b))
        c = pool[rng.integers(len(pool))]
        other.append(len(a & c) / len(a | c))
res = pd.DataFrame({"比べ方": ["同じ人の別々のセッション", "別の人と組ませる"], "Jaccard": [np.mean(same), np.mean(other)], "組": [len(same), len(other)]}).round(3)
res.to_csv("data/derived/plan_repeat.csv", index=False)
print(f"計画を 2 つ以上のセッションで拒否した人 {r.groupby('user_id').session_id.nunique().ge(2).sum()} 人")
print(res.to_string(index=False))

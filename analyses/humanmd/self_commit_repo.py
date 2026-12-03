"""DDD8: 「commit は人がやる」は人ごとか、リポジトリごとか(Human.md を人単位で書くか、リポジトリ単位で書くか)。
commit が起きたセッションが 3 以上のリポジトリを 2 つ以上持つ人について、リポジトリごとの「人が自分で commit した」割合が、
同じ人の別のリポジトリでどれくらい一致するか(ほぼ自分で(80% 以上)/ ほぼ任せる(20% 以下)/ 混ぜる の一致)を見る。
比べる基準: 別の人のリポジトリを組にしたときの一致。
出力: data/derived/self_commit_repo.csv
実行: docker compose run --rm -T app python analyses/humanmd/self_commit_repo.py
"""
import itertools
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from self_commit import sessions  # noqa: E402

con = duckdb.connect()
s = sessions(con)
rp = con.sql("select session_id, any_value(repo_id) repo_id from 'data/derived/tool_calls_cond.parquet' group by 1").df().set_index("session_id").repo_id
s["repo"] = s.session_id.map(rp)
r = s.groupby(["user_id", "repo"]).agg(n=("self", "size"), h=("self", "mean")).reset_index()
r = r[r.n >= 3]
r["型"] = pd.cut(r.h, [-0.01, 0.2, 0.8, 1.0], labels=["任せる", "混ぜる", "自分で"]).astype(str)
multi = r.groupby("user_id").filter(lambda g: len(g) >= 2)
same = [(a.型 == b.型, abs(a.h - b.h)) for _, g in multi.groupby("user_id") for a, b in itertools.combinations(g.itertuples(), 2)]
rng = np.random.default_rng(101)
rows = multi.reset_index(drop=True)
other = []
for _ in range(20000):
    i, j = rng.integers(len(rows), size=2)
    if rows.user_id[i] != rows.user_id[j]:
        other.append((rows.型[i] == rows.型[j], abs(rows.h[i] - rows.h[j])))
    if len(other) >= 5000:
        break
res = pd.DataFrame([dict(組="同じ人の別のリポジトリ", 組の数=len(same), 型の一致=round(np.mean([x for x, _ in same]) * 100, 1), 割合の差=round(np.mean([y for _, y in same]) * 100, 1)),
                    dict(組="別の人のリポジトリ", 組の数=len(other), 型の一致=round(np.mean([x for x, _ in other]) * 100, 1), 割合の差=round(np.mean([y for _, y in other]) * 100, 1))])
res.to_csv("data/derived/self_commit_repo.csv", index=False)
print(f"リポジトリを 2 つ以上持つ人 {multi.user_id.nunique()} 人({len(multi)} リポジトリ)")
print(res.to_string(index=False))
k = multi.groupby("user_id").型.agg(lambda x: "自分で" in set(x))
print(f"どこかのリポジトリで「自分で」の人 {k.sum()} 人のうち、すべてのリポジトリで「自分で」: {multi[multi.user_id.isin(k[k].index)].groupby('user_id').型.agg(lambda x: set(x) == {'自分で'}).sum()} 人")

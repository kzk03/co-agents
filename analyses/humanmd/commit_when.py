"""DDD23: commit を人とエージェントで分け合う人は、どんなときに自分で commit するか(push_when.py の commit 版)。
lib/self_commit.py の判定で、混ぜる人(人が commit した割合 20〜80%、commit が起きたセッション 5 以上)について、
セッションのブランチが main・master か それ以外 かで、人が commit した割合を比べる(同じ人の中、同じ人の同じリポジトリの中)。
出力: data/derived/commit_when.csv
実行: docker compose run --rm -T app python analyses/humanmd/commit_when.py
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from self_commit import sessions  # noqa: E402

con = duckdb.connect()
s = sessions(con)
u = s.groupby("user_id").agg(n=("self", "size"), h=("self", "mean"))
mix = u[(u.n >= 5) & (u.h > 0.2) & (u.h < 0.8)].index
meta = con.sql("select session_id, any_value(session_branch) b, any_value(repo_id) r from 'data/derived/tool_calls_cond.parquet' group by 1").df().set_index("session_id")
m = s[s.user_id.isin(mix)].copy()
m["main"] = m.session_id.map(meta.b).fillna("").str.lower().isin(["main", "master"])
m["repo"] = m.session_id.map(meta.r)
t = m.groupby("main").agg(セッション=("self", "size"), 人が_commit=("self", "mean"))
t["人が_commit"] = (t.人が_commit * 100).round(1)
t.index = t.index.map({True: "main・master", False: "それ以外のブランチ"})
t.to_csv("data/derived/commit_when.csv")
print(f"混ぜる人 {len(mix)} 人のセッションで、人が commit した割合(%)")
print(t.to_string())
rng = np.random.default_rng(151)
for name, keys in [("同じ人の中", ["user_id"]), ("同じ人の同じリポジトリの中", ["user_id", "repo"])]:
    w = m.groupby(keys + ["main"]).self.mean().unstack().dropna()
    d = (w[True] - w[False]) * 100
    bs = [d.sample(len(d), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)] if len(d) >= 3 else [np.nan]
    print(f"{name}(両方ある {len(d)} 組): main − それ以外 {d.mean():+.1f} ポイント [{np.nanpercentile(bs, 2.5):+.1f}, {np.nanpercentile(bs, 97.5):+.1f}]")

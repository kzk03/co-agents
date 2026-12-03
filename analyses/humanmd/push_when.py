"""DDD12: push を人とエージェントで分け合う人は、どんなときに自分で push するか(Human.md の「どんなときに」)。
self_push.py と同じ判定で、push が起きたセッションを 人が push / エージェントが push に分ける。
混ぜる人(人が push した割合 20〜80%、push が起きたセッション 5 以上)について、セッションのブランチ(tool_calls_cond.session_branch)が
main・master か それ以外 かで、人が push した割合を比べる(人ごとの平均・同じ人の中の差)。
出力: data/derived/push_when.csv
実行: docker compose run --rm -T app python analyses/humanmd/push_when.py
"""
import contextlib
import io
import runpy

import duckdb
import numpy as np
import pandas as pd

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ns = runpy.run_path("analyses/humanmd/self_push.py", run_name="sp")
s, u = ns["s"], ns["u"]
br = duckdb.sql("select session_id, any_value(session_branch) b from 'data/derived/tool_calls_cond.parquet' group by 1").df().set_index("session_id").b
s["main"] = s.session_id.map(br).fillna("").str.lower().isin(["main", "master"])
mix = u[(u.自分で > 0.2) & (u.自分で < 0.8)].index
m = s[s.user_id.isin(mix)]
w = m.groupby(["user_id", "main"]).self.mean().unstack().dropna()
d = (w[True] - w[False]) * 100
rng = np.random.default_rng(131)
bs = [d.sample(len(d), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)]
t = m.groupby("main").agg(セッション=("self", "size"), 人が_push=("self", "mean"))
t["人が_push"] = (t.人が_push * 100).round(1)
t.index = t.index.map({True: "main・master", False: "それ以外のブランチ"})
t.to_csv("data/derived/push_when.csv")
print(f"混ぜる人 {len(mix)} 人のセッションで、人が push した割合(%)")
print(t.to_string())
print(f"同じ人の中(両方ある {len(d)} 人): main − それ以外 {d.mean():+.1f} ポイント [{np.percentile(bs, 2.5):+.1f}, {np.percentile(bs, 97.5):+.1f}]")
print(f"(全員では main のセッション {s.main.mean() * 100:.0f}%)")
# 確かめ: 同じ人の同じリポジトリの中(main のセッションとそれ以外のセッションの両方がある (人, リポジトリ))
rp = duckdb.sql("select session_id, any_value(repo_id) r from 'data/derived/tool_calls_cond.parquet' group by 1").df().set_index("session_id").r
m = m.assign(repo=m.session_id.map(rp))
w2 = m.groupby(["user_id", "repo", "main"]).self.mean().unstack().dropna()
d2 = (w2[True] - w2[False]) * 100
bs2 = [d2.sample(len(d2), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)]
print(f"同じ人の同じリポジトリの中(両方ある {len(w2)} 組・{w2.index.get_level_values(0).nunique()} 人): main − それ以外 {d2.mean():+.1f} ポイント [{np.percentile(bs2, 2.5):+.1f}, {np.percentile(bs2, 97.5):+.1f}]")

"""SS1: セッション開始時点に定義ファイル(CLAUDE.md・AGENTS.md など)があるかで、止める率と止めた後の形が違うか。
全体での比較と、同じ人の中での比較(定義ファイルのあるセッションと無いセッションの両方がある人。人ごとの率の差の平均)。
出力: data/derived/has_def.csv
実行: docker compose run --rm -T app python analyses/rules/has_def.py
"""
import duckdb
import numpy as np
import pandas as pd

c = duckdb.sql("""select session_id, user_id, action, outcome from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and action not in ('plan_approval','question')""").df()
sd = pd.read_parquet("data/derived/session_defs.parquet", columns=["session_id", "n_def"])
c = c.merge(sd, on="session_id", how="left")
c = c[c.n_def.notna()]
c["has"] = c.n_def > 0
c["veto"] = c.outcome.isin(["rejected", "interrupted"])
t = c.groupby("has").agg(セッション=("session_id", "nunique"), 呼び出し=("veto", "size"), 止める率=("veto", "mean"))
t["止める率"] = (1000 * t.止める率).round(2)
t.index = t.index.map({True: "定義ファイルあり", False: "なし"})
print(t.to_string())
pu = c.groupby(["user_id", "has"]).veto.mean().unstack().dropna()
d = (pu[True] - pu[False]) * 1000
rng = np.random.default_rng(19)
bs = [d.sample(len(d), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)]
print(f"\n同じ人の中(両方ある {len(pu)} 人): 止める率の差(あり − なし)の平均 {d.mean():+.2f}‰ [{np.percentile(bs, 2.5):+.2f}, {np.percentile(bs, 97.5):+.2f}]")
v = pd.read_parquet("data/derived/veto_labels.parquet", columns=["tool_call_id", "session_id", "label_k3", "is_entireio"])
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外")].merge(sd, on="session_id", how="left").dropna(subset=["n_def"])
m = pd.crosstab(v.n_def > 0, v.label_k3, normalize="index").mul(100).round(1)
m.index = m.index.map({True: "定義ファイルあり", False: "なし"})
print("\n止めた後(%):")
print(m.to_string())
t.to_csv("data/derived/has_def.csv")

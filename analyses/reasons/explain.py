"""WW2: エージェントに説明を求める止め方(人が理解するために止める)の割合と、止めた後の形。
説明を求める = explain / why (are|did|do) you / what are you (doing|trying) / walk me through / tell me (why|what|how) /
               説明して / なぜ / なんで / どうして / 何をして
出力: data/derived/explain.csv
実行: docker compose run --rm -T app python analyses/reasons/explain.py
"""
import re
import sys

import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import group  # noqa: E402

EX = re.compile(r"(?i)\bexplain\b|\bwhy (are|did|do|would|is) you\b|\bwhat are you (doing|trying)\b|\bwalk me through\b|"
                r"\btell me (why|what|how)\b|説明して|説明を|なぜ|なんで|どうして|何をして")
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外")].copy()
s = pd.read_parquet("data/derived/stop_split.parquet", columns=["tool_call_id", "stop_kind"])
v = v.merge(s, on="tool_call_id", how="left")
v["lab4"] = v.label_k3.where(v.label_k3 != "やめさせた", v.stop_kind.map({"別の作業に移った": "別の作業に変えさせた"}).fillna("止めたまま"))
v["explain"] = v.reason_text.fillna("").map(lambda t: bool(EX.search(str(t))))
v["grp"] = v.act.map(group)
print(f"説明を求める止め方: {v.explain.mean():.1%}({int(v.explain.sum())} 件)")
t = pd.crosstab(v.explain, v.lab4, normalize="index").mul(100).round(1)
t["件数"] = v.explain.value_counts()
print(t.to_string())
g = (v.groupby("grp").explain.mean() * 100).round(1)
g = g[v.grp.value_counts().reindex(g.index) >= 40].sort_values(ascending=False)
print("\n行為ごと(%):", g.to_dict())
t.to_csv("data/derived/explain.csv")

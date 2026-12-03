"""AA3・AA2: 頼まれていたか で止めた後の 4 区分が違うか(重い行為)。止めた回数の多いセッションへの集まり。
出力: data/derived/requested_mix.csv
実行: docker compose run --rm -T app python analyses/labels/requested_mix.py
"""
import sys

import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import HEAVY_GROUPS, group  # noqa: E402

v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外")].copy()
s = pd.read_parquet("data/derived/stop_split.parquet", columns=["tool_call_id", "stop_kind"])
v = v.merge(s, on="tool_call_id", how="left")
v["lab4"] = v.label_k3.where(v.label_k3 != "やめさせた",
                             v.stop_kind.map({"別の作業に移った": "別の作業に変えさせた"}).fillna("止めたまま"))
h = v[v.act.map(group).isin(HEAVY_GROUPS)].copy()
h["頼まれていた"] = h.requested.astype("boolean").fillna(False).map({True: "頼まれていた", False: "頼まれていない"})
t = pd.crosstab(h.頼まれていた, h.lab4, normalize="index").mul(100).round(1)
t["件数"] = h.頼まれていた.value_counts()
t.to_csv("data/derived/requested_mix.csv")
pd.set_option("display.width", 200)
print("== AA3 重い行為: 頼まれていたか × 止めた後(%)")
print(t.to_string())
n = v.groupby("session_id").size()
print("\n== AA2 1 セッションあたりの止めた回数: 中央値", int(n.median()), "、5 回以上のセッション", int((n >= 5).sum()),
      f"({(n >= 5).mean():.0%})が止めた場面の {n[n >= 5].sum() / n.sum():.0%} を占める。10 回以上 {int((n >= 10).sum())} セッションで {n[n >= 10].sum() / n.sum():.0%}")

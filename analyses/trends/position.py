"""F4: セッションの中の位置(序盤・中盤・終盤)で、止める率と止めた後の内訳が変わるか。

位置 = そのセッションの中で何番目のツール呼び出しか ÷ セッションの呼び出し数(0〜1)。3 等分する。
あわせて、セッションの最初の人の発話から何回目の人の発話の後か(1 回目・2〜3 回目・4 回目以降)でも見る。
出力: data/derived/position.csv
実行: docker compose run --rm -T app python analyses/trends/position.py
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import HEAVY_GROUPS, group  # noqa: E402

c = duckdb.sql("""select session_id, turn_number t, tool_call_id, action, outcome, prompt_t
                  from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and action not in ('plan_approval','question')""").df()
c = c.sort_values(["session_id", "t"])
c["rank"] = c.groupby("session_id").cumcount()
c["n"] = c.groupby("session_id").t.transform("size")
c = c[c.n >= 10]  # 呼び出しが 10 回未満のセッションは位置が粗いので除く
c["pos"] = pd.cut(c["rank"] / c.n, [-0.01, 1 / 3, 2 / 3, 1.0], labels=["序盤", "中盤", "終盤"])
c["veto"] = c.outcome.isin(["rejected", "interrupted"]).astype(int)
c["heavy"] = c.action.map(group).isin(HEAVY_GROUPS)
lab = pd.read_parquet("data/derived/veto_labels.parquet", columns=["tool_call_id", "label_k3"])
c = c.merge(lab, on="tool_call_id", how="left")

rows = []
for pos, g in c.groupby("pos", observed=True):
    vv = g[g.label_k3.isin(["やめさせた", "確認してから通した", "直させた"])]
    rows.append(dict(位置=pos, 呼び出し=len(g), 止める率_全行為=1000 * g.veto.mean(),
                     止める率_重い行為=1000 * g[g.heavy].veto.mean(), 重い行為の割合=100 * g.heavy.mean(),
                     止めた件数=len(vv), やめさせた=100 * (vv.label_k3 == "やめさせた").mean(),
                     直させた=100 * (vv.label_k3 == "直させた").mean(),
                     確認してから通した=100 * (vv.label_k3 == "確認してから通した").mean()))
res = pd.DataFrame(rows).round(2)
res.to_csv("data/derived/position.csv", index=False)
pd.set_option("display.width", 220)
print(f"対象: 呼び出し 10 回以上のセッション {c.session_id.nunique():,}、呼び出し {len(c):,}")
print(res.to_string(index=False))

# 何回目の人の発話の後か
c["turn_k"] = c.groupby("session_id").prompt_t.rank(method="dense")
c["turn_bin"] = pd.cut(c.turn_k, [0, 1, 3, np.inf], labels=["1 回目の指示の後", "2〜3 回目", "4 回目以降"])
r2 = c.groupby("turn_bin", observed=True).agg(呼び出し=("veto", "size"), 止める率=("veto", "mean"))
r2["止める率"] *= 1000
print("\n人の指示の何回目の後か(全行為、‰):")
print(r2.round(2).to_string())

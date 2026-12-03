"""F5: やめさせた を「別の作業に変えさせた」(止めた後、エージェントが別の作業を通した)と
「止めたまま」(何もせず止まった・質問で返した)に分けて、行為ごとの内訳を出し直す。
入力: veto_labels.parquet、stop_split.parquet(analyses/labels/split_stop.py)
出力: data/derived/split_mix.csv
実行: docker compose run --rm -T app python analyses/labels/split_mix.py
"""
import sys

import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import group  # noqa: E402

LABS = ["止めたまま", "別の作業に変えさせた", "確認してから通した", "直させた"]
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & v.label_k3.isin(["やめさせた", "確認してから通した", "直させた"])].copy()
s = pd.read_parquet("data/derived/stop_split.parquet", columns=["tool_call_id", "stop_kind"])
v = v.merge(s, on="tool_call_id", how="left")
v["lab4"] = v.label_k3
v.loc[v.label_k3 == "やめさせた", "lab4"] = v.stop_kind.map(
    {"別の作業に移った": "別の作業に変えさせた", "何もせず止まった": "止めたまま", "質問で返した": "止めたまま"})
v["grp"] = v.act.map(group)
keep = ["サブエージェントの起動", "commit", "push", "ネットワーク・Web", "テスト・ビルド", "実行", "ファイル編集", "読み取り"]


def mix(d):
    t = pd.crosstab(d.grp, d.lab4).reindex(index=keep, columns=LABS).fillna(0)
    p = (t.div(t.sum(axis=1), axis=0) * 100).round(1)
    p["n"] = t.sum(axis=1).astype(int)
    return p


pd.set_option("display.width", 220)
m = mix(v)
m.to_csv("data/derived/split_mix.csv")
print("全体(%):", (v.lab4.value_counts(normalize=True) * 100).round(1).reindex(LABS).to_dict())
print("\n== 行為ごと(%)")
print(m.to_string())
cap = v.sample(frac=1, random_state=0).groupby("user_id").head(5)
print("\n== 1 人 5 件まで(%)")
print(mix(cap).to_string())

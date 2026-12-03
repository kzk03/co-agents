"""G2 の続き: 同じ人が同じ行為を止めるのが 2 回目以降(前のセッションで同じ行為を止めたことがある)のとき、
止めた後の内訳(止めたまま / 別の作業に変えさせた / 確認してから通した / 直させた)と、理由の文の型が、初めてのときと違うか。
出力: data/derived/repeat_kind.csv
実行: docker compose run --rm -T app python analyses/repeat/repeat_kind.py
"""
import sys

import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import group  # noqa: E402
from reason_words import RX  # noqa: E402

v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外")].copy()
s = pd.read_parquet("data/derived/stop_split.parquet", columns=["tool_call_id", "stop_kind"])
v = v.merge(s, on="tool_call_id", how="left")
v["lab4"] = v.label_k3.where(v.label_k3 != "やめさせた",
                             v.stop_kind.map({"別の作業に移った": "別の作業に変えさせた"}).fillna("止めたまま"))
v["grp"] = v.act.map(group)
v = v.sort_values("ts")
first_sess = v.groupby(["user_id", "grp"]).session_id.transform("first")
v["回目"] = (v.session_id != first_sess).map({False: "初めてのセッション", True: "後のセッション(繰り返し)"})
pd.set_option("display.width", 220)
t = pd.crosstab(v["回目"], v.lab4, normalize="index").mul(100).round(1)
t["件数"] = v["回目"].value_counts()
print("== 止めた後の内訳(%)")
print(t.to_string())
for k, rx in RX.items():
    v[k] = v.reason_text.fillna("").map(lambda x: bool(rx.search(str(x))))
r = (v.groupby("回目")[list(RX)].mean() * 100).round(1).T
print("\n== 理由の文の型(%)")
print(r.to_string())
heavy = v.grp.isin(["commit", "push", "テスト・ビルド", "ファイル編集"])
t2 = pd.crosstab(v[heavy]["回目"], v[heavy].lab4, normalize="index").mul(100).round(1)
t2["件数"] = v[heavy]["回目"].value_counts()
print("\n== commit・push・テスト・ビルド・ファイル編集だけ(%)")
print(t2.to_string())
pd.concat({"全体": t, "繰り返しの多い行為": t2}).to_csv("data/derived/repeat_kind.csv")

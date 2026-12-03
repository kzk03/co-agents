"""Y2: 行動で決めたラベル(4 区分)と、データセットの作者が LLM で付けた押し返しのラベル(prompt_pushback)の照らし合わせ。
正解には使わない。止めた直後の人の発話に付いたラベルとの重なりを見るだけ。
出力: data/derived/pushback_check.csv
実行: docker compose run --rm -T app python analyses/labels/pushback_check.py
"""
import pandas as pd

v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外")].copy()
s = pd.read_parquet("data/derived/stop_split.parquet", columns=["tool_call_id", "stop_kind"])
v = v.merge(s, on="tool_call_id", how="left")
v["lab4"] = v.label_k3.where(v.label_k3 != "やめさせた",
                             v.stop_kind.map({"別の作業に移った": "別の作業に変えさせた"}).fillna("止めたまま"))
t = pd.crosstab(v.lab4, v.next_pushback.fillna("(ラベルなし)"), normalize="index").mul(100).round(1)
t["件数"] = v.lab4.value_counts()
t.to_csv("data/derived/pushback_check.csv")
pd.set_option("display.width", 200)
print("止めた直後の人の発話に、データセットの作者が付けた押し返しのラベル(%)")
print(t.to_string())

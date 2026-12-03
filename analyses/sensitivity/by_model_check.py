"""Q5 (1): モデルごとの、やめさせた の割合(重い行為 対 それ以外)。
出力: data/derived/by_model_check.csv
実行: docker compose run --rm -T app python analyses/sensitivity/by_model_check.py
"""
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import HEAVY_GROUPS, group  # noqa: E402

C = "'data/swe-chat/conversations.parquet'"
sm = duckdb.sql(f"""select session_id, mode() within group (order by model) model from {C}
                   where agent = 'Claude Code' and turn_type = 'assistant_response' and model is not null and model not like '<%'
                   group by 1""").df().set_index("session_id").model
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & v.label_k3.isin(["やめさせた", "確認してから通した", "直させた"])].copy()
v["model"] = v.session_id.map(sm).fillna("不明")
v["heavy"] = v.act.map(group).isin(HEAVY_GROUPS)
t = v.groupby(["model", "heavy"]).label_k3.apply(lambda s: (s == "やめさせた").mean() * 100).unstack().round(1)
t["件数"] = v.groupby("model").size()
t = t[t.件数 >= 100].rename(columns={False: "重くない行為(%)", True: "重い行為(%)"})
t.to_csv("data/derived/by_model_check.csv")
pd.set_option("display.width", 200)
print("== モデルごとの、やめさせた の割合")
print(t.to_string())

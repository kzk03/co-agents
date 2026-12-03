"""Q4・Q2: モデルごとの、聞く割合・止められる率(重い行為)と、サブエージェントの種類ごとの止められる率。
モデルは会話の行(エージェントの返事)の model 列の、セッションで最も多いもの。
出力: data/derived/by_model.csv、subagent_types.csv
実行: docker compose run --rm -T app python analyses/trends/by_model.py
"""
import duckdb
import pandas as pd

C = "'data/swe-chat/conversations.parquet'"
con = duckdb.connect()
sm = con.sql(f"""select session_id, mode() within group (order by model) model from {C}
                 where agent = 'Claude Code' and turn_type = 'assistant_response' and model is not null and model not like '<%'
                 group by 1""").df().set_index("session_id").model
u = pd.read_parquet("data/derived/ask_units.parquet")
u = u[u.strict.astype(bool) & (u.cell != "除外")].copy()
u["model"] = u.session_id.map(sm).fillna("不明")
u["auto"] = u.mode_group.str.startswith("確認なし")
top = u.model.value_counts()
keep = top[top >= 1500].index
r = u[u.model.isin(keep)].groupby("model").agg(場面=("asked", "size"), 人=("user_id", "nunique"), 聞いた割合=("asked", "mean"),
                                             止められた=("cell", lambda s: (s == "聞かずに止められた").mean()),
                                             auto系の割合=("auto", "mean"))
r["聞いた割合"] *= 100
r["止められた"] *= 1000
r["auto系の割合"] *= 100
r = r.rename(columns={"聞いた割合": "聞いた割合(%)", "止められた": "聞かずに止められた(‰)", "auto系の割合": "auto系の割合(%)"}).round(2)
r.to_csv("data/derived/by_model.csv")
pd.set_option("display.width", 220)
print("== Q4 モデルごと(重い行為の場面、1,500 場面以上のモデル)")
print(r.sort_values("場面", ascending=False).to_string())
# 同じモデルの中で、モードごと
x = u[u.model.isin(keep) & u.mode_group.isin(["確認あり(default)", "確認なし(auto/bypass/acceptEdits)"])]
print("\n同じモデルの中で、モードごとの聞いた割合(%):")
print((x.groupby(["model", "mode_group"]).asked.mean().unstack() * 100).round(1).to_string())

# Q2 サブエージェントの種類
sa = con.sql(f"""select t.outcome, coalesce(json_extract_string(c.tool_input_json, '$.subagent_type'), '(指定なし)') typ
                 from 'data/derived/tool_calls_cond.parquet' t
                 join (select tool_call_id, any_value(tool_input_json) tool_input_json from {C}
                       where agent = 'Claude Code' and turn_type = 'tool_use' and tool_name in ('Task', 'Agent') group by 1) c using (tool_call_id)
                 where not t.is_entireio and t.action = 'subagent'""").df()
sa["veto"] = sa.outcome.isin(["rejected", "interrupted"])
s = sa.groupby("typ").agg(呼び出し=("veto", "size"), 止められた=("veto", "sum"))
s["止める率(‰)"] = (1000 * s.止められた / s.呼び出し).round(1)
s = s[s.呼び出し >= 300].sort_values("呼び出し", ascending=False)
s.to_csv("data/derived/subagent_types.csv")
print("\n== Q2 サブエージェントの種類ごと(300 回以上)")
print(s.to_string())

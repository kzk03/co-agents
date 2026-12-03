"""U1: エージェントが聞いてから、人が答えるまでの時間(聞きすぎの手間)。
聞いた場面(厳しい版)の問いの時刻から、次の人の発話(選択肢で聞いた場合はその結果の行)の時刻までの分。
「はい」だけ / 人が決めた で比べる。
出力: data/derived/ask_cost.csv
実行: docker compose run --rm -T app python analyses/cost/ask_cost.py
"""
import duckdb
import pandas as pd

C = "'data/swe-chat/conversations.parquet'"
u = pd.read_parquet("data/derived/ask_units.parquet")
u = u[u.asked.astype(bool) & u.strict.astype(bool) & (u.cell != "除外") & u.ts.notna()].copy()
con = duckdb.connect()
con.register("us", u[["session_id"]].drop_duplicates())
up = con.sql(f"""select session_id, turn_number t, timestamp ts_ans from {C} join us using (session_id)
                 where agent = 'Claude Code' and turn_type in ('user_prompt', 'tool_result')
                   and content not like '<%'""").df().sort_values("t")
u = u.sort_values("t_unit")
m = pd.merge_asof(u, up.rename(columns={"t": "t_a"}), left_on="t_unit", right_on="t_a", by="session_id",
                  direction="forward", allow_exact_matches=False)
m["min"] = (pd.to_datetime(m.ts_ans, utc=True) - pd.to_datetime(m.ts, utc=True)).dt.total_seconds() / 60
m = m[(m["min"] >= 0) & (m["min"] < 24 * 60)]
r = m.groupby("cell")["min"].describe(percentiles=[.25, .5, .75])[["count", "25%", "50%", "75%"]].round(2)
r.to_csv("data/derived/ask_cost.csv")
pd.set_option("display.width", 200)
print("聞いてから人が答えるまでの分(1 日を超えるものは除く)")
print(r.to_string())
print("合計(全体の中央値 × 件数の目安): 「はい」だけ", round(m[m.cell == "聞いたが「はい」だけ"]["min"].sum() / 60, 1), "時間 /",
      (m.cell == "聞いたが「はい」だけ").sum(), "件")

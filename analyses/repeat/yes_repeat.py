"""P1: 聞きすぎの繰り返し。前のセッションで、ある行為について聞かれて「はい」だけで答えた人に、
エージェントは後のセッションでも同じ行為についてまた聞くか。聞かれたら、また「はい」だけになるか。
比べる相手: 前のセッションで同じ行為について聞かれ、「はい」だけでない答え(人が決めた)を返した人。
出力: data/derived/yes_repeat.csv
実行: docker compose run --rm -T app python analyses/repeat/yes_repeat.py
"""
import duckdb
import pandas as pd

u = pd.read_parquet("data/derived/ask_units.parquet")
u = u[u.strict.astype(bool) & (u.cell != "除外")].copy()
st = duckdb.sql("select session_id, min(timestamp) st from 'data/derived/tool_calls_cond.parquet' group by 1").df().set_index("session_id").st
u["st"] = u.session_id.map(st)
u = u.dropna(subset=["st"]).sort_values(["st", "session_id", "t_unit"], kind="stable")  # 2026-12-03: 同じ時刻の並びを固定(前は実行ごとに「最初の答え」が変わった)
asked = u[u.asked.astype(bool)]
# (人, 行為) ごとに、最初に聞かれたセッションの答え
first = asked.groupby(["user_id", "act"]).first()[["session_id", "st", "cell"]].rename(
    columns={"session_id": "s0", "st": "st0", "cell": "first"})
later = u.merge(first.reset_index(), on=["user_id", "act"])
later = later[later.st > later.st0]
later["前の答え"] = later["first"].map({"聞いたが「はい」だけ": "前は「はい」だけ", "聞いて人が決めた": "前は人が決めた"})
res = later.groupby("前の答え").agg(後の場面=("asked", "size"), 人=("user_id", "nunique"), また聞いた割合=("asked", "mean"))
res["また聞いた割合"] *= 100
yes = later[later.asked.astype(bool)].groupby("前の答え").cell.apply(lambda s: (s == "聞いたが「はい」だけ").mean() * 100)
res["聞かれたらまた「はい」だけ(%)"] = yes
res.round(1).to_csv("data/derived/yes_repeat.csv")
pd.set_option("display.width", 200)
print(res.round(1).to_string())

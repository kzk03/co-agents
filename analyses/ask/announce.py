"""HH1: エージェントが実行の前に、その行為をすると言ってから(伝えてから)実行した場合、止められる率は違うか。
自分からは聞かずに実行した重い行為の場面(ask_units の 聞かずに止められた / 聞かずに通った)について、
直前のエージェントの返事(同じセッションで、その呼び出しより前の最後の返事)に、その行為の語があるか(伝えた)で分ける。
出力: data/derived/announce.csv
実行: docker compose run --rm -T app python analyses/ask/announce.py
"""
import re

import duckdb
import pandas as pd

C = "'data/swe-chat/conversations.parquet'"
W = {"git_commit": r"commit|コミット", "git_push": r"push|プッシュ", "gh_pr_create": r"\bPR\b|pull request|プルリク",
     "gh_pr_merge": r"merge|マージ", "git_merge": r"merge|マージ", "deploy": r"deploy|デプロイ", "publish": r"publish|release|リリース",
     "delete": r"delet|remov|削除", "pkg_install": r"install|インストール"}
u = pd.read_parquet("data/derived/ask_units.parquet")
u = u[~u.asked.astype(bool) & u.cell.isin(["聞かずに止められた", "聞かずに通った"])].copy()
con = duckdb.connect()
con.register("us", u[["session_id"]].drop_duplicates())
ar = con.sql(f"""select session_id, turn_number t_r, right(content, 600) txt from {C} join us using (session_id)
                 where agent = 'Claude Code' and turn_type = 'assistant_response'""").df().sort_values("t_r")
u = pd.merge_asof(u.sort_values("t_unit"), ar, left_on="t_unit", right_on="t_r", by="session_id", direction="backward")
u["announced"] = [bool(re.search(W[a], str(t or ""), re.I)) for a, t in zip(u.act, u.txt)]
u["stop"] = u.cell == "聞かずに止められた"
r = u.groupby("announced").agg(場面=("stop", "size"), 止められた=("stop", "sum"), 止める率=("stop", "mean"))
r["止める率"] = (r.止める率 * 1000).round(2)
r.index = r.index.map({True: "直前の返事でその行為を伝えた", False: "伝えていない"})
r.to_csv("data/derived/announce.csv")
pd.set_option("display.width", 200)
print("自分からは聞かずに実行した重い行為の、止める率(‰)")
print(r.to_string())
print("\n行為ごと(‰):")
print((u.groupby(["act", "announced"]).stop.mean().unstack() * 1000).round(1).rename(columns={True: "伝えた", False: "伝えていない"}).to_string())

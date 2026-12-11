"""G3: エージェントが聞く行為と、人が止める行為の重なり。

1. 重い行為ごとに、自分から聞いた割合(%)と、聞かずに実行して止められた率(‰)を並べる
2. 同じ人について、前のセッションでその行為を止めたことがあると、後のセッションでエージェントが
   その行為の前に聞く割合は上がるか(止めたことが次に持ち越されているか)。
   比べる相手: 前のセッションで別の行為だけ止めたことがある人の、同じ行為
出力: data/derived/ask_after_stop.csv
実行: docker compose run --rm -T app python analyses/repeat/ask_after_stop.py
"""
import duckdb
import numpy as np
import pandas as pd

NAME = {"git_commit": "commit", "git_push": "push", "gh_pr_create": "PR の作成", "gh_pr_merge": "PR のマージ",
        "git_merge": "git merge", "deploy": "deploy", "publish": "publish", "delete": "削除", "pkg_install": "依存の追加"}
u = pd.read_parquet("data/derived/ask_units.parquet")
u = u[u.strict.astype(bool) & (u.cell != "除外") & u.ts.notna()].copy()
u = u.sort_values(["session_id", "t_unit", "act"], kind="stable").reset_index(drop=True)  # 2026-12-03: 入力の並びを固定(DuckDB の結果の順は実行ごとに変わり、乱数の当たり方が変わっていた)
u["ts"] = pd.to_datetime(u.ts, utc=True)
u["name"] = u.act.map(NAME)
t = u.groupby("name").agg(場面=("asked", "size"), 聞いた割合=("asked", "mean"),
                          聞かずに止められた=("cell", lambda s: (s == "聞かずに止められた").mean()))
t["聞いた割合"] *= 100
t["聞かずに止められた"] *= 1000
t = t.rename(columns={"聞いた割合": "聞いた割合(%)", "聞かずに止められた": "聞かずに止められた(‰)"}).round(2)
pd.set_option("display.width", 220)
print("== 1. 行為ごとの、聞く割合と止められる率")
print(t.sort_values("聞かずに止められた(‰)", ascending=False).to_string())
print("相関(行為 9 つ、順位):", round(t["聞いた割合(%)"].rank().corr(t["聞かずに止められた(‰)"].rank()), 2))

# 2. 前のセッションで止めたことがあると、エージェントは聞くようになるか
v = pd.read_parquet("data/derived/veto_labels.parquet", columns=["user_id", "session_id", "act", "ts", "label_k3", "is_entireio"])
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外") & v.act.isin(NAME)]
start = duckdb.sql("""select session_id, min(timestamp) st from 'data/derived/tool_calls_cond.parquet' group by 1""").df()
start = start.set_index("session_id").st
u["st"] = u.session_id.map(start)
v["st"] = v.session_id.map(start)
first_stop = v.groupby(["user_id", "act"]).st.min()          # その人がその行為を初めて止めたセッションの開始
first_any = v.groupby("user_id").st.min()                     # その人が何かを初めて止めたセッションの開始


def state(r):
    fs = first_stop.get((r.user_id, r.act))
    if fs is not None and r.st > fs:
        return "前に同じ行為を止めた"
    fa = first_any.get(r.user_id)
    if fa is not None and r.st > fa:
        return "前に別の行為だけ止めた"
    return "前に止めたことがない"


u["state"] = [state(r) for r in u.itertuples()]
res = u.groupby("state").agg(場面=("asked", "size"), 人=("user_id", "nunique"), 聞いた割合=("asked", "mean"),
                             聞かずに止められた=("cell", lambda s: (s == "聞かずに止められた").mean()))
res["聞いた割合"] *= 100
res["聞かずに止められた"] *= 1000
res = res.rename(columns={"聞いた割合": "聞いた割合(%)", "聞かずに止められた": "聞かずに止められた(‰)"}).round(2)
res.to_csv("data/derived/ask_after_stop.csv")
print("\n== 2. 前のセッションでその行為を止めたことがあると、後のセッションでエージェントは聞くか(重い行為の場面)")
print(res.to_string())
rng = np.random.default_rng(3)
users = np.sort(u.user_id.unique())
idx = {x: g for x, g in u.groupby("user_id")}
diffs = []
for _ in range(500):
    b = pd.concat([idx[x] for x in rng.choice(users, len(users))])
    m = b.groupby("state").asked.mean()
    if {"前に同じ行為を止めた", "前に別の行為だけ止めた"} <= set(m.index):
        diffs.append(100 * (m["前に同じ行為を止めた"] - m["前に別の行為だけ止めた"]))
print(f"聞いた割合の差(同じ − 別): {res.loc['前に同じ行為を止めた', '聞いた割合(%)'] - res.loc['前に別の行為だけ止めた', '聞いた割合(%)']:.2f} ポイント"
      f"  95% 区間 [{np.percentile(diffs, 2.5):.2f}, {np.percentile(diffs, 97.5):.2f}]")

"""XX2: 同じ人の何回目のセッションかで、止める率が変わるか(使い慣れの別の見方)。
全体の率と、同じ人の中での比較(1 回目のセッションの率を基準にした差の平均。1 回目と後のセッションの両方がある人)。
出力: data/derived/session_index.csv
実行: docker compose run --rm -T app python analyses/trends/session_index.py
"""
import duckdb
import numpy as np
import pandas as pd

c = duckdb.sql("""select user_id, session_id, timestamp ts, outcome from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and action not in ('plan_approval','question') and timestamp is not null""").df()
c["veto"] = c.outcome.isin(["rejected", "interrupted"])
s = c.groupby(["user_id", "session_id"]).agg(ts=("ts", "min"), n=("veto", "size"), v=("veto", "sum")).reset_index()
s["k"] = s.sort_values("ts").groupby("user_id").cumcount() + 1
s["段"] = pd.cut(s.k, [0, 1, 5, 20, 10**6], labels=["1 回目", "2〜5 回目", "6〜20 回目", "21 回目以降"])
t = s.groupby("段", observed=True).agg(人=("user_id", "nunique"), 呼び出し=("n", "sum"), 止めた=("v", "sum"))
t["止める率(‰)"] = (1000 * t.止めた / t.呼び出し).round(2)
pu = s.groupby(["user_id", "段"], observed=True).apply(lambda g: g.v.sum() / g.n.sum()).unstack()
rows = []
for col in ["2〜5 回目", "6〜20 回目", "21 回目以降"]:
    d = (pu[col] - pu["1 回目"]).dropna() * 1000
    rng = np.random.default_rng(20)
    bs = [d.sample(len(d), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)]
    rows.append(dict(段=col, 同じ人の差_1回目比=round(d.mean(), 2), 下限=round(np.percentile(bs, 2.5), 2), 上限=round(np.percentile(bs, 97.5), 2), 人=len(d)))
pd.set_option("display.width", 200)
print(t.to_string())
print("\n同じ人の中での差(‰、その段の率 − 1 回目の率):")
print(pd.DataFrame(rows).to_string(index=False))
t.to_csv("data/derived/session_index.csv")

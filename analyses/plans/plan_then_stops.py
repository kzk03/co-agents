"""AAA1: 計画の段階で人が拒否して方針を直した場合、その後の作業で行為を止める回数は減るか。
同じセッションの中で、計画の承認(ExitPlanMode)が通った後の呼び出しの止める率を比べる:
  出し直した計画が通った(前に 1 回以上拒否されてから通った)/ 一度で通った
同じ人の中でも比べる(両方の種類のセッションがある人)。
出力: data/derived/plan_then_stops.csv
実行: docker compose run --rm -T app python analyses/plans/plan_then_stops.py
"""
import duckdb
import numpy as np
import pandas as pd

c = duckdb.sql("""select session_id, user_id, turn_number t, action, outcome from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio""").df().sort_values(["session_id", "t"])
p = c[c.action == "plan_approval"]
rows = []
for s, g in p.groupby("session_id"):
    okp = g[g.outcome == "ok"]
    if okp.empty:
        continue
    t_ok = okp.t.iloc[0]
    rej_before = (g[(g.t < t_ok)].outcome.isin(["rejected", "interrupted"])).any()
    after = c[(c.session_id == s) & (c.t > t_ok) & ~c.action.isin(["plan_approval", "question"])]
    if len(after) < 5:
        continue
    rows.append(dict(session_id=s, user_id=g.user_id.iloc[0], kind="出し直した計画が通った" if rej_before else "一度で通った",
                     n=len(after), v=int(after.outcome.isin(["rejected", "interrupted"]).sum())))
d = pd.DataFrame(rows)
t = d.groupby("kind").agg(セッション=("n", "size"), 呼び出し=("n", "sum"), 止めた=("v", "sum"))
t["止める率(‰)"] = (1000 * t.止めた / t.呼び出し).round(2)
print("計画が通った後の作業での止める率")
print(t.to_string())
pu = d.groupby(["user_id", "kind"]).apply(lambda g: g.v.sum() / g.n.sum()).unstack().dropna()
diff = (pu["出し直した計画が通った"] - pu["一度で通った"]) * 1000
rng = np.random.default_rng(23)
bs = [diff.sample(len(diff), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)]
print(f"\n同じ人の中(両方ある {len(pu)} 人): 差(出し直し − 一度で)の平均 {diff.mean():+.2f}‰ [{np.percentile(bs, 2.5):+.2f}, {np.percentile(bs, 97.5):+.2f}]")
t.to_csv("data/derived/plan_then_stops.csv")

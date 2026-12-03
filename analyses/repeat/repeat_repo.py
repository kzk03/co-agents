"""BB1: 繰り返しは、同じリポジトリの中だけか、別のリポジトリでも起きるか。
repeat_veto.py と同じ考え方で、後のセッションの (行為) ごとに状態を
  前に同じリポジトリで同じ行為を止めた / 前に別のリポジトリでだけ同じ行為を止めた / 前に別の行為だけ止めた
に分け、止める率(‰)を比べる。
出力: data/derived/repeat_repo.csv
実行: docker compose run --rm -T app python analyses/repeat/repeat_repo.py
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import group  # noqa: E402

c = duckdb.sql("""select user_id, repo_id, session_id, timestamp ts, action, outcome from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and action not in ('plan_approval','question') and timestamp is not null""").df()
c["grp"] = c.action.map(group)
c["veto"] = c.outcome.isin(["rejected", "interrupted"]).astype(int)
sg = c.groupby(["user_id", "repo_id", "session_id", "grp"]).agg(n=("veto", "size"), v=("veto", "sum")).reset_index()
sg["start"] = sg.session_id.map(c.groupby("session_id").ts.min())
rows = []
multi = sg.groupby("user_id").repo_id.nunique()
for u, g in sg[sg.user_id.map(multi) >= 2].groupby("user_id"):
    seen = {}            # grp -> 止めたリポジトリの集合
    anyb = False
    for s, cur in g.sort_values("start").groupby("session_id", sort=False):
        repo = cur.repo_id.iloc[0]
        for r in cur.itertuples():
            rs = seen.get(r.grp, set())
            state = ("同じリポジトリで同じ行為を止めた" if repo in rs else "別のリポジトリでだけ同じ行為を止めた" if rs else
                     "別の行為だけ止めた" if anyb else "前に止めたことがない")
            rows.append((u, r.grp, state, r.n, r.v))
        for gg in cur[cur.v > 0].grp:
            seen.setdefault(gg, set()).add(repo)
        anyb = anyb or bool((cur.v > 0).any())
d = pd.DataFrame(rows, columns=["user_id", "grp", "state", "n", "v"])
t = d.groupby("state").agg(人=("user_id", "nunique"), 呼び出し=("n", "sum"), 止めた=("v", "sum"))
t["止める率(‰)"] = (1000 * t.止めた / t.呼び出し).round(2)
t.to_csv("data/derived/repeat_repo.csv")
pd.set_option("display.width", 200)
print(f"2 つ以上のリポジトリで使っている人 {int((multi >= 2).sum())} 人")
print(t.to_string())
h = d[d.grp.isin(["commit", "push", "テスト・ビルド", "ファイル編集"])]
th = h.groupby("state").agg(呼び出し=("n", "sum"), 止めた=("v", "sum"))
th["止める率(‰)"] = (1000 * th.止めた / th.呼び出し).round(2)
print("\ncommit・push・テスト・ビルド・ファイル編集だけ:")
print(th.to_string())

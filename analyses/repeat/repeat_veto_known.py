"""N3: repeat_veto.py と同じ。ただし user_id が記録にある人だけ(リポジトリから補った人を除く)。
G2: 同じ人が同じ行為を、後の別のセッションでもまた止めるか。

ユーザーごとにセッションを時刻順に並べ、各セッションの各行為の大分類 a について:
  前に a を止めたことがある(それより前のセッションで a を止めた)
  前に別の行為だけ止めたことがある(a は止めていないが、ほかの行為は止めたことがある)= 止めやすさをそろえた比べる相手
の 2 つで、そのセッションでの a の止められる率(1000 回あたり)を比べる。
前に一度も止めたことのない人のセッションは、参考として別に出す。
出力: data/derived/repeat_veto_known_users.csv
実行: docker compose run --rm -T app python analyses/repeat/repeat_veto.py
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import group  # noqa: E402

c = duckdb.sql("""select user_id, session_id, timestamp ts, action, outcome from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and not user_inferred and action not in ('plan_approval','question') and timestamp is not null""").df()
c["grp"] = c.action.map(group)
c["veto"] = c.outcome.isin(["rejected", "interrupted"]).astype(int)
sg = c.groupby(["user_id", "session_id", "grp"]).agg(n=("veto", "size"), v=("veto", "sum"), ts=("ts", "min")).reset_index()
start = c.groupby("session_id").ts.min()
sg["start"] = sg.session_id.map(start)
sg = sg.sort_values(["user_id", "start"])

rows = []
for u, g in sg.groupby("user_id"):
    sessions = g.drop_duplicates("session_id")[["session_id", "start"]].sort_values("start")
    vetoed_before = set()   # それより前のセッションで止めた行為
    any_before = False
    for s in sessions.session_id:
        cur = g[g.session_id == s]
        for r in cur.itertuples():
            state = ("前に同じ行為を止めた" if r.grp in vetoed_before else
                     "前に別の行為だけ止めた" if any_before else "前に止めたことがない")
            rows.append((u, r.grp, state, r.n, r.v))
        vg = set(cur[cur.v > 0].grp)
        vetoed_before |= vg
        any_before = any_before or bool(vg)
d = pd.DataFrame(rows, columns=["user_id", "grp", "state", "n", "v"])
pd.set_option("display.width", 220)
tot = d.groupby("state").agg(人=("user_id", "nunique"), 呼び出し=("n", "sum"), 止めた=("v", "sum"))
tot["止める率(‰)"] = (1000 * tot.止めた / tot.呼び出し).round(2)
print("== 後のセッションでの止める率(全行為)")
print(tot.to_string())

keep = ["サブエージェントの起動", "commit", "push", "実行", "ファイル編集", "読み取り", "テスト・ビルド", "ネットワーク・Web"]
by = d[d.grp.isin(keep)].groupby(["grp", "state"]).agg(呼び出し=("n", "sum"), 止めた=("v", "sum"), 人=("user_id", "nunique"))
by["止める率(‰)"] = (1000 * by.止めた / by.呼び出し).round(2)
w = by["止める率(‰)"].unstack()[["前に同じ行為を止めた", "前に別の行為だけ止めた", "前に止めたことがない"]]
w["倍率(同じ ÷ 別)"] = (w["前に同じ行為を止めた"] / w["前に別の行為だけ止めた"]).round(2)
w["前に同じ行為を止めた人"] = by["人"].unstack()["前に同じ行為を止めた"]
w.to_csv("data/derived/repeat_veto_known_users.csv")
print("\n== 行為ごと(‰)")
print(w.round(2).to_string())

# 人単位のブートストラップで、全体の倍率の区間
rng = np.random.default_rng(2)
users = d.user_id.unique()
idx = {x: g for x, g in d.groupby("user_id")}
ratios = []
for _ in range(500):
    b = pd.concat([idx[x] for x in rng.choice(users, len(users))])
    t = b.groupby("state").agg(n=("n", "sum"), v=("v", "sum"))
    r1 = t.loc["前に同じ行為を止めた"].v / t.loc["前に同じ行為を止めた"].n
    r2 = t.loc["前に別の行為だけ止めた"].v / t.loc["前に別の行為だけ止めた"].n
    ratios.append(r1 / r2)
print(f"\n全体の倍率(同じ ÷ 別): {tot.loc['前に同じ行為を止めた', '止める率(‰)'] / tot.loc['前に別の行為だけ止めた', '止める率(‰)']:.2f}"
      f"  95% 区間 [{np.percentile(ratios, 2.5):.2f}, {np.percentile(ratios, 97.5):.2f}](人単位のブートストラップ)")

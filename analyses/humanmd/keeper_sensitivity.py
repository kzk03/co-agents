"""DDD17: 「commit を自分で持つ人」の判定の区切り(割合 80%・セッション 5)を動かしても、人数とエージェントの commit を止める率の差が保たれるか。
出力: data/derived/keeper_sensitivity.csv
実行: docker compose run --rm -T app python analyses/humanmd/keeper_sensitivity.py
"""
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from self_commit import sessions  # noqa: E402

s = sessions(duckdb.connect())
rows = []
for nmin in [3, 5, 8]:
    u = s.groupby("user_id").agg(セッション=("self", "size"), 自分で=("self", "mean"), 呼んだ=("n", "sum"), 止めた=("v", "sum"))
    u = u[u.セッション >= nmin]
    for th in [0.7, 0.8, 0.9]:
        k, d = u[u.自分で >= th], u[u.自分で <= 0.2]
        rows.append(dict(最小セッション=nmin, 区切り=th, 人数=len(u), 自分で持つ人=len(k),
                         持つ人の止める率=round(1000 * k.止めた.sum() / max(k.呼んだ.sum(), 1), 1), 持つ人のエージェントcommit=int(k.呼んだ.sum()),
                         任せる人の止める率=round(1000 * d.止めた.sum() / d.呼んだ.sum(), 1)))
r = pd.DataFrame(rows)
r["倍"] = (r.持つ人の止める率 / r.任せる人の止める率).round(1)
r.to_csv("data/derived/keeper_sensitivity.csv", index=False)
print(r.to_string(index=False))
# 確かめ: モードをそろえる。エージェントの commit の呼び出しを権限モードで分け、持つ人(80%・5 セッション)と任せる人の止める率を比べる
c = duckdb.sql("""select user_id, perm_mode, outcome in ('rejected','interrupted') v from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and action = 'git_commit'""").df()
u = s.groupby("user_id").agg(セッション=("self", "size"), 自分で=("self", "mean"))
u = u[u.セッション >= 5]
c["型"] = c.user_id.map(lambda x: "持つ" if x in u.index and u.自分で[x] >= 0.8 else ("任せる" if x in u.index and u.自分で[x] <= 0.2 else None))
c["モード"] = c.perm_mode.map(lambda m: "auto 系" if m in ("auto", "bypassPermissions", "dontAsk") else ("確認が出うる" if m in ("default", "acceptEdits") else "不明"))
t = c[c.型.notna()].groupby(["モード", "型"]).agg(commit=("v", "size"), 止めた=("v", "sum"), 人数=("user_id", "nunique"))
t["止める率(‰)"] = (1000 * t.止めた / t.commit).round(1)
print("\nモードをそろえた、エージェントの commit を止める率")
print(t.to_string())

"""MM4: 人ごとの「どの行為をよく止めるか」(行為の大分類ごとの止める率の並び)は、自分の前半と後半で似ているか。
各人の止めた場面を時刻で前半・後半に分け(両方に 3 件以上ある人)、行為の大分類ごとの止める率(その人の呼び出しに対する率)を
ベクトルにし、同じ人の前半と後半の順位相関 と、別の人の後半との順位相関 を比べる。
出力: data/derived/signature.csv
実行: docker compose run --rm -T app python analyses/repeat/signature.py
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import group  # noqa: E402

c = duckdb.sql("""select user_id, timestamp ts, action, outcome from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and action not in ('plan_approval','question') and timestamp is not null""").df()
c["grp"] = c.action.map(group)
c["veto"] = c.outcome.isin(["rejected", "interrupted"]).astype(int)
keep = ["実行", "ファイル編集", "読み取り", "サブエージェントの起動", "commit", "push", "テスト・ビルド", "ネットワーク・Web"]
c = c[c.grp.isin(keep)]
c = c.sort_values("ts")
mid = c[c.veto == 1].groupby("user_id").ts.median()
c["half"] = np.where(c.ts <= c.user_id.map(mid), "前半", "後半")
vc = c[c.veto == 1].groupby(["user_id", "half"]).size().unstack().fillna(0)
users = vc[(vc["前半"] >= 3) & (vc["後半"] >= 3)].index
x = c[c.user_id.isin(users)]
rate = x.groupby(["user_id", "half", "grp"]).veto.mean().unstack().reindex(columns=keep)
a = rate.xs("前半", level="half")
b = rate.xs("後半", level="half")


def rho(p, q):
    m = p.notna() & q.notna()
    return p[m].rank().corr(q[m].rank()) if m.sum() >= 4 else np.nan


same = [rho(a.loc[u], b.loc[u]) for u in users]
rng = np.random.default_rng(16)
other = [rho(a.loc[u], b.loc[rng.choice([w for w in users if w != u])]) for u in users for _ in range(5)]
res = pd.DataFrame({"比べ方": ["同じ人の前半と後半", "別の人の後半"], "順位相関の平均": [np.nanmean(same), np.nanmean(other)],
                    "人": [int(np.isfinite(same).sum()), len(users)]}).round(3)
res.to_csv("data/derived/signature.csv", index=False)
print(f"前半・後半の両方で 3 件以上止めた人 {len(users)} 人")
print(res.to_string(index=False))

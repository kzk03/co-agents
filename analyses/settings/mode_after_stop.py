"""EEE1: 止めた経験は設定(権限モード)に持ち越されるか。
人ごとにセッションを時刻順に並べ、セッションの主なモード(モードが分かる呼び出しで最も多いもの)を
  確認が出うる(default・acceptEdits・plan)/ 確認が出ない(auto・bypassPermissions・dontAsk)に分ける。
前のセッションのモードが同じ組の中で、前のセッションで拒否・中断があったか無かったかで、次のセッションが「確認が出うる」になる割合を比べる。
同じ人の中の差(両方の場合がある人)も出す。
出力: data/derived/mode_after_stop.csv
実行: docker compose run --rm -T app python analyses/settings/mode_after_stop.py
"""
import duckdb
import numpy as np
import pandas as pd

# 2026-12-03: mode() は同数のとき実行ごとに違う値を返していた。数の多い順・同数ならモード名の順で 1 つに決める
c = duckdb.sql("""with t as (select * from 'data/derived/tool_calls_cond.parquet' where not is_entireio),
                  mm as (select session_id, perm_mode m, row_number() over (partition by session_id order by count(*) desc, perm_mode) r
                         from t where perm_mode is not null group by 1, 2)
                  select t.user_id, t.session_id, min(t.timestamp) st, any_value(mm.m) m,
                         sum((t.outcome in ('rejected','interrupted') and t.action not in ('plan_approval','question'))::int) v
                  from t left join mm on mm.session_id = t.session_id and mm.r = 1 group by 1, 2""").df()
c = c[c.m.notna()].sort_values(["user_id", "st", "session_id"], kind="stable")
c["確認"] = c.m.isin(["default", "acceptEdits", "plan"])
c["次の確認"] = c.groupby("user_id").確認.shift(-1)
c = c[c.次の確認.notna()].copy()
c["次の確認"] = c.次の確認.astype(bool)
c["止めた"] = c.v > 0
t = c.groupby(["確認", "止めた"]).agg(セッション=("次の確認", "size"), 人数=("user_id", "nunique"), 次も確認=("次の確認", "mean"))
t["次も確認"] = (t.次も確認 * 100).round(1)
t.index = t.index.set_levels([["前: 確認が出ない", "前: 確認が出うる"], ["止めなかった", "止めた"]])
rows = []
rng = np.random.default_rng(61)
for k, g in c.groupby("確認"):
    pu = g.groupby(["user_id", "止めた"]).次の確認.mean().unstack().dropna()
    d = (pu[True] - pu[False]) * 100
    bs = [d.sample(len(d), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)]
    rows.append(dict(前のモード="確認が出うる" if k else "確認が出ない", 両方ある人=len(d), 差=round(d.mean(), 1),
                     下限=round(np.percentile(bs, 2.5), 1), 上限=round(np.percentile(bs, 97.5), 1)))
r = pd.DataFrame(rows)
t.to_csv("data/derived/mode_after_stop.csv")
print("次のセッションが「確認が出うる」モードになる割合(%)")
print(t.to_string())
print("\n同じ人の中の差(止めた後 − 止めなかった後、ポイント)")
print(r.to_string(index=False))

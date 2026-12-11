"""2026-12-11: 序盤に足した行は長持ちするか(主張 143 の次)。

なぜ
  主張 143 で「止めの 21.4% は 1-10 本目にあるのに、手戻りの 3.8% しかそこに無い」と分かった。
  だがこれは**割合の比べ**で、序盤に足される行がそもそも少ないこと(呼び出しの 3.0%)に引きずられる。
  知りたいのは率 —— **序盤に足した行は、後で消されにくいのか**。
    - 序盤の手戻り率が低ければ、「人が序盤を見ているから序盤の編集が長持ちする」(抑止)の読みが立つ。
    - 変わらなければ、序盤に見張りを寄せても**行の寿命は変わっていない**。
  主張 143 の限界に書いた「抑止の可能性」に直に当たる。

やったこと
  `file_edit` の呼び出しを、足した位置(セッション内)で 5 段に分け、段ごとに
    手戻り率 = `手戻り` と判定された行 / その段で足した行
  を出す。負の対照として `移動`(行の引っ越し)の率も同じ段で見る
  (人の見張りと関係が無いはずなので、同じ形で動いたら「段ごとの書き直しやすさ」を拾っているだけ)。
  あわせて、**消されるまでの距離**(消した呼び出しの位置 − 足した呼び出しの位置)の分布も出す。
  人を単位の bootstrap 2,000 回・seed 0、MDE も出す。

出力
  data/derived/rework_by_position.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/rework_by_position.py(約 4 分)
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
CATS = ["1-10", "11-32", "33-100", "101-316", "317+"]

calls = con.sql("""select session_id, user_id, tool_call_id, action, timestamp as ts
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and timestamp is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
calls = calls.sort_values(["session_id", "ts"]).reset_index(drop=True)
calls["位置"] = calls.groupby("session_id").cumcount() + 1
calls["位置段"] = pd.cut(calls.位置, [0, 10, 32, 100, 316, 10**9], labels=CATS)
rw = con.sql("""select session_id, add_call as tool_call_id, count(*) as 足した行,
                       sum(case when kind = '手戻り' then 1 else 0 end) as 手戻り行,
                       sum(case when kind = '移動' then 1 else 0 end) as 移動行,
                       sum(case when kind = 'その場の書き直し' then 1 else 0 end) as 書き直し行
                from 'data/derived/file_rework_items.parquet'
                where add_call is not null group by 1,2""").df()
n0 = len(calls)
calls = calls.merge(rw.drop_duplicates(["session_id", "tool_call_id"]),
                    on=["session_id", "tool_call_id"], how="left")
assert len(calls) == n0
d = calls[(calls.action == "file_edit") & calls.足した行.notna()].copy().reset_index(drop=True)
print(f"== 行を足した file_edit {len(d):,}・足した行 {int(d.足した行.sum()):,}・"
      f"手戻り行 {int(d.手戻り行.sum()):,} ==")

users = d.user_id.dropna().unique()
idx = {u: g.index.values for u, g in d[d.user_id.notna()].groupby("user_id")}
rng = np.random.default_rng(0)


def rates(x, col):
    g = x.groupby("位置段", observed=False)[[col, "足した行"]].sum().reindex(CATS)
    return (g[col] / g["足した行"] * 100).values


bs = []
for _ in range(2000):
    x = d.loc[np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)])]
    bs.append(np.concatenate([rates(x, "手戻り行"), rates(x, "移動行"), rates(x, "書き直し行")]))
bs = np.array(bs)
A, B, C = rates(d, "手戻り行"), rates(d, "移動行"), rates(d, "書き直し行")
g = d.groupby("位置段", observed=False).足した行.sum().reindex(CATS)
rows = []
for k, c in enumerate(CATS):
    rows.append({"位置": c, "足した行": int(g.iloc[k]),
                 "手戻り率(%)": round(A[k], 2),
                 "95%下": round(np.nanpercentile(bs[:, k], 2.5), 2),
                 "95%上": round(np.nanpercentile(bs[:, k], 97.5), 2),
                 "MDE": round(2.8 * np.nanstd(bs[:, k]), 2),
                 "[負の対照] 移動の率(%)": round(B[k], 2),
                 "その場の書き直しの率(%)": round(C[k], 2)})
t = pd.DataFrame(rows)
print("\n== 足した位置ごとの手戻り率(file_edit)==")
print(t.to_string(index=False))
dd = bs[:, 0] - bs[:, 2]      # 1-10 − 33-100
print(f"\n  1-10 − 33-100 の手戻り率の差 {A[0]-A[2]:+.2f}pt "
      f"[{np.percentile(dd,2.5):.2f}, {np.percentile(dd,97.5):.2f}]・MDE {2.8*np.std(dd):.2f}")
dc = bs[:, 5] - bs[:, 7]
print(f"  [負の対照] 移動の率の同じ差 {B[0]-B[2]:+.2f}pt "
      f"[{np.percentile(dc,2.5):.2f}, {np.percentile(dc,97.5):.2f}]")

print("\n== 消されるまでの距離(消した呼び出しの位置 − 足した呼び出しの位置)==")
# tool_call_id は一意でない(1,148,140 行に重複 37,599 行)。位置は最初の 1 本を使う。
pos = (calls.drop_duplicates(["session_id", "tool_call_id"])
            .set_index(["session_id", "tool_call_id"]).位置)
# 2026-12-11: はじめ消した側も `session_id`(足した側のセッション)で引いたら 27 行しか当たらなかった。
# `手戻り` は**別のセッションで消される**ことが多く、消した側は `rem_session` で引く必要がある。
it = con.sql("""select session_id, rem_session, add_call, rem_call
                from 'data/derived/file_rework_items.parquet'
                where kind = '手戻り' and add_call is not null and rem_call is not null""").df()
it["足"] = pos.reindex(pd.MultiIndex.from_arrays([it.session_id, it.add_call])).values
it["消"] = pos.reindex(pd.MultiIndex.from_arrays([it.rem_session.fillna(it.session_id), it.rem_call])).values
same = it.rem_session.fillna(it.session_id) == it.session_id
print(f"  手戻り行 {len(it):,}・同じセッションで消されたもの {int(same.sum()):,}({same.mean()*100:.1f}%)")
it = it[same & it.足.notna() & it.消.notna()].copy()
it["距離"] = it.消 - it.足
print(f"  位置の分かる(同じセッション内の)手戻り行 {len(it):,}")
if len(it) >= 50:
    print(f"  距離の四分位: {it.距離.quantile([.25,.5,.75]).round(0).tolist()} 本")
    it["足した段"] = pd.cut(it.足, [0, 10, 32, 100, 316, 10**9], labels=CATS)
    q = it.groupby("足した段", observed=False).距離.describe(percentiles=[.5])[["count", "50%"]]
    q.columns = ["手戻り行", "消されるまでの中央値(本)"]
    print(q.to_string())
else:
    print("  件数が足りないので距離は出さない")

t.to_csv(f"{OUT}/rework_by_position.csv", index=False)
print(f"\n{OUT}/rework_by_position.csv を書いた")

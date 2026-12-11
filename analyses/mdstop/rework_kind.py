"""2026-12-11: 序盤の行が消えるのは「足場だから」か「間違いだから」か(主張 144 の次)。

なぜ
  主張 144 で、序盤に足した行ほど後で消されやすい(1-10 本目 4.20% 対 317+ 1.67%)と分かった。
  だが**消される理由**が 2 通りあり、処方がまるで違う:
    (足場) 後で丸ごと作り直す前提の仮組み → 消えるのは自然。見張りの失敗ではない
    (間違い) 狙って直されている → 序盤に見張りを置く意味がある
  **消し方の大きさ**で近づける。丸ごと作り直すなら 1 回の呼び出しが**大きな塊**を消すはず。
  狙った直しなら**小さく**消すはず。

やったこと
  `file_rework_items` の `手戻り` 行(52,268 行・すべて別のセッションで消されたもの)について、
  **消した呼び出し(`rem_call`)が一度に消した手戻り行の数**を塊の大きさとする。
  足した位置(セッション内)の段ごとに、塊の大きさの分布と
    - 大きな塊(20 行以上)で消された割合
    - 小さく(4 行以下)消された割合
  を出す。人を単位の bootstrap 2,000 回・seed 0。
  **負の対照**: `移動`(行の引っ越し)に同じことをする。
  移動は位置と関係が無いはずなので、同じ形の勾配が出たら「段ごとの消し方の癖」を拾っているだけ。

出力
  data/derived/rework_kind.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/rework_kind.py(約 4 分)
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
# tool_call_id は一意でないので最初の 1 本を使う
pos = (calls.drop_duplicates(["session_id", "tool_call_id"])
            .set_index(["session_id", "tool_call_id"]).位置)

it = con.sql("""select session_id, user_id, add_call, rem_call, rem_session, kind
                from 'data/derived/file_rework_items.parquet'
                where kind in ('手戻り', '移動') and add_call is not null and rem_call is not null""").df()
it["足"] = pos.reindex(pd.MultiIndex.from_arrays([it.session_id, it.add_call])).values
it = it[it.足.notna()].copy()
it["足した段"] = pd.cut(it.足, [0, 10, 32, 100, 316, 10**9], labels=CATS)
it["塊"] = it.groupby(["rem_session", "rem_call", "kind"]).add_call.transform("size")
print(f"== 行 {len(it):,}(手戻り {int((it.kind=='手戻り').sum()):,}・"
      f"移動 {int((it.kind=='移動').sum()):,})・人 {it.user_id.nunique():,} ==")
print("  塊の四分位(手戻り):", it[it.kind == "手戻り"].塊.quantile([.25, .5, .75]).round(0).tolist(), "行")

it["大"] = (it.塊 >= 20).astype(float) * 100
it["小"] = (it.塊 <= 4).astype(float) * 100


def boot(d, col):
    users = d.user_id.dropna().unique()
    idx = {u: g.index.values for u, g in d[d.user_id.notna()].groupby("user_id")}
    rng = np.random.default_rng(0)

    def est(x):
        return x.groupby("足した段", observed=False)[col].mean().reindex(CATS).values
    bs = np.array([est(d.loc[np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)])])
                   for _ in range(2000)])
    return est(d), bs


rows = []
for kind in ["手戻り", "移動"]:
    d = it[it.kind == kind].copy()
    for nm, col in [("大きな塊(20 行以上)で消された(%)", "大"), ("小さく(4 行以下)消された(%)", "小")]:
        e, bs = boot(d, col)
        for k, c in enumerate(CATS):
            rows.append({"種類": kind, "指標": nm, "足した段": c,
                         "値(%)": round(e[k], 1),
                         "95%下": round(np.nanpercentile(bs[:, k], 2.5), 1),
                         "95%上": round(np.nanpercentile(bs[:, k], 97.5), 1),
                         "行": int((d.足した段 == c).sum())})
        dd = bs[:, 0] - bs[:, 2]
        rows.append({"種類": kind, "指標": nm + " [1-10 − 33-100]", "足した段": "差",
                     "値(%)": round(e[0] - e[2], 1),
                     "95%下": round(np.percentile(dd, 2.5), 1),
                     "95%上": round(np.percentile(dd, 97.5), 1), "行": np.nan})
t = pd.DataFrame(rows)
for kind in ["手戻り", "移動"]:
    print(f"\n== {kind} ==")
    print(t[t.種類 == kind].drop(columns="種類").to_string(index=False))
t.to_csv(f"{OUT}/rework_kind.csv", index=False)
print(f"\n{OUT}/rework_kind.csv を書いた")

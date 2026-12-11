"""2026-12-11: 止めが中断より読めるのは「確認画面が出る行為に偏る」からか。

なぜ
  主張 126 で、同じ枠組みでも **止め AUC 0.7631 対 中断 0.6043** と差が出た。
  仮説: 止め(拒否)は**確認画面が出る行為**(commit・push・デプロイなど)でしか起きないので、
  「どの行為か」を知るだけでかなり当たる。中断は**どの行為でも起きうる**ので当たらない。
  だとすれば、**行為を固定して**比べれば差は消えるはず。
  消えなければ、行為の構成では説明できない別の違いがある。

やったこと
  特徴から**行為の one-hot を外し**、瞬間の特徴だけにする
  (log10(1+直前の間)・log10(1+2 つ前の間)・log10(1+セッション内の位置)・直前が読み系か)。
  人の中で中心化(分割の中で計算)。人を外した 5 分割の交差検証。
  **行為ごとに別々に模型を組み、行為ごとの AUC を出す**(その行為の正解が 40 件以上あるものだけ)。
  正解は 2 通り: 止め(veto_labels)/ 中断(turn_interrupts)。
  まとめの数字は、正解の件数で重みづけた平均 AUC。
  偽の対照(正解を人の中で並べ替え)も同じ形で取る。

出力
  data/derived/within_action_auc.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/within_action_auc.py(約 4 分)
"""
import duckdb
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)
READ_ACT = ("read", "read_only", "git_read", "git_history")

c = con.sql("""
  select session_id, user_id, timestamp, tool_call_id, turn_number, action
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and user_id is not null and timestamp is not null
""").df().sort_values(["session_id", "timestamp", "turn_number"]).reset_index(drop=True)
c["timestamp"] = pd.to_datetime(c.timestamp, utc=True)
c["前の間"] = c.groupby("session_id").timestamp.diff().dt.total_seconds()
c["2つ前の間"] = c.groupby("session_id").前の間.shift(1)
c["前の行為"] = c.groupby("session_id").action.shift(1)
c["位置"] = c.groupby("session_id").cumcount() + 1
c = c[c.前の間.notna() & (c.前の間 >= 0)].copy()
c["2つ前の間"] = c["2つ前の間"].fillna(c.前の間.median())

v = con.sql("""select distinct session_id, tool_call_id, true 止め
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null and tool_call_id is not null""").df()
it = con.sql("""select distinct session_id, t_call from 'data/derived/turn_interrupts.parquet'
                where t_call is not null""").df()
it["turn_number"] = it.t_call.astype("int64")
it = it[["session_id", "turn_number"]].drop_duplicates()
it["中断"] = True
n0 = len(c)
c = c.merge(v, on=["session_id", "tool_call_id"], how="left").merge(
    it, on=["session_id", "turn_number"], how="left")
assert len(c) == n0, (len(c), n0)
c["止め"] = c.止め.fillna(False).astype(int)
c["中断"] = c.中断.fillna(False).astype(int)
# 2026-12-11: 行為ごとの正解が 40〜274 件と薄く、AUC が 0.29〜0.74 と揺れていた。
# **止め または 中断**を足した版も出す(主張 128・129 ではこの手で「決められない」が決まった)。
c["介入"] = (c.止め.astype(bool) | c.中断.astype(bool)).astype(int)
print(f"介入(止め または 中断)= {int(c.介入.sum()):,}")
print(f"呼び出し {len(c):,}・止め {int(c.止め.sum()):,}・中断 {int(c.中断.sum()):,}")

FEAT = ["間", "間2", "位置", "直前が読み"]
c["間"] = np.log10(1 + c.前の間)
c["間2"] = np.log10(1 + c["2つ前の間"])
c["位置2"] = np.log10(1 + c.位置)
c = c.rename(columns={"位置": "_位置生", "位置2": "位置"})
c["直前が読み"] = c.前の行為.isin(READ_ACT).astype(float)


def auc_within(d, ycol, shuffle=False):
    y = d[ycol].values.copy()
    g = d.user_id.values
    if shuffle:
        for u, idx in pd.Series(np.arange(len(y))).groupby(g).groups.items():
            idx = np.array(idx)
            y[idx] = RNG.permutation(y[idx])
    if y.sum() < 40 or len(np.unique(g)) < 10:
        return np.nan, int(y.sum())
    X = d[FEAT].reset_index(drop=True)
    gs = pd.Series(g)
    X = X - X.groupby(gs).transform("mean")
    oof = np.zeros(len(y))
    try:
        for tr, te in GroupKFold(n_splits=5).split(X, y, g):
            m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, C=1.0))
            m.fit(X.iloc[tr], y[tr])
            oof[te] = m.predict_proba(X.iloc[te])[:, 1]
        return float(roc_auc_score(y, oof)), int(y.sum())
    except Exception:
        return np.nan, int(y.sum())


rows = []
for a, d in c.groupby("action"):
    if len(d) < 2000:
        continue
    for ycol in ["止め", "中断", "介入"]:
        au, n = auc_within(d, ycol)
        if np.isnan(au):
            continue
        aup, _ = auc_within(d, ycol, shuffle=True)
        rows.append({"行為": a, "正解": ycol, "呼び出し": len(d), "正解の数": n,
                     "AUC": round(au, 4), "[偽の対照] AUC": round(aup, 4) if not np.isnan(aup) else np.nan})
t = pd.DataFrame(rows)
t.to_csv("data/derived/within_action_auc.csv", index=False)
print("\n== 行為を固定したときの AUC(瞬間の特徴だけ)==")
print(t.sort_values(["正解", "正解の数"], ascending=[True, False]).to_string(index=False))
for ycol in ["止め", "中断", "介入"]:
    sub = t[t.正解 == ycol].dropna(subset=["AUC"])
    if len(sub):
        w = sub.正解の数
        print(f"\n{ycol}: 行為 {len(sub)} 種・正解 {int(w.sum()):,} 件・"
              f"件数で重みづけた平均 AUC {np.average(sub.AUC, weights=w):.4f}"
              f"(偽の対照 {np.average(sub['[偽の対照] AUC'].fillna(0.5), weights=w):.4f})")

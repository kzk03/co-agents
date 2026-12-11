"""2026-12-11: 止められる編集は「何度目に触ったファイル」か(主張 158 の次)。

なぜ
  主張 158 で、止める線は**ファイルの種類**にはないと分かった。
  機械で取れる別の手がかりを探す。**変更の大きさ**は使えない ——
  止められた編集は行を足していないので、大きさが記録に残らない(構造上の限界)。
  代わりに、**そのセッションでそのファイルを何度目に編集しているか**と
  **直前にそのファイルを読んでいるか**なら、止められた編集でも取れる。
  1 度目(新しく触るファイル)が止められやすいなら、主張 128(序盤の編集)と同じ筋で、
  **「初めて触るものを見せる」**という処方になる。

やったこと
  `file_edit` の呼び出し 226,863 本について、セッション内で**そのファイルを何度目に編集しているか**
  (1 / 2 / 3-5 / 6+)と、**その編集より前に同じセッションでそのファイルを読んだか**を出す。
  確認モードをそろえ、人を単位の bootstrap 2,000 回・seed 0。
  **セッション内の位置(主張 128)と絡む**ので、位置の段でも層にして見る。

出力
  data/derived/edit_recurrence.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/edit_recurrence.py(約 6 分)
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

calls = con.sql("""select session_id, user_id, tool_call_id, action, perm_mode,
                          lower(coalesce(file_path,'')) as fp, timestamp as ts
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and timestamp is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
calls = calls.sort_values(["session_id", "ts"]).reset_index(drop=True)
calls["位置"] = calls.groupby("session_id").cumcount() + 1
stop = con.sql("""select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
                  where not is_entireio and label_k3 is not null""").df()
calls["止め"] = calls.set_index(["session_id", "tool_call_id"]).index.isin(
    stop.set_index(["session_id", "tool_call_id"]).index).astype(float)

e = calls[(calls.action == "file_edit") & (calls.fp != "")].copy()
e["何度目"] = e.groupby(["session_id", "fp"]).cumcount() + 1
e["何度目段"] = pd.cut(e.何度目, [0, 1, 2, 5, 10**9], labels=["1 度目", "2 度目", "3-5 度目", "6 度目以上"])
# 直前に読んだか
rd = calls[calls.action.isin(["read", "read_only"]) & (calls.fp != "")]
R = {}
for (sid, fp), g in rd.groupby(["session_id", "fp"]):
    R[(sid, fp)] = np.sort(g.ts.values)
def read_before(sid, fp, t):
    a = R.get((sid, fp))
    return bool(a is not None and len(a) and a[0] < np.datetime64(t))
e["先に読んだ"] = [read_before(s, f, t) for s, f, t in zip(e.session_id, e.fp, e.ts)]
e["位置段"] = pd.cut(e.位置, [0, 32, 10**9], labels=["序盤(1-32)", "後半(33+)"])
e = e[e.user_id.notna()].copy().reset_index(drop=True)
print(f"== file_edit(パスのあるもの){len(e):,}・止め {int(e.止め.sum()):,} ==")
print(e.何度目段.value_counts().sort_index().to_string())
print(f"  先に読んだ {e.先に読んだ.mean()*100:.1f}%")

users = e.user_id.unique()
idx = {u: g.index.values for u, g in e.groupby("user_id")}
WT = e.groupby("perm_mode").size()
WT = WT / WT.sum()


def rate(d, by, cats):
    def est(x):
        g = x.groupby([by, "perm_mode"], observed=True).止め.agg(["sum", "count"])
        o = {}
        for k in cats:
            try:
                h = g.xs(k, level=by)
            except KeyError:
                o[k] = np.nan
                continue
            w = WT.reindex(h.index).fillna(0)
            o[k] = float((h["sum"] / h["count"] * w).sum() / w.sum() * 1000) if w.sum() > 0 else np.nan
        return o
    # 2026-12-11: はじめ np.intersect1d で部分集合に合わせていたが、
    # 226,703 行の配列を 2,000 回そろえるのが重すぎた(1 つの表で 10 分以上)。
    # **部分集合の中で人ごとの index を作り直す**ほうが速い。
    rng = np.random.default_rng(0)
    ix = {u: g.index.values for u, g in d.groupby("user_id")}
    us = list(ix)
    bs = [est(d.loc[np.concatenate([ix[u] for u in rng.choice(us, len(us), replace=True)])])
          for _ in range(2000)]
    ee = est(d)
    rows = []
    for k in cats:
        a = np.array([x[k] for x in bs])
        a = a[np.isfinite(a)]
        rows.append({by: k, "止める率(permil)": round(ee[k], 2) if np.isfinite(ee[k]) else np.nan,
                     "95%下": round(np.percentile(a, 2.5), 2) if len(a) else np.nan,
                     "95%上": round(np.percentile(a, 97.5), 2) if len(a) else np.nan,
                     "MDE": round(2.8 * np.std(a), 2) if len(a) else np.nan,
                     "編集": int((d[by] == k).sum()), "止め": int(d[d[by] == k].止め.sum())})
    return pd.DataFrame(rows)


C1 = ["1 度目", "2 度目", "3-5 度目", "6 度目以上"]
print("\n== そのファイルを何度目に編集しているか ==")
t1 = rate(e, "何度目段", C1)
print(t1.to_string(index=False))
print("\n== 先に読んだか ==")
e["読んだ"] = np.where(e.先に読んだ, "先に読んだ", "読んでいない")
t2 = rate(e, "読んだ", ["先に読んだ", "読んでいない"])
print(t2.to_string(index=False))
print("\n== セッション内の位置で層にして(1 度目 だけ)==")
rows = []
for seg in ["序盤(1-32)", "後半(33+)"]:
    d = e[e.位置段 == seg].copy()
    r = rate(d, "何度目段", C1)
    r["位置段"] = seg
    rows.append(r)
t3 = pd.concat(rows, ignore_index=True)
print(t3.to_string(index=False))
pd.concat([t1.rename(columns={"何度目段": "切り口"}).assign(表="何度目"),
           t2.rename(columns={"読んだ": "切り口"}).assign(表="先に読んだか"),
           t3.rename(columns={"何度目段": "切り口"}).assign(表="位置で層にして")],
          ignore_index=True).to_csv(f"{OUT}/edit_recurrence.csv", index=False)
print(f"\n{OUT}/edit_recurrence.csv を書いた")

"""2026-12-10: 「間が空くと止められる」(主張 112)は、待たされたからか、確認画面が出ていたからか。

なぜ
  主張 112・113 で「人が止めるのは間が空いたとき」(0-5 秒 2.58permil → 2-10 分 6.72permil)と分かった。
  だが**間の中身**が 2 通りありうる:
    (a) 待たされた … エージェントが黙って時間を使い、人が痺れを切らして割り込んだ
    (b) 確認待ち   … 確認画面が出て人の返事を待っていた。間が長いのは人が見ていた時間で、
                     「間が長いから止めた」のではなく「止めるかどうか考えていたから間が長い」
  (b) なら因果が逆で、主張 112 の読みは成り立たない。記録に確認画面は残らないので、2 つの切り口で分ける。

やったこと
  単位は呼び出し。間は直前の呼び出しからの秒(`.dt.total_seconds()`)。行為で層化、人を単位の bootstrap 2,000 回・seed 0。
  **切り口 1: 止め方**
    中断(interrupted)… 人が自分から割り込んだ。確認画面は関係ない → (a) の形
    拒否(rejected)  … 確認画面で断った → (b) が混ざりうる
    中断でも勾配が残れば、待たされたことは本物。
  **切り口 2: 許可モード**
    自動系(bypassPermissions・auto・acceptEdits・dontAsk)… 確認画面がほとんど出ない
    確認系(default・plan)                              … 確認画面が出る
    自動系でも勾配が残れば、確認待ちでは説明できない。
  どちらの切り口でも、止めの種類ごとに分母(その種類の止めが起きうる呼び出し)を変えずに率を出す。

出力
  data/derived/gap_why.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/gap_why.py(約 5 分)
"""
import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)
L = ["0-5 秒", "5-30", "30-120", "120-600", "600+"]
AUTO = ("bypassPermissions", "auto", "acceptEdits", "dontAsk")

c = con.sql("""
  select session_id, user_id, timestamp, tool_call_id, turn_number, action, outcome, perm_mode
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and user_id is not null and timestamp is not null
""").df().sort_values(["session_id", "timestamp", "turn_number"]).reset_index(drop=True)
c["timestamp"] = pd.to_datetime(c.timestamp, utc=True)
c["前の間"] = c.groupby("session_id").timestamp.diff().dt.total_seconds()
c = c[c.前の間.notna() & (c.前の間 >= 0)].copy()
c["間の段"] = pd.cut(c.前の間, [-0.001, 5, 30, 120, 600, 10 ** 9], labels=L)
c["モード"] = np.where(c.perm_mode.isin(AUTO), "自動系",
                      np.where(c.perm_mode.isin(("default", "plan")), "確認系", "不明"))
print(f"呼び出し {len(c):,}・人 {c.user_id.nunique():,}")
print(c.モード.value_counts().to_string())

v = con.sql("""select distinct session_id, tool_call_id, outcome vo
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null and tool_call_id is not null""").df()
n0 = len(c)
c = c.merge(v, on=["session_id", "tool_call_id"], how="left")
assert len(c) == n0, (len(c), n0)
c["中断"] = c.vo.eq("interrupted")
c["拒否"] = c.vo.eq("rejected")
print(f"中断 {int(c.中断.sum()):,}・拒否 {int(c.拒否.sum()):,}")


def run(df, ycol, tag):
    w0 = df[df[ycol]].groupby("action").size()
    if not len(w0):
        return []
    agg = df.groupby(["user_id", "action", "間の段"], observed=True).agg(
        s=(ycol, "sum"), n=(ycol, "size")).reset_index()

    def f(d):
        g = d.groupby(["間の段", "action"], observed=True).agg(s=("s", "sum"), n=("n", "sum")).reset_index()
        g = g[g.n > 0]
        g["w"] = g.action.map(w0).fillna(0)
        g["num"] = g.s / g.n * g.w
        t = g.groupby("間の段", observed=True).agg(num=("num", "sum"), w=("w", "sum"))
        return (t.num / t.w * 1000).reindex(L)

    pt = f(agg)
    us = agg.user_id.unique()
    idx = {u: gg.index.values for u, gg in agg.groupby("user_id")}
    acc = np.array([f(agg.loc[np.concatenate([idx[u] for u in RNG.choice(us, len(us), replace=True)])]).values
                    for _ in range(2000)], dtype=float)
    out = []
    for k, lv in enumerate(L):
        sub = df[df.間の段 == lv]
        out.append({"切り口": tag, "段": lv, "呼び出し": len(sub), "止め": int(sub[ycol].sum()),
                    "率(permil)": round(float(pt.iloc[k]), 2),
                    "95%下": round(float(np.nanpercentile(acc[:, k], 2.5)), 2),
                    "95%上": round(float(np.nanpercentile(acc[:, k], 97.5)), 2),
                    "MDE": round(2.8 * float(np.nanstd(acc[:, k])), 2)})
    return out


rows = []
rows += run(c, "中断", "止め方: 中断(自分から割り込んだ)")
rows += run(c, "拒否", "止め方: 拒否(確認画面で断った)")
for m in ["自動系", "確認系"]:
    d = c[c.モード == m]
    if d.user_id.nunique() >= 20:
        rows += run(d, "中断", f"モード {m}: 中断")
t = pd.DataFrame(rows)
t.to_csv("data/derived/gap_why.csv", index=False)
for tag in t.切り口.unique():
    print(f"\n== {tag} ==")
    print(t[t.切り口 == tag][["段", "呼び出し", "止め", "率(permil)", "95%下", "95%上", "MDE"]].to_string(index=False))

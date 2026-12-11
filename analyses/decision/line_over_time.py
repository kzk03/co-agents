"""2026-12-12: 同じ人の「線」は時間とともに動くか(案 2)。

なぜ
  主張 156 で「止める癖は半分だけ人のもの」、主張 172 で「半分の人はいつも同じ軸を直させる」と分かった。
  どちらも**人の中では一定**という見方だが、**時間とともに動く**なら別の暗黙知になる ——
  「**いつ見るのをやめるか**」。エージェントが信用できると分かるにつれて任せる範囲を広げているなら、
  それは言葉になっていない判断そのもの。
  主張 139 の壁(位置の効きと「見られているか」が分けられない)は、
  **同じ人の中でセッションをまたいで比べる**なら一部避けられる。

やったこと
  人ごとにセッションを**時刻順**に並べ、その人の **n 番目のセッション**での介入率を見る。
  - 介入 = 止め または 中断(主張 164 と同じ)
  - 率は**行為と確認モードをそろえた**もの(主張 108 の交絡を落とす)
  - 段は その人のセッションの**四分位**(前半から後半へ)。人ごとにそろえるので、
    セッション数の違いに依らない
  - **同じ人の中で**前半(1・2 段)と後半(3・4 段)を比べる(人の違いを層で落とす)
  - 人を単位の bootstrap 2,000 回・seed 0、MDE も出す
  **負の対照**: `read` の割合(判断でない作業の癖)。これも動くなら「人が変わった」ではなく
  「作業の中身が変わった」を見ているだけ。

出力
  data/derived/line_over_time.csv

再現手順
  docker compose run --rm -T app python analyses/decision/line_over_time.py(約 6 分)
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

calls = con.sql("""select session_id, user_id, tool_call_id, turn_number, action, perm_mode, timestamp as ts
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and timestamp is not null and user_id is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
stop = con.sql("""select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
                  where not is_entireio and label_k3 is not null""").df()
calls["止め"] = calls.set_index(["session_id", "tool_call_id"]).index.isin(
    stop.set_index(["session_id", "tool_call_id"]).index).astype(float)
it = con.sql("""select distinct session_id, t_call from 'data/derived/turn_interrupts.parquet'
                where t_call is not null""").df()
it["turn_number"] = it.t_call.astype("int64")
it = it[["session_id", "turn_number"]].drop_duplicates()
it["中断"] = 1.0
n0 = len(calls)
calls = calls.merge(it, on=["session_id", "turn_number"], how="left")
assert len(calls) == n0
calls["介入"] = ((calls.止め > 0) | (calls.中断.fillna(0) > 0)).astype(float)
calls["read率"] = (calls.action == "read").astype(float)

ses = (calls.groupby(["user_id", "session_id"]).agg(開始=("ts", "min"), 本数=("ts", "size"))
       .reset_index())
ses = ses[ses.本数 >= 20].copy()
n = ses.groupby("user_id").size()
ses = ses[ses.user_id.isin(n[n >= 8].index)].copy()      # 四分位に割るので 8 セッション以上
ses = ses.sort_values(["user_id", "開始"])
ses["段"] = ses.groupby("user_id").cumcount()
ses["段"] = ses.groupby("user_id").段.transform(lambda s: pd.qcut(s.rank(method="first"), 4,
                                                                 labels=["1 前半", "2", "3", "4 後半"]))
H = dict(zip(ses.session_id, ses.段.astype(str)))
c = calls[calls.session_id.isin(set(ses.session_id))].copy()
c["段"] = c.session_id.map(H)
print(f"== 人 {ses.user_id.nunique():,}・セッション {len(ses):,}(20 呼び出し以上・1 人 8 セッション以上)==")
print(f"  呼び出し {len(c):,}・介入 {int(c.介入.sum()):,}")
CATS = ["1 前半", "2", "3", "4 後半"]
WT = c.groupby(["action", "perm_mode"]).size()
WT = WT / WT.sum()


def est(x, col):
    g = x.groupby(["action", "perm_mode", "段"], observed=True)[col].agg(["sum", "count"])
    o = {}
    for k in CATS:
        try:
            h = g.xs(k, level="段")
        except KeyError:
            o[k] = np.nan
            continue
        w = WT.reindex(h.index).fillna(0)
        o[k] = float((h["sum"] / h["count"] * w).sum() / w.sum() * 1000) if w.sum() > 0 else np.nan
    return o


users = c.user_id.unique()
idx = {u: g.index.values for u, g in c.groupby("user_id")}
rng = np.random.default_rng(0)
BOOT = [np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)]) for _ in range(2000)]
rows = []
for nm, col in [("介入される率", "介入"), ("[負の対照] read の割合", "read率")]:
    bs = [est(c.loc[b], col) for b in BOOT[:500]]
    e = est(c, col)
    for k in CATS:
        a = np.array([x[k] for x in bs])
        a = a[np.isfinite(a)]
        rows.append({"指標": nm, "段": k, "値(permil)": round(e[k], 2),
                     "95%下": round(np.percentile(a, 2.5), 2), "95%上": round(np.percentile(a, 97.5), 2)})
    d = np.array([x["4 後半"] - x["1 前半"] for x in bs])
    d = d[np.isfinite(d)]
    rows.append({"指標": nm, "段": "後半 − 前半", "値(permil)": round(e["4 後半"] - e["1 前半"], 2),
                 "95%下": round(np.percentile(d, 2.5), 2), "95%上": round(np.percentile(d, 97.5), 2),
                 "MDE": round(2.8 * np.std(d), 2)})
t = pd.DataFrame(rows)
print("\n== その人の何番目のセッションか(行為と確認モードをそろえた)==")
print(t.to_string(index=False))

print("\n== 同じ人の中で 前半(1・2)対 後半(3・4)==")
c["前後"] = np.where(c.段.isin(["1 前半", "2"]), "前半", "後半")
g = c.groupby(["user_id", "前後", "action", "perm_mode"], observed=True).介入.agg(["sum", "count"])
g["w"] = WT.reindex(pd.MultiIndex.from_arrays(
    [g.index.get_level_values("action"), g.index.get_level_values("perm_mode")])).values
g["w"] = g.w.fillna(0)
g["r"] = g["sum"] / g["count"]
pu = (g.groupby(level=["user_id", "前後"])
      .apply(lambda x: (x.r * x.w).sum() / x.w.sum() * 1000 if x.w.sum() > 0 else np.nan)).unstack().dropna()
dif = pu["後半"] - pu["前半"]
us = dif.index.values
rng = np.random.default_rng(0)
bs = [dif.loc[rng.choice(us, len(us), replace=True)].mean() for _ in range(2000)]
print(f"  人 {len(dif):,}・同じ人の中の差(後半 − 前半) {dif.mean():+.2f}permil "
      f"[{np.percentile(bs,2.5):.2f}, {np.percentile(bs,97.5):.2f}]・MDE {2.8*np.std(bs):.2f}")
print(f"  前半 {pu['前半'].mean():.2f} ・ 後半 {pu['後半'].mean():.2f}permil")
t = pd.concat([t, pd.DataFrame([{"指標": "同じ人の中(後半 − 前半)", "段": "差",
                                 "値(permil)": round(dif.mean(), 2),
                                 "95%下": round(np.percentile(bs, 2.5), 2),
                                 "95%上": round(np.percentile(bs, 97.5), 2),
                                 "MDE": round(2.8 * np.std(bs), 2)}])], ignore_index=True)
t.to_csv(f"{OUT}/line_over_time.csv", index=False)
print(f"\n{OUT}/line_over_time.csv を書いた")

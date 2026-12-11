"""2026-12-11: 「止める癖」の人の分は、何を止めるかの違いか、同じものへの閾値の違いか(主張 156 の次)。

なぜ
  主張 156 で、止める癖は人に張り付いている(rho 0.450)が、作業の癖(0.723)ほどではないと分かった。
  その**人の分の中身**が 2 通りあり、処方が変わる:
    (何を) 人によって**見る行為が違う**(ある人は push だけ、ある人は編集も見る)
           → 仕組みは「その人が何を見たいか」を聞けばよい
    (閾値) 同じ行為でも**通す/止めるの線が違う**
           → 聞いても言葉にならない。人が居ないと決まらない
  分けるには、**行為ごとに split-half** を取ればよい。

やったこと
  主張 156 と同じ split-half(セッションを奇数番目 / 偶数番目に割る)。
  (a) **閾値**: 行為ごとに、半分どうしの止める率の順位相関。
      同じ行為の中で一貫しているなら、線の引き方が人ごとに違う。
  (b) **何を**: 人ごとの「止めた行為の内訳」(行為別の止め数の割合)が半分どうしでどれだけ似ているか
      (コサイン類似度)。似ているなら、見る対象が人ごとに決まっている。
  どちらも**セッションを人の間で割り直した偶然の水準**(200 回・seed 0)と比べる。
  確認モードはそろえる(主張 108)。

出力
  data/derived/personal_what_or_threshold.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/personal_what_or_threshold.py(約 8 分)
"""
import duckdb
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

calls = con.sql("""select session_id, user_id, tool_call_id, action, perm_mode, timestamp as ts
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and timestamp is not null and user_id is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
stop = con.sql("""select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
                  where not is_entireio and label_k3 is not null""").df()
calls["止め"] = calls.set_index(["session_id", "tool_call_id"]).index.isin(
    stop.set_index(["session_id", "tool_call_id"]).index).astype(float)
ses = (calls.groupby(["user_id", "session_id"])
       .agg(開始=("ts", "min"), 呼び出し=("ts", "size")).reset_index())
ses = ses[ses.呼び出し >= 20].copy()
n = ses.groupby("user_id").size()
ses = ses[ses.user_id.isin(n[n >= 4].index)].copy()
calls = calls[calls.session_id.isin(set(ses.session_id))].copy()
TOP = calls.groupby("action").止め.sum().sort_values(ascending=False).head(5)
print(f"== 人 {ses.user_id.nunique():,}・セッション {len(ses):,}・止め {int(calls.止め.sum()):,} ==")
print("  止めの多い行為:", {k: int(x) for k, x in TOP.items()})
ACTS = list(TOP.index)


def halves(sdf):
    s = sdf.sort_values(["user_id", "開始"]).copy()
    s["半分"] = s.groupby("user_id").cumcount() % 2
    return dict(zip(s.session_id, s.半分)), dict(zip(s.session_id, s.user_id))


def measure(hmap, umap):
    c = calls.copy()
    c["半分"] = c.session_id.map(hmap)
    c["user_id"] = c.session_id.map(umap)
    out = {}
    # (a) 行為ごとの閾値
    for a in ACTS:
        x = c[c.action == a]
        if len(x) == 0:
            out[a] = np.nan
            continue
        wt = x.groupby("perm_mode").size()
        wt = wt / wt.sum()
        g = x.groupby(["user_id", "半分", "perm_mode"], observed=True).止め.agg(["sum", "count"])
        g["w"] = wt.reindex(g.index.get_level_values("perm_mode")).values
        g["r"] = g["sum"] / g["count"]
        r = g.groupby(level=["user_id", "半分"]).apply(
            lambda z: (z.r * z.w).sum() / z.w.sum() if z.w.sum() > 0 else np.nan).unstack().dropna()
        out[a] = spearmanr(r[0], r[1]).statistic if len(r) >= 20 else np.nan
    # (b) 止めた行為の内訳の似かた
    v = (c[c.止め > 0].groupby(["user_id", "半分", "action"], observed=True).size()
         .unstack(fill_value=0))
    sim = []
    for u in v.index.get_level_values("user_id").unique():
        try:
            a0, a1 = v.loc[(u, 0)].values.astype(float), v.loc[(u, 1)].values.astype(float)
        except KeyError:
            continue
        if a0.sum() < 2 or a1.sum() < 2:
            continue
        sim.append(float(a0 @ a1 / (np.linalg.norm(a0) * np.linalg.norm(a1))))
    out["内訳の似かた"] = float(np.mean(sim)) if sim else np.nan
    out["内訳を出せた人"] = len(sim)
    return out


hmap, umap = halves(ses)
real = measure(hmap, umap)
print("\n== 本物 ==")
for k, x in real.items():
    print(f"  {k}: {x:.3f}" if isinstance(x, float) else f"  {k}: {x}")

print("\n== 偶然の水準(セッションを人の間で割り直す・200 回)==")
rng = np.random.default_rng(0)
owners = ses.user_id.values.copy()
sh = []
for _ in range(200):
    o2 = rng.permutation(owners)
    s2 = ses.copy()
    s2["user_id"] = o2
    h2, u2 = halves(s2)
    sh.append(measure(h2, u2))
res = []
for k in list(real.keys()):
    if k == "内訳を出せた人":
        continue
    a = np.array([x[k] for x in sh], dtype=float)
    a = a[np.isfinite(a)]
    res.append({"指標": k, "本物": round(real[k], 3) if np.isfinite(real[k]) else np.nan,
                "偶然": round(float(np.mean(a)), 3) if len(a) else np.nan,
                "偶然95%下": round(float(np.percentile(a, 2.5)), 3) if len(a) else np.nan,
                "偶然95%上": round(float(np.percentile(a, 97.5)), 3) if len(a) else np.nan,
                "止め": int(TOP.get(k, np.nan)) if k in TOP.index else real.get("内訳を出せた人", np.nan)})
t = pd.DataFrame(res)
print(t.to_string(index=False))
t.to_csv(f"{OUT}/personal_what_or_threshold.csv", index=False)
print(f"\n{OUT}/personal_what_or_threshold.csv を書いた")

# ---- 2026-12-11 追記: 中断も足して件数を増やす ----
# 行為ごとの止めが 122〜234 件と薄く、run・bash_other・git_commit では決められなかった。
# **中断(turn_interrupts)も「人の介入」に足す**と 2〜3 倍になる(主張 153 の教訓を当てる)。
print("\n== 中断も足して数え直す ==")
_it = con.sql("""select distinct session_id, t_call from 'data/derived/turn_interrupts.parquet'
                 where t_call is not null""").df()
_it["turn_number"] = _it.t_call.astype("int64")
_it = _it[["session_id", "turn_number"]].drop_duplicates()
_it["中断"] = 1.0
_tn = con.sql("""select session_id, tool_call_id, turn_number from 'data/derived/tool_calls_cond.parquet'
                 where not is_entireio""").df().drop_duplicates(["session_id", "tool_call_id"])
_n = len(calls)
calls = calls.merge(_tn, on=["session_id", "tool_call_id"], how="left")
calls = calls.merge(_it, on=["session_id", "turn_number"], how="left")
calls = calls.drop_duplicates(["session_id", "tool_call_id"])
calls["止め"] = ((calls.止め > 0) | (calls.中断.fillna(0) > 0)).astype(float)
print(f"  介入(止め または 中断)= {int(calls.止め.sum()):,}")
TOP2 = calls.groupby("action").止め.sum().sort_values(ascending=False).head(5)
print("  介入の多い行為:", {k: int(x) for k, x in TOP2.items()})
ACTS = list(TOP2.index)
hmap, umap = halves(ses)
real2 = measure(hmap, umap)
print("\n== 本物(介入)==")
for k, x in real2.items():
    print(f"  {k}: {x:.3f}" if isinstance(x, float) else f"  {k}: {x}")
rng = np.random.default_rng(0)
owners = ses.user_id.values.copy()
sh2 = []
for _ in range(200):
    o2 = rng.permutation(owners)
    s2 = ses.copy()
    s2["user_id"] = o2
    h2, u2 = halves(s2)
    sh2.append(measure(h2, u2))
res2 = []
for k in list(real2.keys()):
    if k == "内訳を出せた人":
        continue
    a = np.array([x[k] for x in sh2], dtype=float)
    a = a[np.isfinite(a)]
    res2.append({"指標": k, "本物": round(real2[k], 3) if np.isfinite(real2[k]) else np.nan,
                 "偶然": round(float(np.mean(a)), 3) if len(a) else np.nan,
                 "偶然95%下": round(float(np.percentile(a, 2.5)), 3) if len(a) else np.nan,
                 "偶然95%上": round(float(np.percentile(a, 97.5)), 3) if len(a) else np.nan,
                 "介入": int(TOP2.get(k, np.nan)) if k in TOP2.index else real2.get("内訳を出せた人", np.nan)})
t2 = pd.DataFrame(res2)
print("\n== 偶然の水準と比べる(介入)==")
print(t2.to_string(index=False))
t2.to_csv(f"{OUT}/personal_what_or_threshold_k2.csv", index=False)
print(f"{OUT}/personal_what_or_threshold_k2.csv を書いた")

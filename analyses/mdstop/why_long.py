"""2026-12-11: 「長い発言の後は止めやすい」の中身を割る(主張 136 の次)。

なぜ
  主張 136 で、止められる直前のエージェントの発言は**平均 50 文字長い**と分かった
  (「できた・問題ない」と言っているかは関係なかった)。
  だが「長い」には 2 つの読みがあり、意味がまったく違う:
    (A) **作業量の代理** … たくさんやったから発言が長い。人は**量**に反応している(まともな見張り)
    (B) **読む手間そのもの** … 長い文を見せられたから止まる。人は**読める量**でしか見ていない(危うい)
  どちらかで、出口が変わる。(A) なら「量が増えたら人に見せる」、(B) なら「短くまとめて見せる」。

やったこと
  単位は、直前 5 分以内にエージェントの発言がある呼び出し(止めのあるセッション)。
  - **長さ**: 直前の発言の文字数(4 分位)
  - **作業量**: 直前の人の発話から、その呼び出しまでの**呼び出しの数**(4 分位)
  この 2 つを**互いに層にして**止める率を見る(どちらが効いているかを分ける)。
  **行為と確認モードは必ずそろえる**(主張 108 より、モードで止める率が約 7 倍変わるため)。
  人を単位の bootstrap 2,000 回・seed 0、MDE も出す。

出力
  data/derived/why_long.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/why_long.py(約 8 分)
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

v = con.sql("""select distinct session_id from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null""").df()
sids = tuple(v.session_id)
calls = con.sql(f"""select session_id, user_id, tool_call_id, action, perm_mode, timestamp as ts
                    from 'data/derived/tool_calls_cond.parquet'
                    where session_id in {sids} and not is_entireio and timestamp is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
stop = con.sql("""select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
                  where not is_entireio and label_k3 is not null""").df()
calls["止め"] = calls.set_index(["session_id", "tool_call_id"]).index.isin(
    stop.set_index(["session_id", "tool_call_id"]).index)
# (4) で走りを切るのに行の順が要る。ここで時刻順にそろえる。
calls = calls.sort_values(["session_id", "ts"]).reset_index(drop=True)

ar = con.sql(f"""select session_id, timestamp as ts, length(content) as n
                 from 'data/swe-chat/conversations.parquet'
                 where session_id in {sids} and turn_type = 'assistant_response'
                   and content is not null and timestamp is not null""").df()
ar["ts"] = pd.to_datetime(ar.ts, utc=True).dt.tz_localize(None)
up = con.sql(f"""select session_id, timestamp as ts from 'data/swe-chat/conversations.parquet'
                 where session_id in {sids} and turn_type = 'user_prompt' and timestamp is not null""").df()
up["ts"] = pd.to_datetime(up.ts, utc=True).dt.tz_localize(None)
print(f"== 呼び出し {len(calls):,}・止め {int(calls.止め.sum()):,}・発言 {len(ar):,}・人の発話 {len(up):,} ==")

A = {s: (g.ts.values, g.n.values) for s, g in ar.sort_values("ts").groupby("session_id")}
U = {s: g.ts.values for s, g in up.sort_values("ts").groupby("session_id")}
W = np.timedelta64(300, "s")
# 2026-12-11 直し: セッションごとのループで作った値を、そのまま列に代入してはいけない。
# groupby の順と元の行の順が違うので **1 行ずつずれる**。index を持たせて代入する。
LEN = pd.Series(np.nan, index=calls.index)
WORK = pd.Series(np.nan, index=calls.index)
for sid, g in calls.groupby("session_id"):
    g = g.sort_values("ts")
    T = g.ts.values
    at, an = A.get(sid, (np.array([], dtype="datetime64[ns]"), np.array([])))
    ut = U.get(sid, np.array([], dtype="datetime64[ns]"))
    ia = np.searchsorted(at, T)
    iu = np.searchsorted(ut, T)
    ic = np.arange(len(T))                     # その呼び出しまでの本数(セッション内の位置)
    LEN.loc[g.index] = [float(an[j - 1]) if j > 0 and t - at[j - 1] <= W else np.nan
                        for t, j in zip(T, ia)]
    WORK.loc[g.index] = [float(c0 - int(np.searchsorted(T, ut[u - 1]))) if u > 0 else float(c0)
                         for u, c0 in zip(iu, ic)]
calls["長さ"] = LEN
calls["作業量"] = WORK
c = calls[calls.長さ.notna()].copy()
print(f"  直前に発言のある呼び出し {len(c):,}・止め {int(c.止め.sum()):,}")

c["長さ段"] = pd.qcut(c.長さ, 4, labels=["短い", "やや短", "やや長", "長い"])
c["作業段"] = pd.qcut(c.作業量.rank(method="first"), 4, labels=["少ない", "やや少", "やや多", "多い"])
print("\n  長さの四分位:", [int(x) for x in c.長さ.quantile([.25, .5, .75]).values],
      "文字 / 作業量の四分位:", [int(x) for x in c.作業量.quantile([.25, .5, .75]).values], "本")


def rate(d, by):
    """行為と確認モードをそろえた止める率(permil)。人を単位の bootstrap。"""
    users = d.user_id.dropna().unique()
    idx = {u: g.index.values for u, g in d[d.user_id.notna()].groupby("user_id")}
    wt = d.groupby(["action", "perm_mode"]).size()
    wt = wt / wt.sum()

    def est(dd):
        g = dd.groupby(["action", "perm_mode", by], observed=True).止め.agg(["sum", "count"])
        out = {}
        for k in d[by].cat.categories:
            try:
                h = g.xs(k, level=by)
            except KeyError:
                out[k] = np.nan
                continue
            w = wt.reindex(h.index).fillna(0)
            out[k] = float((h["sum"] / h["count"] * w).sum() / w.sum() * 1000) if w.sum() > 0 else np.nan
        return out

    rng = np.random.default_rng(0)
    bs = [est(d.loc[np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)])])
          for _ in range(2000)]
    e = est(d)
    rows = []
    for k in d[by].cat.categories:
        a = np.array([x[k] for x in bs])
        a = a[np.isfinite(a)]
        rows.append({by: k, "止める率(permil)": round(e[k], 2),
                     "95%下": round(np.percentile(a, 2.5), 2), "95%上": round(np.percentile(a, 97.5), 2),
                     "MDE": round(2.8 * np.std(a), 2), "呼び出し": int((d[by] == k).sum())})
    return pd.DataFrame(rows)


print("\n== (1) 直前の発言の長さ(行為と確認モードをそろえた)==")
t1 = rate(c, "長さ段")
print(t1.to_string(index=False))
print("\n== (2) 作業量(直前の人の発話からの呼び出し数)==")
t2 = rate(c, "作業段")
print(t2.to_string(index=False))

print("\n== (3) 互いに層にする ==")
rows = []
for name, hold, by in [("作業量をそろえて長さを見る", "作業段", "長さ段"),
                       ("長さをそろえて作業量を見る", "長さ段", "作業段")]:
    for k in c[hold].cat.categories:
        d = c[c[hold] == k].copy()
        if d.止め.sum() < 20:
            continue
        r = rate(d, by)
        lo, hi = r["止める率(permil)"].iloc[0], r["止める率(permil)"].iloc[-1]
        rows.append({"見方": name, f"そろえた段({hold})": k, "いちばん下": lo, "いちばん上": hi,
                     "倍": round(hi / lo, 2) if lo and np.isfinite(lo) and lo > 0 else np.nan,
                     "呼び出し": len(d), "止め": int(d.止め.sum())})
t3 = pd.DataFrame(rows)
print(t3.to_string(index=False))

pd.concat([t1.assign(表="長さ"), t2.assign(表="作業量"), t3.assign(表="互いに層")],
          ignore_index=True).to_csv(f"{OUT}/why_long.csv", index=False)
print(f"\n{OUT}/why_long.csv を書いた")

# ---- (4) 生存者バイアスを切り分ける ----
# 作業量の勾配(人の発話から離れるほど止めない)は、**止められた走りが早く終わる**ことでも出る。
# 「よく見られている走り」は早く止められて危険集合から抜け、後ろには「見られていない走り」だけが残る(frailty)。
# 切り分け: **同じ長さまで届いた走りの中で**、頭のほうと後ろのほうを比べる。
# 走りが長いこと自体をそろえるので、frailty では説明できない。
print("\n== (4) 同じ長さまで届いた走りの中で、頭と後ろを比べる ==")
calls["走り"] = calls.session_id + "|" + calls.groupby("session_id").作業量.transform(
    lambda s: (s.diff() < 0).cumsum()).astype(str)
cc = calls[calls.長さ.notna()].copy()
L = cc.groupby("走り").作業量.max()
rows = []
for lo, hi, head, tail in [(16, 10**9, "1-4 本目", "13-16 本目"), (32, 10**9, "1-4 本目", "29-32 本目"),
                           (64, 10**9, "1-8 本目", "57-64 本目")]:
    d = cc[cc.走り.isin(L[L >= lo].index)].copy()
    h0, h1 = (1, 4) if lo < 64 else (1, 8)
    t0, t1 = (lo - 3, lo) if lo < 64 else (lo - 7, lo)
    d = d[((d.作業量 >= h0) & (d.作業量 <= h1)) | ((d.作業量 >= t0) & (d.作業量 <= t1))]
    d["段"] = np.where(d.作業量 <= h1, "頭", "後ろ")
    d["段"] = pd.Categorical(d.段, ["頭", "後ろ"])
    if d.止め.sum() < 20:
        continue
    r = rate(d, "段")
    rows.append({"届いた長さ": f"{lo} 本以上", "走り": d.走り.nunique(),
                 f"頭({head})": r.loc[0, "止める率(permil)"], f"後ろ({tail})": r.loc[1, "止める率(permil)"],
                 "頭 95%": f"[{r.loc[0,'95%下']}, {r.loc[0,'95%上']}]",
                 "後ろ 95%": f"[{r.loc[1,'95%下']}, {r.loc[1,'95%上']}]",
                 "倍": round(r.loc[0, "止める率(permil)"] / r.loc[1, "止める率(permil)"], 2)
                 if r.loc[1, "止める率(permil)"] > 0 else np.nan})
t4 = pd.DataFrame(rows)
print(t4.to_string(index=False))
t4.to_csv(f"{OUT}/why_long_survivor.csv", index=False)
print(f"{OUT}/why_long_survivor.csv を書いた")

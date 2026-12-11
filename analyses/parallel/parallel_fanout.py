"""CCC5 の確かめ 2: 「並行」のうち、人が別々の作業を見ている分と、同じ指示をばらまいた分(fan-out)を分ける。

背景(読んだ例から)
  audit_samples/parallel_2026-12-08.csv の 20 件を読むと、13 件は 1 人が別々の作業を並べている場面だったが、
  3 件は役割を書いた定型の指示で何本も起こす仕組み(「# Your Specialist Role」「Agent Team Prompt」「swarmforge-*」)、
  4 件は同じ指示文が複数のセッションに出ている(同じことを並べて試す・やり直し)だった。
  後の 2 つでは、人ははじめから 1 本ずつ見るつもりがない。注意の予算の話はこの混ざりに弱いので、機械的に分けて出し直す。

機械的な印(どちらも、その時刻より前のその人の発話で決める)
  同じ指示   : 窓の中の別のセッションの「直前の人の発話」が、着目のセッションのそれと同じ(空白をそろえて先頭 200 字)
  指示が無い : 窓の中の別のセッションに、その時刻までの人の発話が 1 つも無い(仕組みが起こしたまま人が触っていない)
  別の作業   : 上のどちらでもない

出力: data/derived/parallel_fanout.csv(内訳)・parallel_fanout_budget.csv(別の作業だけで出し直した注意の予算)
実行: docker compose run --rm -T app python analyses/parallel/parallel_fanout.py
前提: analyses/parallel/parallel_oversight.py(parallel_calls.parquet)
"""
import os
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from concurrency import _ns  # noqa: E402

SEED, B, K_MDE, W = 0, 2000, 1.96 + 0.84, 5
OUT_DIR = os.environ.get("CCC5_OUT", "data/derived")
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
calls = pd.read_parquet(f"{OUT_DIR}/parallel_calls.parquet")
calls = calls.sort_values(["user_id", "ts"]).reset_index(drop=True)
pr = con.sql("""select session_id, timestamp ts,
                       lower(regexp_replace(left(content, 200), '\\s+', ' ', 'g')) txt
                from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' and timestamp is not null
                  and content not like '[Request interrupted%' and content not like '<%'""").df()
pr = pr[pr.session_id.isin(set(calls.session_id))].sort_values("ts")
prb = {s: (_ns(g.ts), g.txt.to_numpy()) for s, g in pr.groupby("session_id")}


def last_prompt(sid, t):
    tsx, txt = prb.get(sid, (None, None))
    if tsx is None:
        return None
    i = np.searchsorted(tsx, t, "right") - 1
    return txt[i] if i >= 0 else None


# 窓の中の相手セッションを並べ、印を付ける
WN = W * 60 * 10 ** 9
kinds = np.zeros(len(calls), dtype="int8")   # 0 単独 / 1 別の作業 / 2 同じ指示 / 3 指示が無い
cal_t = _ns(calls.ts)
for u, g in calls.groupby("user_id", sort=False):
    idx = g.index.to_numpy()
    t = cal_t[idx]
    sid = g.session_id.to_numpy()
    cnt, lo = {}, 0
    for i in range(len(g)):
        while t[lo] < t[i] - WN:
            cnt[sid[lo]] -= 1
            if cnt[sid[lo]] == 0:
                del cnt[sid[lo]]
            lo += 1
        others = [s for s in cnt if s != sid[i]]
        if not others:
            cnt[sid[i]] = cnt.get(sid[i], 0) + 1
            continue
        mine = last_prompt(sid[i], int(t[i]))
        k = 3
        for s in others:
            p = last_prompt(s, int(t[i]))
            if p is None:
                k = min(k, 3)
            elif mine is not None and p == mine:
                k = min(k, 2)
            else:
                k = 1
                break
        kinds[idx[i]] = k
        cnt[sid[i]] = cnt.get(sid[i], 0) + 1
calls["並行の型"] = pd.Series(kinds, index=calls.index).map({0: "単独", 1: "別の作業", 2: "同じ指示", 3: "指示が無い"})
cn = calls[~calls.user_inferred]
tab = cn.groupby("並行の型").agg(呼び出し=("ts", "size"), 人=("user_id", "nunique")).reset_index()
tab["割合"] = (tab.呼び出し / len(cn) * 100).round(2)
print(tab.to_string(index=False), flush=True)
tab.to_csv(f"{OUT_DIR}/parallel_fanout.csv", index=False)

# 注意の予算を「別の作業」だけで出し直す(同じ指示・指示が無い は単独と同じ扱いにはせず、枠ごと落とす)
bk = calls[["user_id", "session_id", "ts", "user_inferred", "並行の型"]].copy()
bk["slot"] = bk.ts.dt.floor("10min")
agg = bk.groupby(["user_id", "slot"]).agg(N=("session_id", "nunique"), 呼び出し=("ts", "size"),
                                          ui=("user_inferred", "first"),
                                          fan=("並行の型", lambda x: ((x == "同じ指示") | (x == "指示が無い")).any())).reset_index()
prs = pr.copy()
smap = calls.groupby("session_id").user_id.first()
prs["user_id"] = prs.session_id.map(smap)
prs["slot"] = prs.ts.dt.floor("10min")
agg = agg.join(prs.groupby(["user_id", "slot"]).size().rename("発話"), on=["user_id", "slot"]).fillna({"発話": 0})
st = calls.assign(stop=(calls.outcome != "ok").astype(int)).groupby(
    [calls.user_id, calls.ts.dt.floor("10min")]).stop.sum().rename("止め")
st.index.names = ["user_id", "slot"]
agg = agg.join(st, on=["user_id", "slot"]).fillna({"止め": 0})
agg["手数"] = agg["発話"] + agg["止め"]
agg["Ncat"] = pd.cut(agg.N, [0, 1, 3, 8, 10 ** 9], labels=["1", "2-3", "4-8", "9+"])
GN = agg[(~agg.ui) & (~agg.fan)]
print(f"  fan-out を含む枠を落とした: {len(agg[~agg.ui]):,} → {len(GN):,}", flush=True)
rows = []
for lv in ("2-3", "4-8"):
    d = GN[GN.Ncat.isin(["1", lv])].copy()
    d["g"] = (d.Ncat == lv).astype(int)
    d["手数率"] = d["手数"] / d["呼び出し"]
    for y, sc, u in (("手数", 1, "件/10分"), ("呼び出し", 1, "件/10分"), ("手数率", 1000, "‰")):
        a = d.groupby(["user_id", "g"])[y].agg(["size", "sum"]).reset_index()
        n1 = a[a.g == 1].set_index("user_id"); n0 = a[a.g == 0].set_index("user_id")
        uu = n1.index.intersection(n0.index)
        if len(uu) < 5:
            continue
        w = (n1["size"][uu] * n0["size"][uu] / (n1["size"][uu] + n0["size"][uu])).to_numpy()
        p1 = (n1["sum"][uu] / n1["size"][uu]).to_numpy(); p0 = (n0["sum"][uu] / n0["size"][uu]).to_numpy()
        est = lambda ww: float((ww * (p1 - p0)).sum() / ww.sum())  # noqa: E731
        base = lambda ww: float((ww * p0).sum() / ww.sum())  # noqa: E731
        pt, bs0 = est(w), base(w)
        bb = np.array([est(w * rng.multinomial(len(uu), np.ones(len(uu)) / len(uu))) for _ in range(B)])
        rows.append(dict(比べ=f"N={lv} 対 N=1・{y}", 人=len(uu), もとの率=bs0 * sc, 差=pt * sc,
                         lo95=np.percentile(bb, 2.5) * sc, hi95=np.percentile(bb, 97.5) * sc,
                         比=1 + pt / bs0 if bs0 else np.nan, 尺度=u))
        print(f"  [G2] {rows[-1]['比べ']}: もと {rows[-1]['もとの率']:.2f}{u} 差 {rows[-1]['差']:+.2f} "
              f"[{rows[-1]['lo95']:+.2f}, {rows[-1]['hi95']:+.2f}] 比 {rows[-1]['比']:.2f} 人 {len(uu)}", flush=True)
pd.DataFrame(rows).to_csv(f"{OUT_DIR}/parallel_fanout_budget.csv", index=False)
print("== 終わり ==", flush=True)

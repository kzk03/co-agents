"""2026-12-09-h: CCC5 の主な結果(注意の予算)の推定のしかたを直し、対象リポジトリを絞っても崩れないかを見る。

**この分析で CCC5 (G) の取り違えが見つかった(2026-12-09)**
  CCC5 では「呼び出し 1 つあたりの人の手数」を、人 × 10 分の枠ごとに (手数 ÷ 呼び出し) を出してから
  枠を同じ重みで平均していた(枠ごとの率の平均)。しかし N=1 の枠の 14.7% は呼び出しが 1〜2 回しかなく、
  その枠の率は平均 568permil(発話 1 回 ÷ 呼び出し 1 回 = 1000permil)になる。これが 100 呼び出しの枠と同じ重みで
  入るため、N=1 側だけが押し上げられていた。
    枠ごとの率の平均: N=1 179.9permil → N=2-3 130.1permil(0.72 倍)
    合計どうしの比  : N=1  79.7permil → N=2-3  80.9permil(1.02 倍)
  「呼び出し 1 つあたりの人の関与」を言うなら、合計どうしの比(プール)が正しい。
  この分析は合計どうしの比を主にし、枠ごとの率の平均も並べて出す。

なぜ
  ユーザーから 2 度「スター数で絞った方がいいのでは。盲目的に AI を使っている人のデータを見ている気がする」という
  指摘があった。SWE-chat の 707 リポジトリは star 0 が 55%・1-9 が 29% で、85% が star 10 未満(2026-12-09 の
  docs/research/data_compare.md)。CCC5 の主な結果が、この層に引っ張られていないかを確かめる。

何を確かめるか
  CCC5 (G) の中心の値だけに絞る: **呼び出し 1 つあたりの人の手数**(= 人の発話 + 止め)が、
  同時に動くセッションの数 N が増えると N=1 の何倍になるか(全体では N=2-3 で 0.64 倍・N=4-8 で 0.53 倍)。
  内訳(発話・止め)も出す。絞り方は 4 つ:
    全部 / star ≥ 10 / star ≥ 100 / repo_type_audience = developer
  star は repositories.parquet の repo_github_metadata の stargazers_count。セッションのリポジトリは
  parallel_calls.parquet の repo_id。

作り(CCC5 (G) と同じ)
  人 × 10 分の枠ごとに、動いていたセッションの数 N・呼び出し数・人の発話の数・止めの数を数える。
  人の発話 = conversations の user_prompt(「[Request interrupted」「<」で始まる行を除く)。
  止め = 呼び出しの outcome <> 'ok'、または その呼び出しの直後のすき間の中断(turn_interrupts)。
  比べは同じ人の中(N=1 の枠と N=2-3 / 4-8 の枠の両方がある人だけ)。区間は人を単位の bootstrap 2,000 回・seed 0。
  補っていない人(user_inferred = false)だけ。

出力
  data/derived/parallel_budget_sens.csv

再現手順
  docker compose run --rm -T app python analyses/parallel/parallel_budget_sens.py(約 3 分)
  前提: analyses/parallel/parallel_oversight.py(parallel_calls.parquet)
"""
import json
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

print("== 読む ==", flush=True)
calls = pd.read_parquet(f"{OUT_DIR}/parallel_calls.parquet")
calls = calls[~calls.user_inferred].copy()
rp = con.sql("""select repo_id, repo_github_metadata m, repo_type_audience aud
                from 'data/swe-chat/repositories.parquet'""").df()
rp["star"] = rp.m.map(lambda x: (json.loads(x) or {}).get("stargazers_count") if isinstance(x, str) else None)
calls = calls.merge(rp[["repo_id", "star", "aud"]], on="repo_id", how="left")

# 止め(拒否 + 直後のすき間の中断)
calls = calls.sort_values(["session_id", "ts", "turn_number", "tool_call_id"]).reset_index(drop=True)
ti = con.sql("select session_id, ts from 'data/derived/turn_interrupts.parquet' where ts is not null").df()
base_i = calls.groupby("session_id").apply(lambda g: g.index[0], include_groups=False).to_dict()
cpos = {s: _ns(g.ts) for s, g in calls.groupby("session_id")}
hit = []
for s, g in ti.groupby("session_id"):
    arr = cpos.get(s)
    if arr is None:
        continue
    p = np.searchsorted(arr, _ns(g.ts), "left") - 1
    hit.extend((base_i[s] + p[p >= 0]).tolist())
calls["中断"] = 0
calls.loc[pd.Index(hit).unique(), "中断"] = 1
calls["止め"] = ((calls.outcome != "ok") | (calls.中断 == 1)).astype(int)
calls["slot"] = calls.ts.dt.floor("10min")

pr = con.sql("""select session_id, timestamp ts from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' and timestamp is not null
                  and content not like '[Request interrupted%' and content not like '<%'""").df()
smap = calls.groupby("session_id").agg(user_id=("user_id", "first"), star=("star", "first"), aud=("aud", "first"))
pr = pr.join(smap, on="session_id", how="inner")
pr["slot"] = pr.ts.dt.floor("10min")
print(f"  呼び出し {len(calls):,}・人 {calls.user_id.nunique()}・人の発話 {len(pr):,}", flush=True)


def est_ratio(g, lv):
    """N=1 と lv の両方がある人の中で、呼び出し 1 つあたりの量の比(N=1 を 1)と区間。"""
    d = g[g.Ncat.isin(["1", lv])].copy()
    d["g"] = (d.Ncat == lv).astype(int)
    a = d.groupby(["user_id", "g"])[["手数", "発話", "止め", "呼び出し"]].sum().reset_index()
    n1 = a[a.g == 1].set_index("user_id")
    n0 = a[a.g == 0].set_index("user_id")
    u = n1.index.intersection(n0.index)
    if len(u) < 5:
        return None
    # 枠ごとの率の平均(CCC5 で使っていた方)も並べて出す
    d2 = d.copy()
    for y in ("手数", "発話", "止め"):
        d2[y + "率"] = d2[y] / d2["呼び出し"]
    a2 = d2.groupby(["user_id", "g"]).agg(枠=("呼び出し", "size"),
                                          **{y: (y + "率", "mean") for y in ("手数", "発話", "止め")}).reset_index()
    m1 = a2[a2.g == 1].set_index("user_id")
    m0 = a2[a2.g == 0].set_index("user_id")
    ww2 = (m1.枠[u] * m0.枠[u] / (m1.枠[u] + m0.枠[u])).to_numpy()
    out = {}
    for y in ("手数", "発話", "止め"):
        w = (n1.呼び出し[u] * n0.呼び出し[u] / (n1.呼び出し[u] + n0.呼び出し[u])).to_numpy()
        p1 = (n1[y][u] / n1.呼び出し[u]).to_numpy()
        p0 = (n0[y][u] / n0.呼び出し[u]).to_numpy()

        def f(ww):
            b = float((ww * p0).sum() / ww.sum())
            return (float((ww * (p1 - p0)).sum() / ww.sum()), b)

        pt, base = f(w)
        bs = np.array([f(w * rng.multinomial(len(u), np.ones(len(u)) / len(u))) for _ in range(B)])
        se = bs[:, 0].std(ddof=1)
        a_1 = float((ww2 * m1[y][u]).sum() / ww2.sum())
        a_0 = float((ww2 * m0[y][u]).sum() / ww2.sum())
        out[y] = dict(比=1 + pt / base if base else np.nan,
                      比_枠ごとの率の平均=a_1 / a_0 if a_0 else np.nan,
                      差_permil=pt * 1000, lo95=np.percentile(bs[:, 0], 2.5) * 1000,
                      hi95=np.percentile(bs[:, 0], 97.5) * 1000,
                      もとの率_permil=base * 1000, MDE_permil=K_MDE * se * 1000)
    return len(u), out


rows = []
FIL = [("全部", lambda c: c.star.notna() | c.star.isna()),
       ("star >= 10", lambda c: c.star >= 10),
       ("star >= 100", lambda c: c.star >= 100),
       ("developer 向け", lambda c: c.aud == "developer")]
for lab, f in FIL:
    cc = calls[f(calls)]
    pp = pr[f(pr)]
    g = cc.groupby(["user_id", "slot"]).agg(N=("session_id", "nunique"), 呼び出し=("ts", "size"),
                                            止め=("止め", "sum")).reset_index()
    g = g.merge(pp.groupby(["user_id", "slot"]).size().rename("発話").reset_index(), on=["user_id", "slot"], how="left")
    g["発話"] = g.発話.fillna(0)
    g["手数"] = g.発話 + g.止め
    g["Ncat"] = pd.cut(g.N, [0, 1, 3, 8, 10 ** 9], labels=["1", "2-3", "4-8", "9+"])
    print(f"-- {lab}: 呼び出し {len(cc):,}・人 {cc.user_id.nunique()}・リポジトリ {cc.repo_id.nunique()}・枠 {len(g):,}", flush=True)
    for lv in ("2-3", "4-8"):
        r = est_ratio(g, lv)
        if r is None:
            print(f"   N={lv}: 両方ある人が 5 人未満。出さない", flush=True)
            continue
        npeople, o = r
        for y in ("手数", "発話", "止め"):
            rows.append(dict(絞り=lab, N=lv, 量=y, 人=npeople, **{k: round(v, 3) for k, v in o[y].items()}))
        print(f"   N={lv}({npeople} 人): 手数 {o['手数']['比']:.2f} 倍 [{o['手数']['lo95']:+.1f}, {o['手数']['hi95']:+.1f}‰] "
              f"/ 発話 {o['発話']['比']:.2f} / 止め {o['止め']['比']:.2f}"
              f"  (枠ごとの率の平均なら 手数 {o['手数']['比_枠ごとの率の平均']:.2f})", flush=True)
pd.DataFrame(rows).to_csv(f"{OUT_DIR}/parallel_budget_sens.csv", index=False)
print("== 終わり ==", flush=True)

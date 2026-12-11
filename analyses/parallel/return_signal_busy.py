"""[[人が戻ってくる合図]] × [[並べて走らせたときの見張り]]: 質問符の効き目(claims #66)は、人が忙しい(並行)ときほど強まるか。

背景
  claims #66: エージェントが質問符で終わる発言をすると、人は早く戻る(長さをそろえて比 1.38)。
  claims #51〜55(CCC5): 人が同時に別のセッションも見ている(並行)と、「どうやるか」を言う発話は薄まるが
  止めの密度は変わらない。この 2 つを掛け合わせる新しい問い: 人が忙しい(並行している)ときほど、受動的な
  報告(エラー・完了の知らせ)は届きにくくなり、直接の質問だけが届く割合が相対的に増える(質問符の効き目が
  強まる)のではないか。

何をしたか
  return_signal.py と同じ「待ち」の定義を複製し、lib/concurrency.py の for_points(CCC5 が使っているのと
  同じ道具)で、待ちの始まり(wait_ts)の時刻の並行度(直前 5 分に同じ人の別セッションの呼び出しがあるか)を
  付ける。parallel_calls.parquet(CCC5 が既に計算済み)を for_points の calls 引数にそのまま使い、二点走査は
  やり直さない。
  質問符の有無 × 並行の有無 の交互作用を、60 秒以内に返る率で見る(人×時間帯×位置×長さでそろえた比べを、
  並行・単独それぞれで別々に出し、効き目(質問符ありの比)が並行の方で大きいかを比べる)。

使ったデータ
  data/derived/parallel_calls.parquet(キャッシュ再利用)、data/swe-chat/conversations.parquet、
  data/derived/tool_calls_cond.parquet、lib/concurrency.py

出力
  data/derived/return_signal_busy_cmp.csv

再現手順
  docker compose run --rm -T app python analyses/parallel/return_signal_busy.py(5〜10 分)
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
import concurrency as cc  # noqa: E402

SEED, B, K_MDE = 0, 2000, 1.96 + 0.84
OUT_DIR = "data/derived"
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
con.sql("set threads=4")
OUT = []


def cmp(d, y, g, stratum, cluster, sec, name, ver, scale=100.0, unit="%"):
    """g=1 − g=0 の層の中の差(outcome_power.py / parallel_oversight.py の cmp を写した)。"""
    d = d[d[y].notna() & d[g].notna() & d[stratum].notna() & d[cluster].notna()].copy()
    if stratum == cluster:
        d["_s"] = d[stratum]
        stratum = "_s"
    d = d.sort_values([cluster, stratum, g])
    a = d.groupby([cluster, stratum, g])[y].agg(["size", "sum"]).reset_index()
    if a.empty:
        return None
    used0 = a.groupby(stratum)[g].transform("nunique") == 2
    if a.loc[used0 & (a[g].astype(int) == 1), "size"].sum() < 20 or \
       a.loc[used0 & (a[g].astype(int) == 0), "size"].sum() < 20:
        print(f"  [{sec}] {name} / {ver}: 件数が足りないので出さない", flush=True)
        return None
    ci = pd.factorize(a[cluster], sort=True)[0]
    si = pd.factorize(a[stratum], sort=True)[0]
    gi = a[g].astype(int).to_numpy() == 1
    nC, nS = ci.max() + 1, si.max() + 1
    n, s = a["size"].to_numpy(float), a["sum"].to_numpy(float)

    def est(wc):
        w = wc[ci]
        n1 = np.bincount(si[gi], (n * w)[gi], nS); s1 = np.bincount(si[gi], (s * w)[gi], nS)
        n0 = np.bincount(si[~gi], (n * w)[~gi], nS); s0 = np.bincount(si[~gi], (s * w)[~gi], nS)
        okk = (n1 > 0) & (n0 > 0)
        if not okk.any():
            return np.nan, np.nan
        ww = n1[okk] * n0[okk] / (n1[okk] + n0[okk])
        return (float((ww * (s1[okk] / n1[okk] - s0[okk] / n0[okk])).sum() / ww.sum()),
                float((ww * (s0[okk] / n0[okk])).sum() / ww.sum()))

    pt, base = est(np.ones(nC))
    if not np.isfinite(pt):
        return None
    bs = np.array([est(rng.multinomial(nC, np.ones(nC) / nC).astype(float)) for _ in range(B)])
    bd = bs[:, 0][~np.isnan(bs[:, 0])]
    se = bd.std(ddof=1)
    au = a[used0]
    row = dict(節=sec, 比べ=name, 版=ver, 尺度=unit,
               n_1=int(au[au[g].astype(int) == 1]["size"].sum()), k_1=int(au[au[g].astype(int) == 1]["sum"].sum()),
               n_0=int(au[au[g].astype(int) == 0]["size"].sum()), k_0=int(au[au[g].astype(int) == 0]["sum"].sum()),
               人=int(a.loc[used0, cluster].nunique()), 層=int(a.loc[used0, stratum].nunique()),
               もとの率=base * scale, 差=pt * scale,
               lo95=np.percentile(bd, 2.5) * scale, hi95=np.percentile(bd, 97.5) * scale,
               比=1 + pt / base if base > 0 else np.nan, SE=se * scale, MDE=K_MDE * se * scale,
               MDE相対=K_MDE * se / base if base > 0 else np.nan)
    OUT.append(row)
    print(f"  [{sec}] {name} / {ver}: もと {row['もとの率']:.2f}{unit} 差 {row['差']:+.2f} "
          f"[{row['lo95']:+.2f}, {row['hi95']:+.2f}] 比 {row['比']:.2f} MDE {row['MDE']:.2f}"
          f"({row['MDE相対'] * 100:.0f}%) n {row['k_1']}/{row['n_1']} 対 {row['k_0']}/{row['n_0']} 人 {row['人']}", flush=True)
    return row


# ---------------------------------------------------------------- 「待ち」を複製(return_signal.py と同じ)
ent = set(con.sql("select distinct session_id from 'data/derived/tool_calls_cond.parquet' where is_entireio").df().session_id)
pr = con.sql("""select session_id, turn_number t, timestamp ts,
                       row_number() over (partition by session_id order by timestamp, turn_number) rn
                from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' and timestamp is not null
                  and content not like '[Request interrupted%' and content not like '<%' """).df()
pr = pr[~pr.session_id.isin(ent) & (pr.rn > 1)]
ag = con.sql("""select session_id, timestamp ts, content from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and timestamp is not null and turn_type = 'assistant_response' """).df()
ag = ag[~ag.session_id.isin(ent)].sort_values("ts", kind="mergesort")
pr = pr.sort_values("ts", kind="mergesort")
lat = pd.merge_asof(pr, ag.rename(columns={"ts": "wait_ts"}), left_on="ts", right_on="wait_ts",
                     by="session_id", allow_exact_matches=False)
lat = lat[lat.wait_ts.notna()].copy()
lat["sec"] = (lat.ts - lat.wait_ts).dt.total_seconds()
lat = lat[(lat.sec > 0) & (lat.sec <= 6 * 3600)].copy()

tc = con.sql("select session_id, user_id, user_inferred from 'data/derived/tool_calls_cond.parquet' where not is_entireio").df().drop_duplicates("session_id")
lat = lat.merge(tc, on="session_id", how="inner")
lat["y60"] = (lat.sec <= 60).astype(int)
lat["hour"] = lat.wait_ts.dt.hour // 6
lat["pos"] = pd.cut(lat.rn, [0, 3, 10, 30, 10 ** 9], labels=["2-3", "4-10", "11-30", "31+"])
LN = lat[~lat.user_inferred.astype(bool)].copy()
LN["txt"] = LN.content.fillna("")
LN["len"] = LN.txt.str.len()
LN["len_bin"] = pd.qcut(LN.len, 5, labels=["最短", "短", "中", "長", "最長"], duplicates="drop")
LN["has_q"] = LN.txt.str.contains(r"\?", regex=True)
print(f"待ち(assistant_response の後、本体) {len(LN):,} 件・{LN.user_id.nunique()} 人", flush=True)

# ---------------------------------------------------------------- 並行度を付ける(for_points、parallel_calls.parquet 再利用)
calls = pd.read_parquet("data/derived/parallel_calls.parquet")[["user_id", "session_id", "ts"]]
LN["ts"] = LN["wait_ts"]  # 並行度は「待ちの始まり」の時刻で測る(CCC5 と同じ考え方)
LN = cc.for_points(LN, calls, windows=(5,), kinds=("back",))
LN["g_busy"] = (LN.conc_back_5 >= 1).astype(int)
print(f"並行(待ちの始まりの時点で別セッションが動いている) {LN.g_busy.mean() * 100:.1f}%", flush=True)

# ---------------------------------------------------------------- 質問符の効き目を、並行・単独それぞれで出す
for busy, lab in ((0, "単独"), (1, "並行")):
    sub = LN[LN.g_busy == busy].copy()
    sub["gq"] = sub.has_q.astype(int)
    cmp(sub, "y60", "gq", "user_id", "user_id", "BQ", f"質問符あり・y60({lab})", "同じ人の中")
    S2 = sub.copy(); S2["st"] = S2.user_id + "|" + S2.hour.astype(str) + "|" + S2.pos.astype(str) + "|" + S2.len_bin.astype(str)
    cmp(S2, "y60", "gq", "st", "user_id", "BQ", f"質問符あり・y60({lab})", "人×時間帯×位置×長さ")

pd.DataFrame(OUT).to_csv(f"{OUT_DIR}/return_signal_busy_cmp.csv", index=False)
print("done", flush=True)

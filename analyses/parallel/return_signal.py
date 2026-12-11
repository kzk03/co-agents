"""CCC7 の次の問い: 人が戻ってくる合図は何か ― エージェントの最後の発言の中身は、人が返す速さを変えるか。

背景
  CCC5((C) 返事の遅れ)は、並行していると返事が遅れることを示したが、「何があれば人が早く戻るか」は見ていない。
  並行していても早く戻ってくる場面があるなら、エージェントが何を示せば人の注意を引けるかの手がかりになる
  (人に残す判断を前もって決めておくだけでなく、「今すぐ見てほしい」をどう伝えるかという別の実務的な問い)。

何をしたか
  CCC5 の「待ち」の定義をそのまま複製する(parallel_oversight.py (C) 節と同じ): 待ち = 人の発話(user_prompt、
  '[Request interrupted' と '<' で始まる行を除く、セッション最初の発話を除く)。待ちの始まり = 同じセッションで
  その発話より前の、エージェントの最後の出来事(tool_result または assistant_response)の時刻(pd.merge_asof)。
  遅れ = 発話の時刻 − 待ちの始まりの時刻。0 より大きいものだけ、6 時間を超えるものは外す。
  待ちの始まりのイベントの種類(assistant_response か tool_result)と、assistant_response のときは本文から
  特徴(質問符がある・エラー/失敗の語がある・完了/成功の語がある・長さ)を取り、60 秒以内に返る割合(y60)を
  比べる。そろえるもの: 人 / 人×時間帯(6 時間区分)×位置(人の発話からの呼び出し数の区分)。

使ったデータ
  data/swe-chat/conversations.parquet、data/derived/tool_calls_cond.parquet

出力
  data/derived/return_signal_desc.csv   イベント種類・特徴ごとの記述
  data/derived/return_signal_cmp.csv    そろえた比べ(cmp の行)

再現手順
  docker compose run --rm -T app python analyses/parallel/return_signal.py(5〜10 分)
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")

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


# ---------------------------------------------------------------- 「待ち」を複製(parallel_oversight.py (C) と同じ)
ent = set(con.sql("select distinct session_id from 'data/derived/tool_calls_cond.parquet' where is_entireio").df().session_id)
pr = con.sql("""select session_id, turn_number t, timestamp ts,
                       row_number() over (partition by session_id order by timestamp, turn_number) rn
                from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' and timestamp is not null
                  and content not like '[Request interrupted%' and content not like '<%' """).df()
pr = pr[~pr.session_id.isin(ent) & (pr.rn > 1)]
ag = con.sql("""select session_id, timestamp ts, turn_type, content
                from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and timestamp is not null
                  and turn_type in ('tool_result', 'assistant_response')""").df()
ag = ag[~ag.session_id.isin(ent)].sort_values("ts", kind="mergesort")
pr = pr.sort_values("ts", kind="mergesort")
lat = pd.merge_asof(pr, ag.rename(columns={"ts": "wait_ts"}), left_on="ts", right_on="wait_ts",
                     by="session_id", allow_exact_matches=False)
lat = lat[lat.wait_ts.notna()].copy()
lat["sec"] = (lat.ts - lat.wait_ts).dt.total_seconds()
lat = lat[lat.sec > 0]
long = lat.sec > 6 * 3600
print(f"待ち {len(lat):,}(6 時間超 {int(long.sum()):,} = {long.mean() * 100:.1f}% は本体から外す)", flush=True)
lat = lat[~long].copy()

tc = con.sql("""select session_id, user_id, user_inferred from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio""").df().drop_duplicates("session_id")
lat = lat.merge(tc, on="session_id", how="inner")
lat["y60"] = (lat.sec <= 60).astype(int)
lat["y300"] = (lat.sec <= 300).astype(int)
lat["hour"] = lat.wait_ts.dt.hour // 6
lat["pos"] = pd.cut(lat.rn, [0, 3, 10, 30, 10 ** 9], labels=["2-3", "4-10", "11-30", "31+"])
LN = lat[~lat.user_inferred.astype(bool)].copy()
print(f"本体 {len(LN):,} 件・{LN.user_id.nunique()} 人", flush=True)

# ---------------------------------------------------------------- イベント種類ごとの記述
desc = LN.groupby("turn_type").agg(件数=("sec", "size"), 中央値秒=("sec", "median"), y60率=("y60", "mean"))
desc.to_csv(f"{OUT_DIR}/return_signal_desc.csv")
print(desc.to_string(), flush=True)

print("\n== イベント種類(assistant_response 対 tool_result)==", flush=True)
LN["g_type"] = (LN.turn_type == "assistant_response").astype(int)
for y in ("y60", "y300"):
    cmp(LN, y, "g_type", "user_id", "user_id", "R", f"応答種類・{y}", "同じ人の中")
    L2 = LN.copy(); L2["st"] = L2.user_id + "|" + L2.hour.astype(str) + "|" + L2.pos.astype(str)
    cmp(L2, y, "g_type", "st", "user_id", "R", f"応答種類・{y}", "人×時間帯×位置")

# ---------------------------------------------------------------- assistant_response の本文の特徴
AR = LN[LN.turn_type == "assistant_response"].copy()
AR["txt"] = AR.content.fillna("")
AR["has_q"] = AR.txt.str.contains(r"\?", regex=True)
AR["has_err"] = AR.txt.str.contains(r"(?i)\berror\b|\bfailed\b|\bfailure\b|\bexception\b")
AR["has_done"] = AR.txt.str.contains(r"(?i)\bdone\b|\bcomplete(d)?\b|\bfinished\b|✅|\bsuccess")
AR["len"] = AR.txt.str.len()
AR["long_msg"] = (AR.len >= AR.len.median()).astype(int)
print(f"\nassistant_response の待ち {len(AR):,} 件・{AR.user_id.nunique()} 人", flush=True)
print(f"  質問符あり {AR.has_q.mean() * 100:.1f}%、エラー語あり {AR.has_err.mean() * 100:.1f}%、完了語あり {AR.has_done.mean() * 100:.1f}%", flush=True)

print("\n== 本文の特徴ごとの比べ(assistant_response の待ちだけ)==", flush=True)
AR["len_bin"] = pd.qcut(AR.len, 5, labels=["最短", "短", "中", "長", "最長"], duplicates="drop")
for feat in ("has_q", "has_err", "has_done", "long_msg"):
    for y in ("y60", "y300"):
        cmp(AR, y, feat, "user_id", "user_id", "R", f"{feat}・{y}", "同じ人の中")
        A2 = AR.copy(); A2["st"] = A2.user_id + "|" + A2.hour.astype(str) + "|" + A2.pos.astype(str)
        cmp(A2, y, feat, "st", "user_id", "R", f"{feat}・{y}", "人×時間帯×位置")
        if feat != "long_msg":
            A3 = AR.copy(); A3["st"] = A3.user_id + "|" + A3.hour.astype(str) + "|" + A3.pos.astype(str) + "|" + A3.len_bin.astype(str)
            cmp(A3, y, feat, "st", "user_id", "R", f"{feat}・{y}", "人×時間帯×位置×長さ")

pd.DataFrame(OUT).to_csv(f"{OUT_DIR}/return_signal_cmp.csv", index=False)
print("done", flush=True)

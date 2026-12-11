"""CCC8: 並べて走らせると、人は自分で手を動かすようになるか。CCC5〜CCC7 の続き。

問い
  CCC5 で、並べて走らせると「どうやるか」を言う発話が 0.61〜0.48 倍に落ちると分かった。
  この研究のもう 1 本の軸は「誰がやるか」(人は commit・push・merge を自分でやる形で判断を持つ)。
  手が回らなくなったとき、人は
    (a) 自分で手を動かす方へ寄る(自分で書く・自分で commit する)のか
    (b) 任せる方へ寄る(書くのも commit もエージェントに渡す)のか
  を見る。

何を見るか(セッションを単位、同じ人の中)
  人が書いた行の割合 = (human_added + human_modified) / (それ + agent_lines)
    sessions.parquet の欄。M5(analyses/humanmd/human_lines_within.py)と同じ作り方を写した。
  人が自分で commit した = self_commit_from_log.parquet の log_human(ログに人の ! git commit がある)
  人の発話 1 回あたりの文字数(方向づけが短くなるか)
  人の発話 1 回あたりの呼び出し数(どれだけ任せたか)
  並行の印: セッションの呼び出しのうち並行(直前 5 分に同じ人の別セッションの呼び出しがある)の割合が
    0.5 以上を「並べている」、0 を「単独」。あいだは使わない(CCC6 (O) と同じ分け方)。
  そろえるもの: 人 / 人 × セッションの長さ(呼び出し数の 3 分位)。

使ったデータ
  data/derived/parallel_calls.parquet(CCC5 (A))、data/swe-chat/sessions.parquet(human_added・human_modified・agent_lines)、
  data/derived/self_commit_from_log.parquet、data/swe-chat/conversations.parquet(人の発話)

出力
  data/derived/parallel_whodoes.csv       比べ
  data/derived/parallel_whodoes_table.csv 素の内訳

再現手順
  docker compose run --rm -T app python analyses/parallel/parallel_whodoes.py(約 2 分)
  前提: analyses/parallel/parallel_oversight.py(parallel_calls.parquet)、self_commit.py
"""
import os
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")

SEED, B, K_MDE, W = 0, 2000, 1.96 + 0.84, 5
OUT_DIR = os.environ.get("CCC5_OUT", "data/derived")
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
OUT = []


def cmp(d, y, g, stratum, cluster, sec, name, ver, scale=100.0, unit="%"):
    """g=1 − g=0 の層の中の差(outcome_power.py の cmp を写した)。"""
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


print("== 読み込み ==", flush=True)
calls = pd.read_parquet(f"{OUT_DIR}/parallel_calls.parquet",
                        columns=["session_id", "user_id", "user_inferred", f"conc_back_{W}"])
calls = calls[~calls.user_inferred]
ses = calls.groupby("session_id").agg(user_id=("user_id", "first"), 呼び出し=("user_id", "size"),
                                      並行率=(f"conc_back_{W}", lambda s: (s >= 1).mean())).reset_index()
ses = ses[ses.呼び出し >= 30].copy()
sm = con.sql("""select session_id, human_added, human_modified, agent_lines
                from 'data/swe-chat/sessions.parquet' where agent = 'Claude Code'""").df()
ses = ses.merge(sm, on="session_id", how="left", validate="one_to_one")
ses["人の行"] = ses.human_added.fillna(0) + ses.human_modified.fillna(0)
ses["全部の行"] = ses.人の行 + ses.agent_lines.fillna(0)
sc = pd.read_parquet("data/derived/self_commit_from_log.parquet", columns=["session_id", "evaluable", "log_human"])
ses = ses.merge(sc, on="session_id", how="left", validate="one_to_one")
pr = con.sql("""select session_id, count(*) 発話数, sum(char_count) 文字数
                from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' and timestamp is not null
                  and content not like '[Request interrupted%' and content not like '<%'
                group by 1""").df()
ses = ses.merge(pr, on="session_id", how="left", validate="one_to_one")
ses["gg"] = np.where(ses.並行率 >= 0.5, 1, np.where(ses.並行率 == 0, 0, np.nan))
ses["len3"] = pd.qcut(ses.呼び出し, 3, labels=["短い", "中", "長い"])
print(f"  セッション {len(ses):,}・{ses.user_id.nunique()} 人(並べている {int((ses.gg == 1).sum())}・"
      f"単独 {int((ses.gg == 0).sum())})", flush=True)

d = ses.dropna(subset=["gg"]).copy()
d["人の行の割合"] = np.where(d.全部の行 > 0, d.人の行 / d.全部の行, np.nan)
d["自分で commit"] = np.where(d.evaluable.fillna(False), d.log_human.fillna(False).astype(float), np.nan)
d["発話あたりの文字数"] = np.where(d.発話数.fillna(0) > 0, d.文字数 / d.発話数, np.nan)
d["発話あたりの呼び出し"] = np.where(d.発話数.fillna(0) > 0, d.呼び出し / d.発話数, np.nan)
tab = d.groupby("gg")[["人の行の割合", "自分で commit", "発話あたりの文字数", "発話あたりの呼び出し"]].mean().T
tab.columns = ["単独", "並べている"]
print(tab.round(4).to_string(), flush=True)
tab.round(4).to_csv(f"{OUT_DIR}/parallel_whodoes_table.csv")

print("== 比べ ==", flush=True)
for y, sc_, u in (("人の行の割合", 100, "%"), ("自分で commit", 100, "%"),
                  ("発話あたりの文字数", 1, "字"), ("発話あたりの呼び出し", 1, "回")):
    cmp(d, y, "gg", "user_id", "user_id", "T", f"誰がやるか・{y}", "同じ人の中", sc_, u)
    d2 = d.copy()
    d2["st"] = d2.user_id + "|" + d2.len3.astype(str)
    cmp(d2, y, "gg", "st", "user_id", "T", f"誰がやるか・{y}", "人×長さ", sc_, u)
pd.DataFrame(OUT).to_csv(f"{OUT_DIR}/parallel_whodoes.csv", index=False)
print("== 終わり ==", flush=True)

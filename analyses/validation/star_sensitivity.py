"""2026-12-09-h: 対象リポジトリの代表性の感度分析 ― star・repo_type_audience で層を分けても CCC5 の主張は崩れないか。

背景
  ユーザーが 2 回にわたり懸念を示した: 「個人開発で自分の意思もなくやってないか」(2026-12-09)。
  data_compare.md で確かめた通り、SWE-chat 707 リポジトリは star 0 が 55.2%、10 以上は 15.4% しかない。
  この分析では、母集団を絞らずに「層を分けても結果の向き・大きさが保たれるか」を dose-response(star 0 / 1-9 / 10+)
  と repo_type_audience(developer / 非 developer)の 2 つの軸で確かめる(TODO 2026-12-09-h)。
  対象は CCC5(analyses/parallel/parallel_oversight.py)の (E) 止める率: 「並行して走らせても、人×深さ×行為×モードで
  そろえると止める率(拒否・中断)は薄まらない(差 ≈ 0)」という主張。これは「並行は危なさを増やさない」という
  本研究の読みの柱の一つなので、個人開発のノイズで出ているだけでないかを確かめる価値が高い。
  WWW4(ハザード模型の層別再実行)は 80〜105 分かかり、感度分析のために星の数だけ回すと機械への負荷が大きいので、
  今回は見送り TODO に残す(機械の load average が 58 で他ユーザーのジョブが重かったため)。

何をしたか
  CCC5 が既に計算済みの data/derived/parallel_calls.parquet(呼び出し × 並行度、repo_id 列あり、二点走査は再計算しない)
  と data/derived/turn_interrupts.parquet を使い、CCC5 の (E) 節の stop/reject/interrupted_after の作り方をそのまま
  複製する(calls のソート → idx → 二点探索で直後の中断を当てる → stop = reject または interrupted_after)。
  そこに data/swe-chat/repositories.parquet の star(repo_github_metadata の stargazers_count)と repo_type_audience
  を repo_id で結合し、2 つの軸で層ごとに CCC5 と同じ cmp(人×深さ×行為×モードでそろえた差、人を単位の bootstrap
  2000・seed 0)を回す:
    (1) star_tier: "0" / "1-9" / "10+"(dose-response の 3 段)
    (2) audience: "developer" / "non-developer"(enduser・researchers・education をまとめる)
  比べ方は outcome_power.py の cmp(CCC5 がすでに写したもの)をそのまま再利用(コピー、既存スクリプトは直さない)。

使ったデータ
  data/derived/parallel_calls.parquet、data/derived/turn_interrupts.parquet、data/swe-chat/repositories.parquet

出力
  data/derived/star_sensitivity.csv   層 × 比べ の差・比・MDE(cmp の行そのまま)
  data/derived/star_sensitivity_desc.csv  層ごとの人数・呼び出し数・並行の割合(記述)

再現手順
  docker compose run --rm -T app python analyses/validation/star_sensitivity.py(数分、二点走査は既存の parquet を再利用するため軽い)
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from concurrency import _ns  # noqa: E402

SEED = 0
B = 2000
K_MDE = 1.96 + 0.84
W = 5
OUT_DIR = "data/derived"
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
con.sql("set threads=4")

OUT = []


def cmp(d, y, g, stratum, cluster, sec, name, ver, scale=1000.0, unit="‰"):
    """g=1 − g=0 の層の中の差(outcome_power.py / parallel_oversight.py の cmp を写した)。"""
    d = d[d[y].notna() & d[g].notna() & d[stratum].notna() & d[cluster].notna()].copy()
    if stratum == cluster:
        d["_s"] = d[stratum]
        stratum = "_s"
    d = d.sort_values([cluster, stratum, g])
    a = d.groupby([cluster, stratum, g])[y].agg(["size", "sum"]).reset_index()
    if a.empty:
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
        p1, p0 = s1[okk] / n1[okk], s0[okk] / n0[okk]
        return float((ww * (p1 - p0)).sum() / ww.sum()), float((ww * p0).sum() / ww.sum())

    used0 = a.groupby(stratum)[g].transform("nunique") == 2
    if a.loc[used0 & (a[g].astype(int) == 1), "size"].sum() < 20 or \
       a.loc[used0 & (a[g].astype(int) == 0), "size"].sum() < 20:
        print(f"  [{sec}] {name} / {ver}: 件数が足りないので出さない", flush=True)
        return None
    pt, base = est(np.ones(nC))
    if not np.isfinite(pt):
        return None
    bs = np.array([est(rng.multinomial(nC, np.ones(nC) / nC).astype(float)) for _ in range(B)])
    bd, bb = bs[:, 0], bs[:, 1]
    keep = ~np.isnan(bd)
    bd, bb = bd[keep], bb[keep]
    se = bd.std(ddof=1)
    used = a.groupby(stratum)[g].transform("nunique") == 2
    au = a[used]
    row = dict(節=sec, 比べ=name, 版=ver, 尺度=unit,
               n_1=int(au[au[g].astype(int) == 1]["size"].sum()), k_1=int(au[au[g].astype(int) == 1]["sum"].sum()),
               n_0=int(au[au[g].astype(int) == 0]["size"].sum()), k_0=int(au[au[g].astype(int) == 0]["sum"].sum()),
               人=int(a.loc[used, cluster].nunique()), 層=int(a.loc[used, stratum].nunique()),
               もとの率=base * scale, 差=pt * scale,
               lo95=np.percentile(bd, 2.5) * scale, hi95=np.percentile(bd, 97.5) * scale,
               比=1 + pt / base if base > 0 else np.nan,
               SE=se * scale, MDE=K_MDE * se * scale,
               MDE相対=K_MDE * se / base if base > 0 else np.nan)
    OUT.append(row)
    print(f"  [{sec}] {name} / {ver}: もと {row['もとの率']:.2f}{unit} 差 {row['差']:+.2f} "
          f"[{row['lo95']:+.2f}, {row['hi95']:+.2f}] 比 {row['比']:.2f} MDE {row['MDE']:.2f}"
          f"({row['MDE相対'] * 100:.0f}%) n {row['k_1']}/{row['n_1']} 対 {row['k_0']}/{row['n_0']} 人 {row['人']}", flush=True)
    return row


# ---------------------------------------------------------------- repo の star・audience(repositories.parquet)
repo = con.sql("""
    select repo_id, json_extract(repo_github_metadata, '$.stargazers_count')::int stars, repo_type_audience
    from 'data/swe-chat/repositories.parquet'
""").df()
repo["star_tier"] = pd.cut(repo.stars.fillna(-1), [-2, -1, 0, 9, 10 ** 9], labels=["na", "0", "1-9", "10+"])
repo["audience2"] = pd.Series(np.where(repo.repo_type_audience == "developer", "developer", "non-developer"),
                               index=repo.index, dtype="object")
repo.loc[repo.repo_type_audience.isna(), "audience2"] = None

# ---------------------------------------------------------------- calls(CCC5 の (E) 節をそのまま複製、二点走査は再利用)
calls = pd.read_parquet("data/derived/parallel_calls.parquet")
calls = calls.sort_values(["session_id", "ts", "turn_number", "tool_call_id"]).reset_index(drop=True)
calls["idx"] = calls.groupby("session_id").cumcount()
ti = con.sql("""select session_id, ts from 'data/derived/turn_interrupts.parquet' where ts is not null""").df()
cpos = {s: _ns(g.ts) for s, g in calls.groupby("session_id")}
cbase = calls.groupby("session_id").apply(lambda g: g.index[0], include_groups=False).to_dict()
calls["interrupted_after"] = 0
hit = []
for s, g in ti.groupby("session_id"):
    arr = cpos.get(s)
    if arr is None:
        continue
    p = np.searchsorted(arr, _ns(g.ts), "left") - 1
    p = p[p >= 0]
    hit.extend((cbase[s] + p).tolist())
calls.loc[pd.Index(hit).unique(), "interrupted_after"] = 1
calls["reject"] = (calls.outcome != "ok").astype(int)
calls["stop"] = ((calls.reject == 1) | (calls.interrupted_after == 1)).astype(int)
calls["dep"] = pd.cut(calls.depth_n.fillna(-1), [-2, 1, 5, 30, 10 ** 9], labels=["0-1", "2-5", "6-30", "31+"])
calls["g"] = (calls[f"conc_back_{W}"] >= 1).astype(int)
calls = calls.merge(repo[["repo_id", "star_tier", "audience2"]], on="repo_id", how="left")
CN = calls[~calls.user_inferred].copy()

print("== 層ごとの記述 ==", flush=True)
DESC = []
for col, vals in (("star_tier", ["0", "1-9", "10+"]), ("audience2", ["developer", "non-developer"])):
    for v in vals:
        sub = CN[CN[col] == v]
        if sub.empty:
            continue
        d = dict(軸=col, 層=v, 呼び出し=len(sub), 人=sub.user_id.nunique(), リポジトリ=sub.repo_id.nunique(),
                 並行の割合=float(sub.g.mean()) * 100)
        DESC.append(d)
        print(f"  {col}={v}: 呼び出し {d['呼び出し']} 人 {d['人']} リポジトリ {d['リポジトリ']} 並行 {d['並行の割合']:.1f}%", flush=True)
pd.DataFrame(DESC).to_csv(f"{OUT_DIR}/star_sensitivity_desc.csv", index=False)

print("== 層ごとの止める率(人×深さ×行為×モードでそろえた、CCC5 の (E) と同じ作り)==", flush=True)
for col, vals in (("star_tier", ["0", "1-9", "10+"]), ("audience2", ["developer", "non-developer"])):
    for v in vals:
        sub = CN[CN[col] == v].copy()
        if sub.empty:
            continue
        sub["st"] = sub.user_id + "|" + sub.dep.astype(str) + "|" + sub.action_c.astype(str) + "|" + sub.perm_mode.astype(str)
        for y in ("stop", "reject", "interrupted_after"):
            cmp(sub, y, "g", "st", "user_id", "E'", f"止める率・{y}", f"{col}={v}")

pd.DataFrame(OUT).to_csv(f"{OUT_DIR}/star_sensitivity.csv", index=False)
print("done", flush=True)

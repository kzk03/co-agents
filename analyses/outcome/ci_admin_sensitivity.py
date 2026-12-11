"""2026-12-10: claims #81・82・83(本物の GitHub CI 結果を使った確かめ)で残っていた次の問い
「pr-title-checker・Dependabot のような administrative なチェックを除いた、もう一段厳しい版で再確認する」に答える。

背景
  [[正の対照を本物の CI 結果で確かめ直す]](claim 81)の check-run の名前を読む過程で、コードの良し悪しとは
  関係の薄いチェック(pr-title-checker・Dependabot・Changelog Guard)が「failure」に混ざっていると分かった。
  claims #81・82・83 すべてが同じ FAIL_CONCL=={'failure'} の定義を使っているので、これらを除いた版で感度を
  確かめ直す。

何をしたか
  data/raw/github_checks/ に既にキャッシュされている check-run を読み直し(**新しい API 呼び出しは無し**)、
  check run の name が ADMIN_PAT(pr-title-checker・dependabot・changelog guard、大文字小文字を無視)に当たる
  ものを除いた「CI 失敗」を定義し直した。claims #81・82・83 それぞれの主要な比べ(claim 81: リポジトリで
  そろえた版、claim 82: 素・リポジトリでそろえた版、claim 83: 素・リポジトリでそろえた版)を同じ cmp で出し直し、
  administrative 版と比べた。

使ったデータ
  data/derived/ci_posctrl_cmp.csv・ci_oversight_cmp.csv・ci_screen_mode_cmp.csv(キャッシュ再利用)、
  data/raw/github_checks/*.json(キャッシュ再利用、新しい GitHub API 呼び出しは無し)

出力
  data/derived/ci_admin_sensitivity_cmp.csv

再現手順
  docker compose run --rm -T app python analyses/outcome/ci_admin_sensitivity.py(数分)
"""
import json
import re

import numpy as np
import pandas as pd

SEED, B, K_MDE = 0, 2000, 1.96 + 0.84
rng = np.random.default_rng(SEED)
OUT = []

ADMIN_PAT = re.compile(r"pr-title-checker|dependabot|changelog guard", re.IGNORECASE)


def fname(repo, sha):
    return f"data/raw/github_checks/{repo.replace('/', '__')}__{sha}.json"


def ci_fail_strict(repo, sha):
    """administrative なチェックを除いた failure 判定。キャッシュを読むだけ(新しい取得は無し)。"""
    try:
        with open(fname(repo, sha), encoding="utf-8") as f:
            runs = json.load(f)
    except FileNotFoundError:
        return None
    if not runs:
        return None
    return any(x.get("conclusion") == "failure" and not ADMIN_PAT.search(x.get("name") or "") for x in runs)


def cmp(d, y, g, stratum, cluster, name):
    d = d[d[y].notna() & d[g].notna() & d[stratum].notna() & d[cluster].notna()].copy()
    d = d.sort_values([cluster, stratum, g])
    a = d.groupby([cluster, stratum, g])[y].agg(["size", "sum"]).reset_index()
    if a.empty:
        print(f"  {name}: 件数が足りないので出さない", flush=True)
        return None
    used0 = a.groupby(stratum)[g].transform("nunique") == 2
    if a.loc[used0 & (a[g].astype(int) == 1), "size"].sum() < 10 or \
       a.loc[used0 & (a[g].astype(int) == 0), "size"].sum() < 10:
        print(f"  {name}: 件数が足りないので出さない", flush=True)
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
        print(f"  {name}: 層が足りないので出さない", flush=True)
        return None
    bs = np.array([est(rng.multinomial(nC, np.ones(nC) / nC).astype(float)) for _ in range(B)])
    bd = bs[:, 0][~np.isnan(bs[:, 0])]
    se = bd.std(ddof=1)
    au = a[used0]
    row = dict(比べ=name, n_1=int(au[au[g].astype(int) == 1]["size"].sum()), n_0=int(au[au[g].astype(int) == 0]["size"].sum()),
               人=int(a.loc[used0, cluster].nunique()), 層=int(a.loc[used0, stratum].nunique()),
               もとの率=base * 100, 差=pt * 100, lo95=np.percentile(bd, 2.5) * 100, hi95=np.percentile(bd, 97.5) * 100,
               比=1 + pt / base if base > 0 else np.nan, SE=se * 100, MDE=K_MDE * se * 100)
    OUT.append(row)
    print(f"  {name}: もと {row['もとの率']:.2f}% 差 {row['差']:+.2f} [{row['lo95']:+.2f}, {row['hi95']:+.2f}] "
          f"比 {row['比']:.2f} MDE {row['MDE']:.2f} n {row['n_1']}/{row['n_0']} 人 {row['人']} 層 {row['層']}", flush=True)
    return row


print("=== claim 81: tested_fail、リポジトリでそろえる(administrative 除く) ===", flush=True)
r81 = pd.read_csv("data/derived/ci_posctrl_cmp.csv")
r81 = r81[r81.n_checks > 0].copy()
r81["ci_fail_strict"] = [ci_fail_strict(r.repo_id, r.sha) for r in r81.itertuples()]
r81["g"] = r81.tested_fail.astype(int)
cmp(r81, "ci_fail_strict", "g", "repo_id", "user_id", "81: tested_fail(リポジトリでそろえる、admin除く)")

print("\n=== claim 82: had_veto、素・リポジトリでそろえる(administrative 除く) ===", flush=True)
r82 = pd.read_csv("data/derived/ci_oversight_cmp.csv")
r82 = r82[r82.n_checks > 0].copy()
r82["ci_fail_strict"] = [ci_fail_strict(r.repo_id, r.sha) for r in r82.itertuples()]
r82["g"] = r82.had_veto.astype(int)
r82["st_all"] = "全体"
cmp(r82, "ci_fail_strict", "g", "st_all", "user_id", "82: had_veto(素、admin除く)")
cmp(r82, "ci_fail_strict", "g", "repo_id", "user_id", "82: had_veto(リポジトリでそろえる、admin除く)")

print("\n=== claim 83: screen 対 auto、素・リポジトリでそろえる(administrative 除く) ===", flush=True)
r83 = pd.read_csv("data/derived/ci_screen_mode_cmp.csv")
r83 = r83[r83.n_checks > 0].copy()
r83["ci_fail_strict"] = [ci_fail_strict(r.repo_id, r.sha) for r in r83.itertuples()]
r83["g"] = (r83.grp == "screen").astype(int)
r83["st_all"] = "全体"
cmp(r83, "ci_fail_strict", "g", "st_all", "user_id", "83: screen対auto(素、admin除く)")
cmp(r83, "ci_fail_strict", "g", "repo_id", "user_id", "83: screen対auto(リポジトリでそろえる、admin除く)")

pd.DataFrame(OUT).to_csv("data/derived/ci_admin_sensitivity_cmp.csv", index=False)
print("\ndone", flush=True)

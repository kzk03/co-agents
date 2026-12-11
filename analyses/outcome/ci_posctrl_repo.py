"""2026-12-10: 主張 81(逆向きの差)が、リポジトリの選ばれ方(CI の厳しさの違い)で説明できないかを確かめる。

背景
  [[正の対照を本物の CI 結果で確かめ直す]](主張 81)は、直前のテストが失敗していた commit の方が、実際の CI 失敗率が
  低いという逆向きの結果を示した。commit の大きさでは説明できないと分かった(追記)。もう 1 つの疑わしい交絡:
  「CI が厳しい(何でもよく落ちる)リポジトリと緩いリポジトリがあり、たまたまどちらかの群に偏って入っただけ」
  というリポジトリの選ばれ方。同じリポジトリの中(同じ CI の厳しさの中)でも同じ向きの差が残るかを確かめる。

何をしたか
  ci_posctrl.py がすでに取得した本物の CI 結果(data/derived/ci_posctrl_cmp.csv)を再利用し(新しい API 呼び出しは
  無し)、CI が付いている commit をリポジトリでそろえて比べ直した(人を単位の bootstrap 2000・seed 0、層 = repo_id)。
  両方の群(失敗群・通過群)を持つリポジトリは 30/98(CI の付いた commit がある 98 リポジトリ中)。

使ったデータ
  data/derived/ci_posctrl_cmp.csv(キャッシュ再利用、新しい GitHub API 呼び出しは無し)

出力
  data/derived/ci_posctrl_repo_cmp.csv

再現手順
  docker compose run --rm -T app python analyses/outcome/ci_posctrl_repo.py(数分)
"""
import numpy as np
import pandas as pd

SEED, B, K_MDE = 0, 2000, 1.96 + 0.84
rng = np.random.default_rng(SEED)
OUT = []


def cmp(d, y, g, stratum, cluster, name, scale=100.0, unit="%"):
    """既存の cmp 系をそのまま写した(ci_posctrl_size.py と同じ)。"""
    d = d[d[y].notna() & d[g].notna() & d[stratum].notna() & d[cluster].notna()].copy()
    d = d.sort_values([cluster, stratum, g])
    a = d.groupby([cluster, stratum, g])[y].agg(["size", "sum"]).reset_index()
    if a.empty:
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
               もとの率=base * scale, 差=pt * scale, lo95=np.percentile(bd, 2.5) * scale, hi95=np.percentile(bd, 97.5) * scale,
               比=1 + pt / base if base > 0 else np.nan, SE=se * scale, MDE=K_MDE * se * scale)
    OUT.append(row)
    print(f"  {name}: もと {row['もとの率']:.2f}{unit} 差 {row['差']:+.2f} [{row['lo95']:+.2f}, {row['hi95']:+.2f}] "
          f"比 {row['比']:.2f} MDE {row['MDE']:.2f} 人 {row['人']} 層(リポジトリ) {row['層']}", flush=True)
    return row


res = pd.read_csv("data/derived/ci_posctrl_cmp.csv")
d = res[res.n_checks > 0].copy()
d["g"] = d.tested_fail.astype(int)
print(f"CI が付いている commit {len(d):,}・リポジトリ {d.repo_id.nunique()}", flush=True)
both = d.groupby("repo_id").tested_fail.nunique()
print(f"両方の群を持つリポジトリ {int((both == 2).sum())}", flush=True)

print("\n=== リポジトリでそろえた CI 失敗率(失敗群 対 通過群) ===", flush=True)
cmp(d, "ci_fail__failureのみ", "g", "repo_id", "user_id", "failureのみ・リポジトリでそろえる")
cmp(d, "ci_fail__広い版(timed_out・cancelled・action_required を含む)", "g", "repo_id", "user_id", "広い版・リポジトリでそろえる")

pd.DataFrame(OUT).to_csv("data/derived/ci_posctrl_repo_cmp.csv", index=False)
print("done", flush=True)

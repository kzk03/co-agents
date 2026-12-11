"""Q2「merge されない PR を入れた merge とレビューの時間」の次の問い: Bot のレビュー(CodeRabbit 等)が増えると、
人のレビュー・手戻りは減るか(置き換わるか)。

背景
  YYY4(`analyses/merge/pr_survival.py`)は、エージェントが作った PR の merge・レビューの時間を GitHub API で
  取得し、`pr_survival_prs.csv`(4,548 PR・254 リポジトリ)に n_bot_events(Bot のレビュー・コメントの回数)・
  n_hum_rev(作成者以外の人のレビュー回数)をすでに持っていた。元の次の問いは「Bot のレビューが増えたリポジトリ
  で人の止め・手戻りが減っているか」だったが、リポジトリをそろえられないクロスセクションの比べは交絡が強いので、
  ここでは**同じリポジトリの中で**、PR ごとに Bot のレビューの有無と人のレビューの有無を比べる形に強めた。

何をしたか
  既存の `pr_survival_prs.csv` を再利用する(GitHub API への新しい問い合わせは一切しない)。
  PR を単位に、Bot のレビュー・コメントがあった(n_bot_events > 0)PR と無かった PR で、人のレビューがあった
  (n_hum_rev > 0)割合・reopen された割合を、リポジトリを層にして比べる(cmp、人ではなくリポジトリを単位の
  bootstrap 2000・seed 0 に変える。作成者(creator)でも同じ比べを出す)。

使ったデータ
  data/derived/pr_survival_prs.csv(2026-12-08 取得済み、再取得なし)

出力
  data/derived/bot_review_subst_cmp.csv

再現手順
  docker compose run --rm -T app python analyses/validation/bot_review_subst.py(1 分未満)
"""
import numpy as np
import pandas as pd

SEED, B, K_MDE = 0, 2000, 1.96 + 0.84
rng = np.random.default_rng(SEED)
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
               クラスタ=int(a.loc[used0, cluster].nunique()), 層=int(a.loc[used0, stratum].nunique()),
               もとの率=base * scale, 差=pt * scale,
               lo95=np.percentile(bd, 2.5) * scale, hi95=np.percentile(bd, 97.5) * scale,
               比=1 + pt / base if base > 0 else np.nan, SE=se * scale, MDE=K_MDE * se * scale,
               MDE相対=K_MDE * se / base if base > 0 else np.nan)
    OUT.append(row)
    print(f"  [{sec}] {name} / {ver}: もと {row['もとの率']:.3f}{unit} 差 {row['差']:+.3f} "
          f"[{row['lo95']:+.3f}, {row['hi95']:+.3f}] 比 {row['比']:.2f} MDE {row['MDE']:.3f}"
          f"({row['MDE相対'] * 100:.0f}%) n {row['k_1']}/{row['n_1']} 対 {row['k_0']}/{row['n_0']} クラスタ {row['クラスタ']}", flush=True)
    return row


df = pd.read_csv("data/derived/pr_survival_prs.csv")
print(f"PR {len(df):,}・リポジトリ {df.repo.nunique()}", flush=True)
df["has_bot"] = (df.n_bot_events > 0).astype(int)
df["has_hum"] = (df.n_hum_rev > 0).astype(int)
print(f"Bot のレビューがある PR {df.has_bot.mean() * 100:.1f}%、人のレビューがある PR {df.has_hum.mean() * 100:.1f}%", flush=True)

both = df.groupby("repo").has_bot.apply(lambda x: x.any() and (~x.astype(bool)).any())
print(f"bot あり・なしの両方を持つリポジトリ {int(both.sum())} / {df.repo.nunique()}", flush=True)

print("\n== 人のレビューがあるか(同じリポジトリの中)==", flush=True)
cmp(df, "has_hum", "has_bot", "repo", "repo", "B", "Bot のレビューあり・人のレビュー", "同じリポジトリの中")

print("\n== reopen された割合(弱い手戻りの代理、同じリポジトリの中)==", flush=True)
cmp(df, "reopened", "has_bot", "repo", "repo", "B", "Bot のレビューあり・reopen", "同じリポジトリの中")

print("\n== 用量反応(Bot のイベント数、0 / 1 / 2-3 / 4+)==", flush=True)
df["dose"] = pd.cut(df.n_bot_events, [-1, 0, 1, 3, 10 ** 6], labels=["0", "1", "2-3", "4+"])
base_rate = df[df.dose == "0"].has_hum.mean()
for lv in ["1", "2-3", "4+"]:
    d = df[df.dose.isin(["0", lv])].copy()
    d["g"] = (d.dose == lv).astype(int)
    cmp(d, "has_hum", "g", "repo", "repo", "B", "用量反応・人のレビュー", f"{lv} 対 0")

pd.DataFrame(OUT).to_csv("data/derived/bot_review_subst_cmp.csv", index=False)
print("done", flush=True)

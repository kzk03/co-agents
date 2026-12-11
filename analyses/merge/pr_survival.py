"""YYY4(集計): エージェントが作った PR の merge・最初のレビューまでの時間を、merge されなかった PR も入れて見る。

やったこと
  1. PR の表: fetch_pr_timeline.py の対象(data/derived/pr_timeline_targets.csv)と取得結果(data/raw/github_pr/{owner}__{name}__{n}.json)。
     pulls が 200 のものだけ使う。作成 = API の created_at(UTC)。月 = 作成の月。観察の終わり = 取得の時刻 fetched_at。
  2. 結果:
     merge: 作成 → merged_at を事象、閉じて merge されない(closed_at)を競合、取得時に開いている を打ち切り。
       主の窓は 30 日(30 日を超えたものは 30 日で打ち切り。全月で追跡が 30 日以上あるので月の間で窓がそろう)。
     最初のレビュー/コメント(人): timeline の reviewed / commented / line-commented / commit-commented のうち、
       PR 作成者以外の人(Bot でない)のもので最も早いもの。閉じる(merge か close)を競合、開いているものは打ち切り。
       参考に「Bot を含む作成者以外」も同じ形で。
     merge した人: merged_by が PR 作成者と同じ(self)・Bot・ほかの人。
  3. 分け方: 1 人/複数人のリポジトリ(API: リポジトリのどれかの PR の timeline に作成者以外の人が出る、または作成者以外の人が merge)、
     大きさ(additions + deletions の 3 分位)、draft(いま draft か、ready_for_review / convert_to_draft のイベントがある)。
  4. 月ごとの累積発生率(Aalen–Johansen。merge・閉じ・人のレビュー)の 1 時間・1 日・7 日・30 日の値と、merge されない割合
     (30 日までに閉じた + 30 日で開いたまま)。
  5. 月の傾き: 原因別ハザードの Cox(statsmodels PHReg、ties = breslow)に月(連続)を入れ、リポジトリで層別(= リポジトリの中の比べ)。
     merge のハザード・閉じ(merge なし)のハザード・人の最初のレビューのハザード(複数人のリポジトリ)。区間はリポジトリを単位にした
     bootstrap(2000 回、seed 0。同じリポジトリが 2 回引かれたら別の層)の 2.5–97.5%。HR < 1 = 月が進むほど遅く・起こりにくい。
     あわせて「30 日以内に merge されない」の線形確率(リポジトリの平均を引いた月の傾き、同じ bootstrap)。
  6. 確かめ: SSS4(pr_merge_time_prs.csv、squash の時刻)と重なる PR で merged_at の差、ログの作成呼び出しの時刻と API の created_at の差。
     SSS4 の merge した側(agent_merged / human_merged)と merged_by が作成者かの対応。

使ったデータ
  data/derived/pr_timeline_targets.csv・data/raw/github_pr/*.json(fetch_pr_timeline.py)、data/derived/pr_merge_time_prs.csv(SSS4)。
  ネットワークには出ない。

出力
  data/derived/pr_survival_prs.csv(PR ごと)、_cif_by_month.csv、_cif_groups.csv、_trend.csv、_merger.csv、_validation.csv

再現手順(リポジトリ直下で。fetch_pr_timeline.py の後)
  docker compose run --rm -T app python analyses/merge/pr_survival.py   (約 2 時間。ほとんどが Cox の bootstrap。試しは -e B=20)

結果(2026-12-08 実行)
  - PR 4,548(254 リポジトリ。404 の 265 は除く)。複数人のリポジトリ 80(PR 3,169)、1 人 174(PR 1,379)。作成者が Bot 0。追跡の最短 95 日。
  - merge の累積発生率: 1 時間 69%・1 日 93%・7 日 96%・30 日 96.5%。30 日で閉じた(merge なし)2.7%、取得時に未 merge 3.3%(開いたまま 0.4%)。
    merge された PR の中央値 16 分。draft だった PR は 30 日で未 merge 12%、大きい PR は 1 時間以内 47%(小さい 87%)。
  - merge した人(merge 4,398): 作成者自身 98.7%、ほかの人 1.2%(54、すべて複数人のリポジトリ)、Bot 2。リポジトリ 1 票で全部 self 92%(241 中)。
  - 人の最初のレビュー/コメント(作成者以外・Bot でない)が閉じる前にある: 30 日で 3.5%(複数人のリポジトリ 5.0%)。Bot を含む作成者以外の反応は 50%。
  - 月の傾き(リポジトリで層別、β/月 [95%]): merge のハザード −0.037 [−0.063, +0.009](HR 6 か月 0.80、MDE 1.28)、
    閉じのハザード −0.11 [−0.38, +0.12]、30 日で未 merge(LPM)−0.0006 [−0.012, +0.004]、
    人の最初のレビュー(複数人)+0.089 [−0.25, +0.57](事象 158、MDE ×27)、Bot を含む反応 +0.13 [+0.035, +0.22](増えた)。
    1 人・複数人に分けても merge は −0.031・−0.037 で区間は 0 をまたぐ。
  - 確かめ: SSS4 の 1,577 のうち 1,532 が API にあり全部 merged、merged_at の差 |差| ≤ 1 分が 99.7%(中央 0 分)。
    作成時刻 API − ログの呼び出し の中央 2.6 秒、|差| ≤ 2 分 98%。SSS4 の agent_merged は 100%、human_merged は 98% が API で「作成者自身」。
    SSS4 で見えていた merge は API の merge の 14–72%(月で動く)。
  - 読み: merge されない PR を入れても、同じリポジトリの中で merge が遅くなる・merge されなくなる流れは区間の中で決められない
    (点推定は 6 か月で速さ ×0.8 とわずかに遅い向き)。merge されないのは約 3%。merge はほぼすべて作成者のアカウント(エージェントが
    gh で merge しても作成者のアカウント)で、作成者以外の人のレビューは 3.5% しかない。増えたのは Bot(レビュー Bot など)の反応だけ。
"""
import glob
import json
import os

import numpy as np
import pandas as pd
import statsmodels.api as sm
import warnings
from statsmodels.tools.sm_exceptions import ConvergenceWarning

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)
RAW = "data/raw/github_pr"
OUT = "data/derived/pr_survival"
B, SEED = int(os.environ.get("B", 2000)), 0
WIN_D = 30
GRID = {"1h": 1 / 24, "1d": 1.0, "7d": 7.0, "30d": 30.0}
REV_EV = {"reviewed", "commented", "line-commented", "commit-commented"}

# ---------- 1. PR の表 ----------
tg = pd.read_csv("data/derived/pr_timeline_targets.csv")
tg["t_use"] = pd.to_datetime(tg.t_use, utc=True, format="ISO8601")
rows, stat = [], []
for x in tg.itertuples():
    f = f"{RAW}/{x.repo.replace('/', '__')}__{x.n}.json"
    if not os.path.exists(f):
        stat.append("missing")
        continue
    r = json.load(open(f))
    stat.append(str(r["status_pull"]))
    if r["status_pull"] != 200 or not r["pull"]:
        continue
    p, tl = r["pull"], r["timeline"] or []
    ev = pd.DataFrame(tl, columns=["event", "t", "role", "state"]) if tl else pd.DataFrame(columns=["event", "t", "role", "state"])
    ev["t"] = pd.to_datetime(ev.t, utc=True, errors="coerce")
    rv = ev[ev.event.isin(REV_EV)]
    t_hum = rv[rv.role == "other"].t.min()
    t_any = rv[rv.role.isin(["other", "bot"])].t.min()
    t_rev_hum = ev[(ev.event == "reviewed") & (ev.role == "other")].t.min()
    rows.append(dict(
        repo=x.repo, n=x.n, creator=x.creator, t_use=x.t_use, fetched_at=r["fetched_at"],
        created_at=p["created_at"], merged_at=p["merged_at"], closed_at=p["closed_at"], state=p["state"],
        draft_now=bool(p.get("draft")), was_draft=bool(p.get("draft")) or ev.event.isin(["ready_for_review", "convert_to_draft"]).any(),
        additions=p.get("additions"), deletions=p.get("deletions"), changed_files=p.get("changed_files"),
        author_is_bot=p.get("author_is_bot"), merged_by_is_author=p.get("merged_by_is_author"), merged_by_is_bot=p.get("merged_by_is_bot"),
        n_other_humans=r["n_other_humans"] or 0, has_timeline=r["status_timeline"] == 200,
        t_hum=t_hum, t_any=t_any, t_rev_hum=t_rev_hum,
        n_bot_events=int((rv.role == "bot").sum()), n_hum_rev=int((rv.role == "other").sum()),
        reopened=bool((ev.event == "reopened").any())))
st = pd.Series(stat).value_counts()
print(f"対象 {len(tg)}: 取得結果の status\n{st.to_string()}")
d = pd.DataFrame(rows)
for c in ("fetched_at", "created_at", "merged_at", "closed_at"):
    d[c] = pd.to_datetime(d[c], utc=True, format="ISO8601")
d = d.sort_values(["repo", "n"], kind="mergesort").reset_index(drop=True)
DAY = pd.Timedelta(days=1)
d["month"] = d.created_at.dt.tz_localize(None).dt.to_period("M").astype(str)
d["mi"] = (d.created_at.dt.year - 2026) * 12 + d.created_at.dt.month - 1  # 2026-01 = 0
d["follow_d"] = (d.fetched_at - d.created_at) / DAY
d["merged"] = d.merged_at.notna()
d["closed_unmerged"] = d.closed_at.notna() & ~d.merged
d["open_now"] = d.state == "open"
# merge(1)・閉じ(2)・打ち切り(0)
d["t_end"] = np.where(d.merged, (d.merged_at - d.created_at) / DAY,
                      np.where(d.closed_unmerged, (d.closed_at - d.created_at) / DAY, d.follow_d))
d["cause_m"] = np.where(d.merged, 1, np.where(d.closed_unmerged, 2, 0))
d["t_end"] = d.t_end.clip(lower=1e-4)
# 人の最初のレビュー/コメント(1)・閉じるのが先(2)・打ち切り(0)
for k, col in (("hum", "t_hum"), ("any", "t_any")):
    tr = (d[col] - d.created_at) / DAY
    first = tr.notna() & (tr <= d.t_end + 1e-9)
    d[f"t_{k}_r"] = np.where(first, tr.clip(lower=1e-4), d.t_end)
    d[f"cause_{k}"] = np.where(first, 1, np.where(d.cause_m > 0, 2, 0))
d["lines"] = d.additions.fillna(0) + d.deletions.fillna(0)
d["size3"] = pd.qcut(d.lines.rank(method="first"), 3, labels=["小", "中", "大"]).astype(str)
rep = d.groupby("repo").agg(npr=("n", "size"), oth=("n_other_humans", "max"),
                            oth_merge=("merged_by_is_author", lambda s: bool(((s == False) & ~d.loc[s.index, "merged_by_is_bot"].fillna(False).astype(bool)).any())))  # noqa: E712
rep["multi"] = (rep.oth > 0) | rep.oth_merge
d = d.merge(rep[["multi", "npr"]], left_on="repo", right_index=True)
d["merger"] = np.select([~d.merged, d.merged_by_is_bot.fillna(False).astype(bool), d.merged_by_is_author.fillna(False).astype(bool)],
                        ["未 merge", "Bot", "作成者自身"], "ほかの人")
d.drop(columns=["creator"]).to_csv(f"{OUT}_prs.csv", index=False)
print(f"\nPR の表 {len(d)}(リポジトリ {d.repo.nunique()}、複数人のリポジトリ {int(rep.multi.sum())}/{len(rep)}、その PR {int(d.multi.sum())})")
print(f"作成者が Bot {int(d.author_is_bot.sum())}、timeline あり {int(d.has_timeline.sum())}、追跡の最短 {d.follow_d.min():.0f} 日")

# ---------- 2. 累積発生率(Aalen–Johansen) ----------


def cif(t, c, grid=GRID, causes=(1, 2)):
    t, c = np.asarray(t, float), np.asarray(c, int)
    o = np.argsort(t, kind="mergesort")
    t, c = t[o], c[o]
    ut = np.unique(t[c > 0])
    S, F = 1.0, {k: 0.0 for k in causes}
    out = {k: {} for k in causes}
    gi = sorted(grid.items(), key=lambda z: z[1])
    j = 0
    for u in ut:
        while j < len(gi) and gi[j][1] < u:
            for k in causes:
                out[k][gi[j][0]] = F[k]
            j += 1
        nr = (t >= u).sum()
        dk = {k: ((t == u) & (c == k)).sum() for k in causes}
        for k in causes:
            F[k] += S * dk[k] / nr
        S *= 1 - sum(dk.values()) / nr
    while j < len(gi):
        for k in causes:
            out[k][gi[j][0]] = F[k]
        j += 1
    return out


def summarize(g):
    r = {"PR": len(g), "repos": g.repo.nunique()}
    m = cif(g.t_end, g.cause_m)
    for k in GRID:
        r[f"merge_{k}"] = m[1][k]
    r["close_30d"] = m[2]["30d"]
    r["not_merged_30d"] = 1 - m[1]["30d"]
    r["never_merged_now"] = 1 - g.merged.mean()
    r["open_now"] = g.open_now.mean()
    h = cif(g.t_hum_r, g.cause_hum)
    for k in ("1d", "30d"):
        r[f"hum_review_{k}"] = h[1][k]
    a = cif(g.t_any_r, g.cause_any)
    r["any_review_30d"] = a[1]["30d"]
    mm = g[g.merged]
    r["ttm_med_min"] = ((mm.merged_at - mm.created_at).dt.total_seconds() / 60).median()
    r["self_merge_of_merged"] = (mm.merger == "作成者自身").mean() if len(mm) else np.nan
    r["bot_merge_of_merged"] = (mm.merger == "Bot").mean() if len(mm) else np.nan
    return pd.Series(r)


allr = summarize(d).rename("全体")
bym = d.groupby("month", sort=True).apply(summarize, include_groups=False)
bym = pd.concat([allr.to_frame().T, bym])
bym.to_csv(f"{OUT}_cif_by_month.csv")
print("\n月ごと(作成の月。merge_* = 累積発生率、not_merged_30d = 30 日で merge されていない、never_merged_now = 取得時に未 merge):")
print(bym.round(3).to_string())
grp = []
for nm, col in (("リポジトリ", "multi"), ("大きさ", "size3"), ("draft", "was_draft")):
    for v, g in d.groupby(col, sort=True):
        grp.append(summarize(g).rename(f"{nm}={v}"))
for v, g in d[d.multi].groupby("month", sort=True):
    grp.append(summarize(g).rename(f"複数人・{v}"))
for v, g in d[~d.multi].groupby("month", sort=True):
    grp.append(summarize(g).rename(f"1 人・{v}"))
grp = pd.DataFrame(grp)
grp.to_csv(f"{OUT}_cif_groups.csv")
print("\n群ごと:")
print(grp.round(3).to_string())

# ---------- 3. merge した人 ----------
mg = d[d.merged]
mt = pd.concat([mg.merger.value_counts(normalize=False).rename("PR"), mg.merger.value_counts(normalize=True).rename("share")], axis=1)
mt.index = "全体:" + mt.index
parts = [mt]
for nm, g in (("1 人", mg[~mg.multi]), ("複数人", mg[mg.multi])):
    x = pd.concat([g.merger.value_counts().rename("PR"), g.merger.value_counts(normalize=True).rename("share")], axis=1)
    x.index = f"{nm}:" + x.index
    parts.append(x)
mt = pd.concat(parts)
mt.to_csv(f"{OUT}_merger.csv")
print("\nmerge した人(merge された PR):")
print(mt.round(3).to_string())
# リポジトリ単位(リポジトリ 1 票): 作成者自身の割合
rv = mg.groupby("repo").merger.apply(lambda s: (s == "作成者自身").mean())
print(f"リポジトリ 1 票の self merge の割合: 中央 {rv.median():.2f}、平均 {rv.mean():.2f}、全部 self のリポジトリ {(rv == 1).mean():.0%}({len(rv)})")

# ---------- 4. 月の傾き(リポジトリで層別した Cox、bootstrap) ----------


def cox_beta(t, ev, x, strata):
    """収束しない(事象が少ない・月の違いが無い再標本)ときは nan(fail に数える)。"""
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        try:
            res = sm.PHReg(t, x.reshape(-1, 1), status=ev, strata=strata, ties="breslow").fit(disp=0)
        except Exception:
            return np.nan
    if any(issubclass(z.category, ConvergenceWarning) for z in w) or abs(res.params[0]) > 5:
        return np.nan
    return float(res.params[0])


def lpm_beta(y, x, strata):
    s = pd.Series(strata)
    yd = y - pd.Series(y).groupby(s).transform("mean").values
    xd = x - pd.Series(x).groupby(s).transform("mean").values
    den = (xd ** 2).sum()
    return float((xd * yd).sum() / den) if den > 0 else np.nan


tw = np.minimum(d.t_end.values, WIN_D)
models = {
    "merge のハザード(30 日)": (d.index.values, tw, ((d.cause_m == 1) & (d.t_end <= WIN_D)).astype(int).values, "cox"),
    "閉じ(merge なし)のハザード(30 日)": (d.index.values, tw, ((d.cause_m == 2) & (d.t_end <= WIN_D)).astype(int).values, "cox"),
    "30 日で merge されていない(LPM)": (d.index.values, None, (~((d.cause_m == 1) & (d.t_end <= WIN_D))).astype(float).values, "lpm"),
}
mh = d.index[d.multi].values
tw_h = np.minimum(d.t_hum_r.values, WIN_D)
ev_h = ((d.cause_hum == 1) & (d.t_hum_r <= WIN_D)).astype(int).values
models["人の最初のレビュー/コメントのハザード(複数人、30 日)"] = (mh, tw_h, ev_h, "cox")
tw_a = np.minimum(d.t_any_r.values, WIN_D)
ev_a = ((d.cause_any == 1) & (d.t_any_r <= WIN_D)).astype(int).values
models["作成者以外(Bot 含む)の最初の反応のハザード(30 日)"] = (d.index.values, tw_a, ev_a, "cox")
models["merge のハザード・1 人(30 日)"] = (d.index[~d.multi].values, tw, models["merge のハザード(30 日)"][2], "cox")
models["merge のハザード・複数人(30 日)"] = (d.index[d.multi].values, tw, models["merge のハザード(30 日)"][2], "cox")

x_all = d.mi.values.astype(float)
repo_all = d.repo.values
rng = np.random.default_rng(SEED)
trend = []
for name, (idx, tt, ee, kind) in models.items():
    idx = np.asarray(idx)
    repos = np.array(sorted(set(repo_all[idx])))
    by_repo = {r: idx[repo_all[idx] == r] for r in repos}
    # 傾きに効くリポジトリ(月が 2 つ以上)
    eff = sum(1 for r in repos if len(set(x_all[by_repo[r]])) > 1)

    def est(ix, strata):
        if kind == "cox":
            return cox_beta(tt[ix], ee[ix], x_all[ix], strata)
        return lpm_beta(ee[ix], x_all[ix], strata)

    b0 = est(idx, repo_all[idx])
    bs = []
    r2 = np.random.default_rng(rng.integers(1 << 31))
    for _ in range(B):
        pick = r2.choice(repos, size=len(repos), replace=True)
        ix = np.concatenate([by_repo[r] for r in pick])
        strata = np.concatenate([np.full(len(by_repo[r]), i) for i, r in enumerate(pick)])
        bs.append(est(ix, strata))
    bs = np.array(bs)
    lo, hi = np.nanpercentile(bs, [2.5, 97.5])
    se = (np.nanpercentile(bs, 75) - np.nanpercentile(bs, 25)) / 1.349
    row = dict(model=name, PR=len(idx), repos=len(repos), eff_repos=eff, events=int(ee[idx].sum()) if kind == "cox" else int(ee[idx].sum()),
               beta=b0, lo=lo, hi=hi, mde=2.8 * se, fail=int(np.isnan(bs).sum()))
    if kind == "cox":
        row.update(HR_per_month=np.exp(b0), HR_lo=np.exp(lo), HR_hi=np.exp(hi), HR_6mo=np.exp(6 * b0), MDE_HR_6mo=np.exp(6 * 2.8 * se))
    trend.append(row)
    print(f"  {name}: β {b0:+.4f} [{lo:+.4f}, {hi:+.4f}]", flush=True)
trend = pd.DataFrame(trend)
trend.to_csv(f"{OUT}_trend.csv", index=False)
print("\n月の傾き(リポジトリで層別 / リポジトリの平均を引く。区間はリポジトリ bootstrap 2000 回・seed 0):")
print(trend.round(4).to_string())

# ---------- 5. 確かめ(SSS4 と重なる PR) ----------
s4 = pd.read_csv("data/derived/pr_merge_time_prs.csv", usecols=["repo", "n", "merged_at", "agent_merged", "human_merged", "unknown"])
s4["merged_at"] = pd.to_datetime(s4.merged_at, utc=True)
v = s4.merge(d[["repo", "n", "merged_at", "created_at", "t_use", "merger", "state"]], on=["repo", "n"], suffixes=("_sq", "_api"))
v["diff_min"] = (v.merged_at_api - v.merged_at_sq).dt.total_seconds() / 60
d["cdiff_min"] = (d.created_at - d.t_use).dt.total_seconds() / 60
val = {
    "SSS4 の PR": len(s4), "API と重なる": len(v), "API で merged": int(v.merged_at_api.notna().sum()),
    "|差| ≤ 1 分": float((v.diff_min.abs() <= 1).mean()), "|差| ≤ 10 分": float((v.diff_min.abs() <= 10).mean()),
    "差の中央値(分)": float(v.diff_min.median()), "差の 95% 点の絶対値(分)": float(v.diff_min.abs().quantile(0.95)),
    "作成: API − ログの呼び出し の中央値(秒)": float(d.cdiff_min.median() * 60),
    "作成: |差| ≤ 2 分": float((d.cdiff_min.abs() <= 2).mean()),
    "SSS4 agent_merged のうち API で作成者自身": float((v[v.agent_merged].merger == "作成者自身").mean()),
    "SSS4 human_merged のうち API で作成者自身": float((v[v.human_merged].merger == "作成者自身").mean()),
    "SSS4 human_merged のうち API でほかの人": float((v[v.human_merged].merger == "ほかの人").mean()),
}
val = pd.Series(val)
val.to_csv(f"{OUT}_validation.csv", header=["value"])
print("\n確かめ(SSS4 の squash の merge 時刻と API の merged_at):")
print(val.round(3).to_string())
print("\nSSS4 で見えた PR の割合(merge された PR のうち、月ごと):")
d["in_sss4"] = d.set_index(["repo", "n"]).index.isin(s4.set_index(["repo", "n"]).index)
print(d[d.merged].groupby("month").in_sss4.agg(["size", "mean"]).round(3).to_string())

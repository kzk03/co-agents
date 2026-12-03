"""プロジェクトの開発人数・開発期間と、人の介入の関係(ユーザーの質問 2026-12-02)。

リポジトリの性質(clone の git 履歴から機械的に取る。bot は除く):
  n_authors_all : 全期間のコミットの作者数(メールで数える)
  n_authors_90d : セッションの前 90 日にコミットした作者数(その時点のチームの大きさ)
  repo_age_days : 最初のコミットからセッション開始までの日数(プロジェクトの年齢)
  commits_before: セッションまでのコミット数
ユーザーの側:
  user_tenure_days: そのユーザーの、データの中の最初のセッションからの日数(エージェントを使ってきた期間)
目的変数(呼び出しごと): 止められたか(veto)、やめさせたで止められたか(reserve)。止められた呼び出しの中では やめさせた 対 直させた。
モデル: ロジスティック回帰、行為の大分類と権限モードで調整、ユーザー単位のクラスタ頑健標準誤差。
出力: data/derived/repo_context.parquet、data/derived/context_effects.csv、docs/figs/paper/context_*.png
実行: docker compose run --rm -T -e MPLCONFIGDIR=/tmp/mpl app python analyses/context/project_context.py
"""
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

sys.path.insert(0, "lib")
from plotstyle import BLUE, INK2, ORANGE, group, plt  # noqa: E402

OUT = Path("docs/figs/paper")
BOT = re.compile(r"bot|noreply@github\.com$|actions@|dependabot|renovate|github-actions|claude|copilot|cursor", re.I)

# ---- リポジトリの履歴 ----
status = pd.read_csv("data/repos/_status.csv")
ok = status[status.status == "ok"][["repo_id", "path"]]


def hist(item):
    repo_id, path = item
    r = subprocess.run(["git", "-C", path, "log", "--all", "--no-merges", "--format=%aI|%ae"],
                       capture_output=True, text=True, errors="replace")
    rows = [ln.split("|", 1) for ln in r.stdout.splitlines() if "|" in ln]
    return [(repo_id, d, e.lower()) for d, e in rows]


with ThreadPoolExecutor(16) as ex:
    h = pd.DataFrame([x for xs in ex.map(hist, ok.itertuples(index=False)) for x in xs],
                     columns=["repo_id", "date", "email"])
h["date"] = pd.to_datetime(h.date, utc=True, errors="coerce")
h = h.dropna(subset=["date"])
h["bot"] = h.email.str.contains(BOT)
hh = h[~h.bot]
repo = hh.groupby("repo_id").agg(first_commit=("date", "min"), n_commits=("date", "size"),
                                 n_authors_all=("email", "nunique"))
repo.to_parquet("data/derived/repo_context.parquet")
print(f"リポジトリ {len(repo)}、作者数の分布:", repo.n_authors_all.describe().round(1).to_dict())

# ---- セッションごとの値 ----
ses = duckdb.sql("""select session_id, repo_id, coalesce(user_id, 'repo:' || repo_id) uid,
                           coalesce(try_cast(session_started_at as timestamptz), created_at) t
                    from 'data/swe-chat/sessions.parquet' where agent = 'Claude Code'""").df()
ses["t"] = pd.to_datetime(ses.t, utc=True)
by_repo = {r: g.sort_values("date") for r, g in hh.groupby("repo_id")}


def ctx(r):
    g = by_repo.get(r.repo_id)
    if g is None or pd.isna(r.t):
        return np.nan, np.nan, np.nan
    before = g[g.date < r.t]
    win = before[before.date >= r.t - pd.Timedelta(days=90)]
    age = (r.t - g.date.iloc[0]).days if len(before) else np.nan
    return win.email.nunique(), age, len(before)


vals = [ctx(r) for r in ses.itertuples()]
ses["n_authors_90d"], ses["repo_age_days"], ses["commits_before"] = zip(*vals)
ses = ses.merge(repo[["n_authors_all"]], left_on="repo_id", right_index=True, how="left")

# ---- 呼び出しごと ----
calls = duckdb.sql("""select session_id, user_id, timestamp ts, action, outcome, perm_mode, tool_call_id
                      from 'data/derived/tool_calls_cond.parquet'
                      where not is_entireio and action not in ('plan_approval', 'question')""").df()
lab = pd.read_parquet("data/derived/veto_labels.parquet", columns=["tool_call_id", "label_k3"])
calls = calls.merge(lab, on="tool_call_id", how="left").merge(
    ses[["session_id", "n_authors_90d", "n_authors_all", "repo_age_days", "commits_before"]], on="session_id", how="left")
first = calls.groupby("user_id").ts.transform("min")
calls["user_tenure_days"] = (calls.ts - first).dt.days
calls["veto"] = calls.outcome.isin(["rejected", "interrupted"]).astype(int)
calls["reserve"] = (calls.label_k3 == "やめさせた").astype(int)
calls["grp"] = calls.action.map(group)
calls["mode"] = calls.perm_mode.fillna("記録なし").map(
    lambda m: m if m in ("default", "acceptEdits", "plan", "記録なし") else "auto系")


def bins_team(n):
    if pd.isna(n):
        return "不明"
    return "1 人" if n <= 1 else "2〜3 人" if n <= 3 else "4〜10 人" if n <= 10 else "11 人以上"


def bins_age(d):
    if pd.isna(d):
        return "不明"
    return "〜1 か月" if d < 30 else "1〜6 か月" if d < 180 else "6 か月〜2 年" if d < 730 else "2 年以上"


def bins_ten(d):
    return "〜1 週" if d < 7 else "1 週〜1 か月" if d < 30 else "1〜3 か月" if d < 90 else "3 か月以上"


calls["team"] = calls.n_authors_90d.map(bins_team)
calls["age"] = calls.repo_age_days.map(bins_age)
calls["tenure"] = calls.user_tenure_days.map(bins_ten)
pd.set_option("display.width", 220)

print("\n== 記述: 1000 呼び出しあたり(‰)、止められた中のやめさせたの割合")
desc = []
for var, order in [("team", ["1 人", "2〜3 人", "4〜10 人", "11 人以上", "不明"]),
                   ("age", ["〜1 か月", "1〜6 か月", "6 か月〜2 年", "2 年以上", "不明"]),
                   ("tenure", ["〜1 週", "1 週〜1 か月", "1〜3 か月", "3 か月以上"])]:
    g = calls.groupby(var).agg(calls=("veto", "size"), users=("user_id", "nunique"), sessions=("session_id", "nunique"),
                               veto=("veto", "sum"), reserve=("reserve", "sum"))
    lab_g = calls[calls.label_k3.isin(["やめさせた", "直させた"])].groupby(var).label_k3.apply(lambda s: (s == "やめさせた").mean())
    g["veto_pm"] = (1000 * g.veto / g.calls).round(2)
    g["reserve_pm"] = (1000 * g.reserve / g.calls).round(2)
    g["reserve_share_%"] = (100 * lab_g).round(1)
    g = g.reindex([o for o in order if o in g.index])
    print(f"\n-- {var}")
    print(g.to_string())
    desc.append(g.assign(var=var))
pd.concat(desc).to_csv("data/derived/context_desc.csv")

# ---- 回帰 ----
d = calls.dropna(subset=["n_authors_90d", "repo_age_days"]).copy()
d["log_team"] = np.log2(d.n_authors_90d.clip(lower=1))
d["log_age"] = np.log2(d.repo_age_days.clip(lower=1) / 30)
d["log_tenure"] = np.log2(d.user_tenure_days.clip(lower=0) + 1)
rows = []
for y, sub, note in [("veto", d, "全呼び出し"), ("reserve", d, "全呼び出し"),
                     ("y_res", d[d.label_k3.isin(["やめさせた", "直させた"])].assign(y_res=lambda x: (x.label_k3 == "やめさせた").astype(int)),
                      "止められた呼び出し(やめさせた 対 直させた)")]:
    sub = sub.dropna(subset=[y, "log_team", "log_age", "log_tenure", "grp", "mode"])
    f = f"{y} ~ log_team + log_age + log_tenure + C(grp) + C(mode)"
    m = smf.logit(f, sub).fit(disp=0, maxiter=200, cov_type="cluster", cov_kwds={"groups": pd.factorize(sub.user_id)[0]})
    for v in ["log_team", "log_age", "log_tenure"]:
        lo, hi = np.exp(m.conf_int().loc[v])
        rows.append(dict(outcome=y, sample=note, var=v, OR=np.exp(m.params[v]), lo=lo, hi=hi, p=m.pvalues[v],
                         n=len(sub), users=sub.user_id.nunique()))
eff = pd.DataFrame(rows)
eff.to_csv("data/derived/context_effects.csv", index=False)
print("\n== 回帰(行為の大分類・権限モードで調整、ユーザー単位のクラスタ頑健 SE)。OR は 2 倍あたり")
print(eff.round(3).to_string(index=False))
print("\n(log_team = セッション前 90 日の作者数の log2、log_age = リポジトリの年齢(月)の log2、"
      "log_tenure = ユーザーの利用日数 + 1 の log2)")

# ---- 図 ----
fig, axes = plt.subplots(1, 3, figsize=(13, 3.6), sharey=True)
for ax, var, title in zip(axes, ["team", "age", "tenure"],
                          ["開発人数(前 90 日の作者数)", "プロジェクトの年齢", "ユーザーの利用期間"]):
    g = pd.concat(desc).query("var == @var")
    g = g[g.index != "不明"]
    x = np.arange(len(g))
    ax.bar(x - 0.2, g.veto_pm, width=0.4, color=BLUE, label="止められた(‰)")
    ax.bar(x + 0.2, g.reserve_pm, width=0.4, color=ORANGE, label="うちやめさせた(‰)")
    for i, (u, s) in enumerate(zip(g.users, g.sessions)):
        ax.text(i, -0.35, f"{u} 人", ha="center", fontsize=8.5, color=INK2)
    ax.set_xticks(x, g.index, fontsize=9)
    ax.set_title(title, fontsize=11)
    ax.grid(axis="x", visible=False)
axes[0].set_ylabel("1000 呼び出しあたり")
axes[0].legend(frameon=False, fontsize=9)
fig.savefig(OUT / "context_rates.png")
print("\n図:", OUT / "context_rates.png")

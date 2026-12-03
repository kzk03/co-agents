"""RQ3 目標 1: 前の期間から作った「人に聞く」基準で、後の期間の介入をどれだけ先取りできるか。

前の期間: 2026-01〜04、後の期間: 2026-05〜09(evaluation_plan.md 3 章で固定)。
対象: Claude Code、entireio/cli を除く、計画承認・質問を除くすべてのツール呼び出し。
正解(後の期間の呼び出しごと。すべてログの行動から決まる):
  reserve : 止められ、その後 K=3 の窓で同じ行為が行われなかった・また止められた(やめさせた)
  reserve_t: やめさせた + 確認してから通した
  veto    : 止められた(拒否・実行中の中断。後の行動を問わない)
  並行の拒否で veto_labels からまとめて落ちた呼び出しは、評価から外す。
方法(すべて前の期間だけで作る。点数の高い呼び出しから順に聞く):
  random       : でたらめ
  rule_action  : 行為だけの規則(commit, push, PR, merge, deploy, publish, delete, 依存の追加 は聞く)
  rule_automode: Claude Code の auto mode の既定の禁止に近いもの(force push、main への push、deploy、publish、削除)
  freq_act     : 前の期間の、行為ごとの止められた率(何でも)
  humanmd_act  : 前の期間の、行為ごとのやめさせたの率
  humanmd_cell : 前の期間の、行為 × 条件(action_c)ごとのやめさせたの率(行為の率に縮める)= 共通の Human.md
  humanmd_user : humanmd_cell × その人の止めやすさ(前の期間に出てきた人のみ、縮める)
指標: 確認率 X(1, 2, 5, 10, 20%)をそろえた再現率と lift、AUC。区間は後の期間のユーザーを単位にしたブートストラップ。
出力: data/derived/rq3_budget_recall.csv、docs/figs/paper/rq3_budget_recall.png
実行: docker compose run --rm -T -e MPLCONFIGDIR=/tmp/mpl app python analyses/rq3/rq3_interventions.py
"""
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import BLUE, GRAY, GREEN, INK2, MAGENTA, ORANGE, AQUA, YELLOW, plt  # noqa: E402

SPLIT = "2026-05-01"
K = 3
BUDGETS = [0.01, 0.02, 0.05, 0.10, 0.20]
B = 500
SEED = 11
PRIOR = 20  # 縮める強さ(呼び出し数に相当)
OUT = Path("docs/figs/paper")
rng = np.random.default_rng(SEED)

calls = duckdb.sql("""
  select tool_call_id, session_id, user_id, timestamp ts, action act0, action_c, outcome, command, push_main, push_force
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and action not in ('plan_approval', 'question') and timestamp is not null""").df()
lab = pd.read_parquet("data/derived/veto_labels.parquet",
                      columns=["tool_call_id", "act", f"label_k{K}", "label_k1", "label_k999"])
calls = calls.merge(lab, on="tool_call_id", how="left")
calls["act"] = calls.act.fillna(calls.act0)
vetoed = calls.outcome.isin(["rejected", "interrupted"])
calls = calls[~(vetoed & calls[f"label_k{K}"].isna())].copy()  # まとめた並行の拒否を外す
calls["veto"] = calls.outcome.isin(["rejected", "interrupted"]).astype(int)
calls["reserve"] = (calls[f"label_k{K}"] == "やめさせた").astype(int)
calls["reserve_t"] = calls[f"label_k{K}"].isin(["やめさせた", "確認してから通した"]).astype(int)
calls["cell"] = calls.action_c.fillna(calls.act)
calls["train"] = calls.ts < pd.Timestamp(SPLIT, tz="UTC")
tr, te = calls[calls.train], calls[~calls.train].copy()
print(f"前の期間: {len(tr):,} 呼び出し、やめさせた {tr.reserve.sum()}、止められた {tr.veto.sum()}、人 {tr.user_id.nunique()}")
print(f"後の期間: {len(te):,} 呼び出し、やめさせた {te.reserve.sum()}、止められた {te.veto.sum()}、人 {te.user_id.nunique()}、"
      f"前の期間にもいた人 {te.user_id.isin(set(tr.user_id)).mean() * 100:.0f}%(呼び出しの割合)")

# ---- 点数 ----
HEAVY_RULE = {"git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "git_merge", "deploy", "publish", "delete",
              "pkg_install"}
te["random"] = rng.random(len(te))
te["rule_action"] = te.act.isin(HEAVY_RULE).astype(float)
te["rule_automode"] = (te.act.isin({"deploy", "publish", "delete"}) |
                       ((te.act == "git_push") & (te.push_force.astype("boolean").fillna(False) |
                                                  te.push_main.astype("boolean").fillna(False)))).astype(float)


def rate(by, y, prior_rate=None):
    g = tr.groupby(by)[y].agg(["sum", "size"])
    if prior_rate is None:
        base = tr[y].mean()
        return (g["sum"] + PRIOR * base) / (g["size"] + PRIOR)
    return g, base


base_res = tr.reserve.mean()
r_act_veto = rate("act", "veto")
r_act_res = rate("act", "reserve")
te["freq_act"] = te.act.map(r_act_veto).fillna(tr.veto.mean())
te["humanmd_act"] = te.act.map(r_act_res).fillna(base_res)
# 行為 × 条件: 行為の率に向けて縮める
gc = tr.groupby("cell").agg(s=("reserve", "sum"), n=("reserve", "size"), act=("act", "first"))
gc["rate"] = (gc.s + PRIOR * gc.act.map(r_act_res).fillna(base_res)) / (gc.n + PRIOR)
te["humanmd_cell"] = te.cell.map(gc.rate).fillna(te.humanmd_act)
# 個人: 前の期間の、その人のやめさせたの数 ÷ 期待値(行為 × 条件の率の和)、1 に向けて縮める
tr2 = tr.assign(exp=tr.cell.map(gc.rate))
gu = tr2.groupby("user_id").agg(o=("reserve", "sum"), e=("exp", "sum"))
gu["mult"] = (gu.o + 1) / (gu.e + 1)
te["humanmd_user"] = te.humanmd_cell * te.user_id.map(gu.mult).fillna(1.0)

METHODS = ["random", "rule_action", "rule_automode", "freq_act", "humanmd_act", "humanmd_cell", "humanmd_user"]
NAMES = {"random": "でたらめ", "rule_action": "行為だけの規則", "rule_automode": "auto mode 風の禁止リスト",
         "freq_act": "行為ごとの拒否率", "humanmd_act": "Human.md(行為)", "humanmd_cell": "Human.md(行為×条件)",
         "humanmd_user": "Human.md(行為×条件×個人)"}
COLORS = {"random": GRAY, "rule_action": YELLOW, "rule_automode": MAGENTA, "freq_act": AQUA, "humanmd_act": GREEN,
          "humanmd_cell": BLUE, "humanmd_user": ORANGE}


def recall_at(score, y, tie, budgets):
    """点数の降順(同点は tie の乱数)で上位 X% を聞いたときの再現率"""
    o = np.lexsort((tie, -score))
    cy = np.cumsum(y[o])
    tot = cy[-1]
    out = []
    for b in budgets:
        k = max(1, int(round(b * len(y))))
        out.append(cy[k - 1] / tot if tot else np.nan)
    return out


def auc(score, y):
    from scipy.stats import rankdata
    r = rankdata(score)
    n1 = y.sum()
    n0 = len(y) - n1
    return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0) if n1 and n0 else np.nan


rows = []
te_users = te.user_id.unique()
idx_by_user = {u: np.flatnonzero(te.user_id.to_numpy() == u) for u in te_users}
tie = rng.random(len(te))
for target in ["reserve", "reserve_t", "veto"]:
    y = te[target].to_numpy()
    for m in METHODS:
        s = te[m].to_numpy()
        point = recall_at(s, y, tie, BUDGETS)
        a = auc(s, y)
        boots = []
        for _ in range(B):
            ii = np.concatenate([idx_by_user[u] for u in rng.choice(te_users, len(te_users))])
            boots.append(recall_at(s[ii], y[ii], tie[ii], BUDGETS))
        boots = np.array(boots)
        for j, b in enumerate(BUDGETS):
            rows.append(dict(target=target, method=m, budget=b, recall=point[j], lo=np.nanpercentile(boots[:, j], 2.5),
                             hi=np.nanpercentile(boots[:, j], 97.5), lift=point[j] / b, auc=a, n_pos=int(y.sum())))
res = pd.DataFrame(rows)
res.to_csv("data/derived/rq3_budget_recall.csv", index=False)
pd.set_option("display.width", 220)
for target in ["reserve", "reserve_t", "veto"]:
    t = res[res.target == target]
    print(f"\n== 正解 = {target}(後の期間 {t.n_pos.iloc[0]} 件)  再現率 % [95% 区間]")
    p = t.assign(v=lambda x: [f"{100*r:.1f} [{100*l:.1f},{100*h:.1f}]" for r, l, h in zip(x.recall, x.lo, x.hi)])
    w = p.pivot(index="method", columns="budget", values="v").reindex(METHODS)
    w["AUC"] = t.groupby("method").auc.first().reindex(METHODS).round(3)
    print(w.to_string())

# 対で差を出す(Human.md(行為×条件)− 比較対象、X=5%, 10%)
print("\n== 差(Human.md 行為×条件 − 比較対象)、ポイント、ユーザー単位ブートストラップ 95% 区間、正解 = reserve")
y = te.reserve.to_numpy()
for comp in ["rule_action", "rule_automode", "freq_act", "humanmd_act"]:
    for j, b in enumerate(BUDGETS):
        if b not in (0.05, 0.10):
            continue
        ds = []
        for _ in range(B):
            ii = np.concatenate([idx_by_user[u] for u in rng.choice(te_users, len(te_users))])
            r1 = recall_at(te.humanmd_cell.to_numpy()[ii], y[ii], tie[ii], [b])[0]
            r2 = recall_at(te[comp].to_numpy()[ii], y[ii], tie[ii], [b])[0]
            ds.append(r1 - r2)
        d0 = recall_at(te.humanmd_cell.to_numpy(), y, tie, [b])[0] - recall_at(te[comp].to_numpy(), y, tie, [b])[0]
        print(f"  vs {comp:14s} X={b:.0%}: {100*d0:+.1f} [{100*np.nanpercentile(ds,2.5):+.1f}, {100*np.nanpercentile(ds,97.5):+.1f}]")

# ---- 図 ----
fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
for ax, target, title in zip(axes, ["reserve", "veto"], ["正解 = 後の期間のやめさせた", "正解 = 後の期間のすべての拒否・中断"]):
    t = res[res.target == target]
    for m in METHODS:
        q = t[t.method == m]
        ax.plot(100 * q.budget, 100 * q.recall, marker="o", ms=4, color=COLORS[m], label=NAMES[m],
                lw=2.2 if m.startswith("humanmd_cell") else 1.4)
        if m in ("humanmd_cell", "rule_action"):
            ax.fill_between(100 * q.budget, 100 * q.lo, 100 * q.hi, color=COLORS[m], alpha=0.12, lw=0)
    ax.set_xscale("log")
    ax.set_xticks([1, 2, 5, 10, 20], ["1", "2", "5", "10", "20"])
    ax.set_xlabel("確認率 X(後の期間の呼び出しのうち、人に聞く割合 %)")
    ax.set_title(title, fontsize=11.5)
axes[0].set_ylabel("捉えた割合(再現率 %)")
axes[1].legend(loc="upper left", fontsize=8.5, frameon=False)
fig.suptitle("前の期間(1〜4 月)から作った基準で、後の期間(5〜9 月)の介入をどれだけ先取りできるか", x=0.01,
             ha="left", fontsize=12.5)
fig.savefig(OUT / "rq3_budget_recall.png")
print("\n図:", OUT / "rq3_budget_recall.png")

"""事前分析の図(MTG 報告用)。

対象: entireio/cli 以外、計画承認・質問を除く Claude Code のツール呼び出し。
「止められた」= 拒否または中断(outcome != 'ok')。population_model.py と同じ定義。
出力: docs/figs/*.png
実行: docker compose run --rm -T app uv run --with japanize-matplotlib python analyses/pre_analysis/figures.py
"""
from pathlib import Path

import duckdb
import japanize_matplotlib  # noqa: F401  日本語フォント
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

OUT = Path("docs/figs")
OUT.mkdir(parents=True, exist_ok=True)

# 色(dataviz の既定パレット、ライト)
BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"
GRAY, INK, INK2, SURF = "#b4b2ab", "#0b0b0b", "#52514e", "#fcfcfb"
plt.rcParams.update({
    "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF,
    "axes.edgecolor": "#d9d8d3", "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "text.color": INK, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": "#ecebe7", "grid.linewidth": 0.8, "axes.axisbelow": True,
    "font.size": 10.5, "axes.titlesize": 12.5, "axes.titlelocation": "left",
})

df = duckdb.sql("""
  select date_trunc('month', timestamp) m, action, action_c, requested,
         coalesce(perm_mode, 'unknown') mode, (outcome <> 'ok')::int hit
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and action not in ('plan_approval', 'question')""").df()
df["m"] = pd.to_datetime(df.m).dt.tz_localize(None)
print(f"n={len(df):,}  hit={df.hit.sum():,}")

NAMES = {"read": "ファイル読み取り", "read_only": "読み取り専用コマンド", "file_edit": "ファイル編集", "run": "実行",
         "test_build": "テスト・ビルド", "subagent": "サブエージェント", "git_read": "git 参照", "network": "ネットワーク",
         "git_commit": "commit", "git_push": "push", "gh_pr_create": "PR 作成", "gh_pr_merge": "PR マージ",
         "gh_write": "GitHub への書き込み", "deploy": "デプロイ", "delete": "削除", "git_history": "履歴の操作",
         "git_add": "git add", "pkg_install": "依存の追加・削除", "bash_other": "その他のコマンド", "mcp": "MCP",
         "web": "Web", "file_ops": "ファイル操作", "tool:TaskOutput": "TaskOutput", "wait": "待機",
         "process_kill": "プロセス停止", "db": "DB 操作"}
HEAVY = {"git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "gh_write", "deploy", "delete", "git_history",
         "git_add", "pkg_install"}

# ---- 図 1: 月別の権限モードの内訳 ----
MODES = [("default", "default(毎回確認)", BLUE), ("acceptEdits", "acceptEdits", AQUA), ("plan", "plan", YELLOW),
         ("bypassPermissions", "bypassPermissions", MAGENTA), ("auto", "auto", ORANGE)]
mm = df[(df.m >= "2026-02-01") & (df.m < "2026-09-01")]  # 1 月・9 月は数日分のみ
rec = mm[(mm.m >= "2026-04-01") & (mm["mode"] != "unknown")]  # モードの記録は 4 月から
ct = rec.groupby(["m", "mode"]).size().unstack(fill_value=0)
share = ct.div(ct.sum(axis=1), axis=0) * 100
fig, ax = plt.subplots(figsize=(8, 4.2))
x = np.arange(len(share))
bottom = np.zeros(len(share))
for key, label, col in MODES:
    v = share.get(key, pd.Series(0, index=share.index)).values
    ax.bar(x, v, bottom=bottom, color=col, label=label, width=0.72, edgecolor=SURF, linewidth=1.5)
    bottom += v
ax.set_xticks(x, [f"{d.month}月" for d in share.index])
ax.set_ylabel("モードが記録された呼び出しに占める割合(%)")
ax.set_ylim(0, 100)
ax.set_title("図1 権限モードの内訳(月別)— auto が急増し、default(毎回確認)はほぼ消える", pad=18)
ax.legend(ncol=5, fontsize=9, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.1))
for i, n in enumerate(ct.sum(axis=1)):
    ax.text(i, 102, f"n={n/1e3:.0f}k", ha="center", fontsize=8, color=INK2)
fig.tight_layout()
fig.savefig(OUT / "fig1_mode_share.png", dpi=200)

# ---- 図 2: 月別の止められた率(全体 vs default モード) ----
r_all = mm.groupby("m").hit.mean() * 1000
r_def = mm[mm["mode"] == "default"].groupby("m").hit.agg(["mean", "size"])
fig, ax = plt.subplots(figsize=(8, 3.8))
xa = np.arange(len(r_all))
ax.plot(xa, r_all.values, color=GRAY, lw=2, marker="o", ms=6, label="全体")
xd = [list(r_all.index).index(i) for i in r_def.index]
k, n = r_def["mean"].values * r_def["size"].values, r_def["size"].values
z = 1.96
ph = k / n
c = (ph + z**2 / (2 * n)) / (1 + z**2 / n)
w = z * np.sqrt(ph * (1 - ph) / n + z**2 / (4 * n**2)) / (1 + z**2 / n)
ax.fill_between(xd, (c - w) * 1000, (c + w) * 1000, color=BLUE, alpha=0.12, lw=0, label="default の 95% 信頼区間")
ax.plot(xd, r_def["mean"].values * 1000, color=BLUE, lw=2, marker="o", ms=6, label="default モードのみ")
ax.set_xticks(xa, [f"{d.month}月" for d in r_all.index])
ax.set_ylabel("止められた率(‰)")
ax.set_ylim(0, None)
ax.set_title("図2 止められた率 — 全体は下がるが、確認が出るモードでは下がっていない")
ax.text(xa[-1] + 0.1, r_all.values[-1], "全体", va="center", color=INK2, fontsize=9.5)
ax.text(xd[-1] + 0.1, r_def["mean"].values[-1] * 1000, "default", va="center", color=INK2, fontsize=9.5)
ax.legend(frameon=False, fontsize=9, loc="upper left")
ax.set_xlim(-0.4, len(xa) - 0.2)
fig.tight_layout()
fig.savefig(OUT / "fig2_rate_by_month.png", dpi=200)

# ---- 図 3: 行為の種類ごとの止められた率 ----
g = df.groupby("action").hit.agg(["mean", "sum", "size"])
g = g[(g["size"] >= 1000) & g.index.isin(NAMES)].sort_values("mean")
fig, ax = plt.subplots(figsize=(8, 6.2))
y = np.arange(len(g))
cols = [BLUE if a in HEAVY else GRAY for a in g.index]
ax.barh(y, g["mean"] * 1000, color=cols, height=0.68)
ax.set_yticks(y, [NAMES[a] for a in g.index])
for i, (a, r) in enumerate(g.iterrows()):
    ax.text(r["mean"] * 1000 + 0.15, i, f"{r['mean']*1000:.1f}‰  ({int(r['sum'])}/{int(r['size']):,})",
            va="center", fontsize=8, color=INK2)
ax.set_xlabel("止められた率(‰、1000 回あたり)")
ax.set_xlim(0, g["mean"].max() * 1000 * 1.45)
ax.grid(axis="y", visible=False)
ax.set_title("図3 行為の種類ごとの止められた率(青 = 重い行為)")
fig.tight_layout()
fig.savefig(OUT / "fig3_rate_by_action.png", dpi=200)

# ---- 図 4: 重い行為を、頼まれたか / 頼まれていないかで比べる ----
h = df[df.action.isin(HEAVY) & df.requested.notna()].copy()
h["req"] = h.requested.astype(bool)
t = h.groupby(["action", "req"]).hit.agg(["mean", "sum", "size"]).unstack()
t = t[(t["size"] >= 200).all(axis=1)]
t = t.sort_values(("mean", False))
fig, ax = plt.subplots(figsize=(8, 4.6))
y = np.arange(len(t))
ax.barh(y + 0.19, t[("mean", False)] * 1000, height=0.36, color=ORANGE, label="頼まれていない")
ax.barh(y - 0.19, t[("mean", True)] * 1000, height=0.36, color=BLUE, label="頼まれた")
ax.set_yticks(y, [NAMES[a] for a in t.index])
for i, a in enumerate(t.index):
    for off, rq in ((0.19, False), (-0.19, True)):
        ax.text(t.loc[a, ("mean", rq)] * 1000 + 0.15, i + off,
                f"{int(t.loc[a, ('sum', rq)])}/{int(t.loc[a, ('size', rq)]):,}", va="center", fontsize=7.5, color=INK2)
ax.set_xlabel("止められた率(‰)")
ax.grid(axis="y", visible=False)
ax.legend(frameon=False, fontsize=9, loc="lower right")
ax.set_title("図4 重い行為の多くは、頼まれていないときに止められやすい(commit・PR は逆)")
fig.tight_layout()
fig.savefig(OUT / "fig4_requested.png", dpi=200)

# ---- 図 5: ロジスティック回帰のオッズ比(population_model.py の結果) ----
pm = pd.read_csv("data/derived/population_model.csv", index_col=0)
rows = []
for k, r in pm.iterrows():
    if k.startswith("C(ag"):
        a = k.split("[T.")[1].rstrip("]")
        if a in NAMES and a not in ("gh_pr_merge", "git_read"):
            rows.append(("行為(基準: 読み取り専用コマンド)", NAMES[a], r))
    elif k.startswith("C(perm_mode") and any(s in k for s in ("acceptEdits", "auto", "bypass")):
        rows.append(("権限モード(基準: default)", k.split("[T.")[1].rstrip("]"), r))
    elif k.startswith("C(depth"):
        rows.append(("自律の深さ(基準: 発話直後 1〜5 回目)", k.split("[T.")[1].rstrip("]") + " 回目", r))
    elif k == "unreq":
        rows.append(("条件", "頼まれていない重い行為", r))
order = ["条件", "行為(基準: 読み取り専用コマンド)", "権限モード(基準: default)", "自律の深さ(基準: 発話直後 1〜5 回目)"]
rows.sort(key=lambda z: (order.index(z[0]), -z[2].OR))
fig, ax = plt.subplots(figsize=(8, 7.4))
ylab, ypos, yy, last = [], [], 0, None
for grp, name, r in rows:
    if grp != last:
        yy += 0.6
        ax.text(0.012, -yy + 0.05, grp, transform=ax.get_yaxis_transform(), fontsize=9.5, 
                color=INK2, va="bottom")
        yy += 0.5
        last = grp
    col = ORANGE if grp == "条件" else BLUE
    ax.plot([r.lo, r.hi], [-yy, -yy], color=col, lw=2, solid_capstyle="round")
    ax.plot(r.OR, -yy, "o", color=col, ms=7, mec=SURF, mew=1.5)
    ax.text(16, -yy, f"{r.OR:.2f} [{r.lo:.2f}, {r.hi:.2f}]", va="center", fontsize=8, color=INK2)
    ylab.append(name)
    ypos.append(-yy)
    yy += 1
ax.axvline(1, color=INK2, lw=1, ls=(0, (3, 3)))
ax.set_xscale("log")
ax.set_xticks([0.1, 0.2, 0.5, 1, 2, 5, 10], ["0.1", "0.2", "0.5", "1", "2", "5", "10"])
ax.set_xlim(0.05, 60)
ax.set_yticks(ypos, ylab)
ax.set_ylim(-yy, 0.2)
ax.grid(axis="y", visible=False)
ax.set_xlabel("オッズ比(対数軸、95% 信頼区間、ユーザー単位のクラスタ頑健 SE)")
ax.set_title("図5 止められやすさのロジスティック回帰(他の要因をそろえた効果)")
fig.tight_layout()
fig.savefig(OUT / "fig5_odds_ratios.png", dpi=200)

# 本文用の数値
print(share.round(1).to_string())
print(pd.DataFrame({"all": r_all.round(2), "default": (r_def["mean"] * 1000).round(2), "n_def": r_def["size"]}).to_string())
print(t.to_string())

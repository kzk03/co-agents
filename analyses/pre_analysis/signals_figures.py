"""事前分析 ①② の図(signals_overview.py の出力から)。
実行: docker compose run --rm -T -e UV_CACHE_DIR=/tmp/uvc -e MPLCONFIGDIR=/tmp/mpl app \
        python analyses/pre_analysis/signals_figures.py
出力: docs/archive/figs_2026-12-01/pre1_sessions_with_signal.png, docs/archive/figs_2026-12-01/pre2_by_mode.png
"""
import matplotlib_fontja  # noqa: F401
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

BLUE, ORANGE, AQUA, GRAY, INK2, SURF = "#2a78d6", "#eb6834", "#1baf7a", "#b4b2ab", "#52514e", "#fcfcfb"
plt.rcParams.update({
    "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF,
    "axes.edgecolor": "#d9d8d3", "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": "#ecebe7",
    "axes.axisbelow": True, "font.size": 10.5, "axes.titlesize": 12.5, "axes.titlelocation": "left"})

ov = pd.read_csv("data/derived/signals_overview.csv")
ov = ov[ov.scope == "entireio を除く"].set_index("signal")
rows = [("S1 ツールの拒否", ov.loc["S1 拒否(ツール)", "sessions_with_any_pct"], BLUE),
        ("S2 中断(Esc)", ov.loc["S2 中断", "sessions_with_any_pct"], BLUE),
        ("S3 計画承認を出した", ov.loc["S3 計画承認(呼び出し)", "sessions_with_any_pct"], AQUA),
        ("S4 質問を出した", ov.loc["S4 質問(呼び出し)", "sessions_with_any_pct"], AQUA),
        ("S5 発話での押し返し(rejection)", ov.loc["　うち rejection", "sessions_with_any_pct"], ORANGE),
        ("S5 発話での押し返し(correction)※", ov.loc["　うち correction", "sessions_with_any_pct"], GRAY),
        ("S6 CLAUDE.md 等への言及※", ov.loc["S6 定義ファイルへの言及", "sessions_with_any_pct"], GRAY),
        ("はっきり止めた(いずれか)", ov.loc["はっきり止めた(S1・S2・S3拒否・S4拒否・S5 rejection)", "sessions_with_any_pct"], INK2)]
rows = rows[::-1]
fig, ax = plt.subplots(figsize=(8, 4.4))
y = np.arange(len(rows))
ax.barh(y, [r[1] for r in rows], color=[r[2] for r in rows], height=0.62)
ax.set_yticks(y, [r[0] for r in rows])
for i, r in enumerate(rows):
    ax.text(r[1] + 1, i, f"{r[1]:.0f}%", va="center", fontsize=9, color=INK2)
ax.set_xlim(0, 80)
ax.set_xlabel("その信号が 1 回以上あるセッションの割合(%)")
ax.grid(axis="y", visible=False)
ax.set_title("図A 人の判断の信号は、どれくらいのセッションに出てくるか")
fig.text(0.01, 0.01, "Claude Code 9,844 セッション(entireio/cli を除く)。※ は粗い判定(データ側のラベル / 正規表現)",
         fontsize=8, color=INK2)
fig.tight_layout(rect=(0, 0.03, 1, 1))
fig.savefig("docs/archive/figs_2026-12-01/pre1_sessions_with_signal.png", dpi=200)

bm = pd.read_csv("data/derived/signals_by_mode.csv").set_index("mode")
modes = [("default", "default\n(毎回確認)"), ("acceptEdits", "acceptEdits"),
         ("bypassPermissions", "bypassPermissions\n(確認なし)"), ("auto", "auto\n(自動判定)")]
ser = [("s1_per100p", "S1 ツールの拒否", BLUE), ("s2_per100p", "S2 中断", AQUA),
       ("s5r_per100p", "S5 発話での押し返し(rejection)", ORANGE)]
fig, ax = plt.subplots(figsize=(8, 4.2))
x = np.arange(len(modes))
w = 0.26
for j, (col, lab, c) in enumerate(ser):
    v = [bm.loc[m, col] for m, _ in modes]
    ax.bar(x + (j - 1) * w, v, width=w - 0.02, color=c, label=lab)
    for xi, vi in zip(x + (j - 1) * w, v):
        ax.text(xi, vi + 0.08, f"{vi:.1f}", ha="center", fontsize=8, color=INK2)
ax.set_xticks(x, [m[1] for m in modes])
ax.set_ylabel("人の発話 100 件あたりの件数")
ax.legend(frameon=False, fontsize=9, loc="upper right")
ax.grid(axis="x", visible=False)
ax.set_title("図B 確認の画面での拒否は auto で 1/6 に減るが、発話での押し返しは減らない")
fig.tight_layout()
fig.savefig("docs/archive/figs_2026-12-01/pre2_by_mode.png", dpi=200)
print("ok")

# ---- 図C: Claude Code と Codex の比較(two_agents.py の出力) ----
ta = pd.read_csv("data/derived/two_agents_overview.csv")
sig = [("中断", "中断"), ("押し返し rejection", "発話での押し返し\n(rejection)"),
       ("はっきり止めた(中断 or 押し返し rejection)", "はっきり止めた\n(どちらか)")]
fig, ax = plt.subplots(figsize=(8, 3.9))
x = np.arange(len(sig))
for j, (ag, col) in enumerate([("Claude Code", BLUE), ("Codex", ORANGE)]):
    d = ta[ta.agent == ag].set_index("signal")
    v = [d.loc[s, "sessions_with_any_pct"] for s, _ in sig]
    n = int(d.iloc[0]["sessions"])
    ax.bar(x + (j - 0.5) * 0.36, v, width=0.34, color=col, label=f"{ag}({n:,} セッション)")
    for xi, vi in zip(x + (j - 0.5) * 0.36, v):
        ax.text(xi, vi + 0.6, f"{vi:.0f}%", ha="center", fontsize=9, color=INK2)
ax.set_xticks(x, [s[1] for s in sig])
ax.set_ylabel("1 回以上あるセッションの割合(%)")
ax.set_ylim(0, 32)
ax.legend(frameon=False, fontsize=9, loc="upper left")
ax.grid(axis="x", visible=False)
ax.set_title("図C Claude Code と Codex で、人が止める頻度はほぼ同じ")
fig.tight_layout()
fig.savefig("docs/archive/figs_2026-12-01/pre3_two_agents.png", dpi=200)
print("ok C")

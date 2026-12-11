"""主張 128・129 の図: 止めるファイル編集はセッションの序盤に集中する。

数字の出どころは data/derived/position_effect.csv(台帳 主張 129)と
data/derived/position_within.csv(同じセッションの中の値)。ここでは計算し直さない。
出力: docs/figs/paper/fig_position_effect.png
実行: docker compose run --rm -T app python tools/fig_position_effect.py
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

plt.rcParams["font.family"] = ["DejaVu Sans"]
d = pd.read_csv("data/derived/position_effect.csv").set_index("行為")
L = ["1-10(permil)", "10-32(permil)", "32-100(permil)", "100-316(permil)", "316+(permil)"]
X = ["1-10", "10-32", "32-100", "100-316", "316+"]
SER = [("file_edit", "file_edit (19.3x)", "#1f77b4", "o", "-", 2.2),
       ("test_build", "test_build (7.1x)", "#2ca02c", "s", "-", 2.0),
       ("run", "run (1.0x)", "#999999", "^", "--", 1.4),
       ("git_read", "git_read (0.9x)", "#bbbbbb", "v", "--", 1.4),
       ("git_push", "git_push (0 in first 10)", "#d62728", "D", ":", 1.6)]

fig, ax = plt.subplots(figsize=(6.6, 4.1))
for key, lab, col, mk, ls, lw in SER:
    if key not in d.index:
        continue
    y = d.loc[key, L].astype(float).values
    ax.plot(range(5), y, marker=mk, ls=ls, color=col, label=lab, lw=lw, ms=6)
ax.set_xticks(range(5))
ax.set_xticklabels(X)
ax.set_xlabel("Position of the call within the session (n-th call)")
ax.set_ylabel("Human stops per 1,000 calls")
ax.set_ylim(bottom=0)
ax.grid(axis="y", alpha=0.3, lw=0.6)
ax.legend(frameon=False, fontsize=9, loc="upper right")
# 2026-12-11: 素の率だけだと図が 19 倍に見える。主張 128・129 の「同じセッションの中」の値も併記する。
ax.text(0.015, 0.03,
        "Raw rates. Within sessions that have file_edit in both bands,\n"
        "the early-vs-late gap is +43.2 per 1,000 [3.7, 82.6] (claim 128/129).",
        transform=ax.transAxes, fontsize=7.5, color="#555555", va="bottom")
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig("docs/figs/paper/fig_position_effect.png", dpi=200)
print("docs/figs/paper/fig_position_effect.png を書いた")

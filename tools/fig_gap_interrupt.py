"""主張 115 の図: 間が長いほど人が割り込む(中断・2 つ前の間・負の対照)。

数字の出どころは data/derived/gap_interrupt.csv(台帳 主張 115)。ここでは計算し直さない。
出力: docs/figs/paper/fig_gap_interrupt.png
実行: docker compose run --rm -T app python tools/fig_gap_interrupt.py
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

plt.rcParams["font.family"] = ["DejaVu Sans"]
d = pd.read_csv("data/derived/gap_interrupt.csv")
L = ["0-5 秒", "5-30", "30-120", "120-600", "600+"]
X = ["0-5s", "5-30s", "30-120s", "2-10min", ">10min"]
SER = [("直前の段 / 中断", "Gap before the call", "#1f77b4", "o", "-"),
       ("2つ前の段 / 中断", "Gap two calls back", "#2ca02c", "s", "-"),
       ("直前の段 / 中断_偽", "Placebo (shuffled marker)", "#999999", "^", "--")]

fig, ax = plt.subplots(figsize=(6.4, 4.0))
for key, lab, col, mk, ls in SER:
    g = d[d.切り口 == key].set_index("段").reindex(L)
    y = g["中断される率(permil)"].values
    lo, hi = g["95%下"].values, g["95%上"].values
    ax.plot(range(5), y, marker=mk, ls=ls, color=col, label=lab, lw=1.8, ms=6)
    ax.fill_between(range(5), lo, hi, color=col, alpha=0.13, lw=0)
ax.set_xticks(range(5))
ax.set_xticklabels(X)
ax.set_xlabel("Idle gap before the tool call")
ax.set_ylabel("Human interruptions per 1,000 calls")
ax.set_ylim(bottom=0)
ax.grid(axis="y", alpha=0.3, lw=0.6)
ax.legend(frameon=False, fontsize=9, loc="upper left")
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig("docs/figs/paper/fig_gap_interrupt.png", dpi=200)
print("docs/figs/paper/fig_gap_interrupt.png を書いた")

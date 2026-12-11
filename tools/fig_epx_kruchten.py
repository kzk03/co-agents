"""主張 97 の図: 人がエージェントの md に残せと言う判断の型は、設計文書の分布と逆。

数字の出どころは docs/results/claims.md の主張 97(ここでは計算し直さない):
  本研究(人がエージェントに残せと言ったもの、N2+N3 の population): E 48% / P 36% / X 16%
  Kruchten (2004) が設計文書で報告した分布:                        E 27% / P  8% / X 65%
出力: docs/figs/paper/fig_epx_kruchten.png
実行: docker compose run --rm -T app python tools/fig_epx_kruchten.py
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

plt.rcParams["font.family"] = ["DejaVu Sans"]
CATS = ["Executive\n(who decides, how to proceed)",
        "Property\n(rules, constraints)",
        "Existence\n(what exists / is banned)"]
OURS = [48, 36, 16]
KRU = [27, 8, 65]

x = np.arange(len(CATS))
w = 0.38
fig, ax = plt.subplots(figsize=(6.8, 4.0))
b1 = ax.bar(x - w / 2, OURS, w, label="Agent md (this study, n=80 read)", color="#1f77b4")
b2 = ax.bar(x + w / 2, KRU, w, label="Architecture docs (Kruchten 2004)", color="#bbbbbb")
for b in list(b1) + list(b2):
    ax.annotate(f"{b.get_height():.0f}%", (b.get_x() + b.get_width() / 2, b.get_height()),
                ha="center", va="bottom", fontsize=9)
ax.set_xticks(x)
ax.set_xticklabels(CATS, fontsize=9)
ax.set_ylabel("Share of decisions (%)")
ax.set_ylim(0, 75)
ax.grid(axis="y", alpha=0.3, lw=0.6)
ax.legend(frameon=False, fontsize=9)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig("docs/figs/paper/fig_epx_kruchten.png", dpi=200)
print("docs/figs/paper/fig_epx_kruchten.png を書いた")

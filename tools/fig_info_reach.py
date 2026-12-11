"""主張 134・135 の図: 人が名指しする物は、ほぼすべて直前にエージェントの画面に出ていた。

数字の出どころは台帳(主張 134: data/derived/info_reachable_view.csv、
主張 135: data/derived/info_recency_items.csv と info_recency_ctl.csv)。ここでは計算し直さない。
出力: docs/figs/paper/fig_info_reach.png
実行: docker compose run --rm -T app python tools/fig_info_reach.py
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

plt.rcParams["font.family"] = ["DejaVu Sans"]
fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.4, 3.9), gridspec_kw={"width_ratios": [1, 1.25]})

# 左: 人が名指しした物はエージェントの視野にあったか(file_path/command だけ 対 実際に見たテキスト)
lab = ["file paths &\ncommands only\n(claim 133)", "what the agent\nactually saw\n(claim 134)"]
inview = [79.4, 97.6]
out = [20.6, 2.4]
x = np.arange(2)
a1.bar(x, inview, 0.56, color="#1f77b4", label="in the agent's own view")
a1.bar(x, out, 0.56, bottom=inview, color="#d62728", label="never seen (human-only)")
for i, (v1, v2) in enumerate(zip(inview, out)):
    a1.text(i, v1 / 2, f"{v1}%", ha="center", va="center", color="w", fontsize=11, fontweight="bold")
    a1.text(i, v1 + v2 / 2 + (3 if v2 < 6 else 0), f"{v2}%", ha="center",
            va="center", color="#d62728" if v2 < 6 else "w", fontsize=10, fontweight="bold")
a1.set_xticks(x)
a1.set_xticklabels(lab, fontsize=8.5)
a1.set_ylim(0, 108)
a1.set_ylabel("share of the 126 named things (%)")
a1.set_title("What humans name is already on screen", fontsize=10.5)
a1.legend(fontsize=7.8, loc="lower center", framealpha=.9)
a1.spines[["top", "right"]].set_visible(False)

# 右: 最後に画面に出てから止めまでの距離(本物 対 時刻をずらした対照)
d = pd.read_csv("data/derived/info_recency_items.csv").行の数.values
c = pd.read_csv("data/derived/info_recency_ctl.csv").行の数.values
g = np.arange(0, 41)
a2.plot(g, [(d <= k).mean() * 100 for k in g], "-o", ms=3.4, lw=2.2, color="#1f77b4",
        label=f"actual stops (n={len(d)}), median 3 rows")
a2.plot(g, [(c <= k).mean() * 100 for k in g], "--", lw=1.8, color="#999999",
        label="stop time shuffled within session, median 11.9")
a2.axvline(5, color="#cccccc", lw=1, zorder=0)
a2.annotate("57.1% vs 37.3%\nwithin 5 rows", xy=(5, 57.1), xytext=(13, 40),
            fontsize=8.5, arrowprops=dict(arrowstyle="->", color="#555555", lw=1))
a2.set_xlabel("rows of agent output between the last sighting and the stop")
a2.set_ylabel("cumulative share (%)")
a2.set_title("And it was on screen moments ago", fontsize=10.5)
a2.set_ylim(0, 100)
a2.legend(fontsize=7.8, loc="lower right", framealpha=.9)
a2.spines[["top", "right"]].set_visible(False)

fig.tight_layout()
fig.savefig("docs/figs/paper/fig_info_reach.png", dpi=200)
print("docs/figs/paper/fig_info_reach.png を書いた")

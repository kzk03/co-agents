"""主張 143 の図: 人が止める場所と、後で手戻りが起きる場所はずれている。

数字の出どころは data/derived/watch_vs_rework.csv(台帳 主張 143)。ここでは計算し直さない。
出力: docs/figs/paper/fig_watch_vs_rework.png
実行: docker compose run --rm -T app python tools/fig_watch_vs_rework.py
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

plt.rcParams["font.family"] = ["DejaVu Sans"]
d = pd.read_csv("data/derived/watch_vs_rework.csv")
X = d["位置"].tolist()
x = np.arange(len(X))
fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.6, 3.9), gridspec_kw={"width_ratios": [1.25, 1]})

w = 0.27
a1.bar(x - w, d["止めの割合(%)"], w, color="#d62728", label="where humans stop (n=276)")
a1.bar(x, d["手戻りの割合(%)"], w, color="#1f77b4", label="where rework later happens (52,268 lines)")
a1.bar(x + w, d["呼び出しの割合(%)"], w, color="#cccccc", label="all file edits (226,845)")
a1.set_xticks(x)
a1.set_xticklabels(X)
a1.set_xlabel("position of the file edit within the session (calls)")
a1.set_ylabel("share of each total (%)")
a1.set_title("Humans watch the opening; rework happens later", fontsize=10.5)
a1.set_ylim(0, 45)
a1.legend(fontsize=7.6, framealpha=.95, loc="upper center", ncol=1)
a1.spines[["top", "right"]].set_visible(False)

e = d["止め−手戻り(pt)"].values
lo = e - d["95%下"].values
hi = d["95%上"].values - e
a2.errorbar(e, x, xerr=[lo, hi], fmt="o", color="#d62728", ms=6, capsize=3, lw=1.6)
a2.axvline(0, color="#888888", lw=1)
a2.plot(d["[参考] 呼び出し−手戻り(pt)"], x, "s", color="#bbbbbb", ms=5, label="all file edits − rework")
a2.set_yticks(x)
a2.set_yticklabels(X)
a2.invert_yaxis()
a2.set_xlabel("stops − rework (percentage points)")
a2.set_title("Mismatch, with 95% intervals", fontsize=10.5)
a2.legend(fontsize=7.6, loc="lower right", framealpha=.9)
a2.spines[["top", "right"]].set_visible(False)
a2.annotate("+17.5pt", xy=(e[0], 0), xytext=(e[0] - 11, 0.55), fontsize=8.5, color="#d62728")

fig.tight_layout()
fig.savefig("docs/figs/paper/fig_watch_vs_rework.png", dpi=200)
print("docs/figs/paper/fig_watch_vs_rework.png を書いた")

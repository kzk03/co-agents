"""報告用の図: 行為ごとの「止められる頻度」(左)と「止めた後どうなったか」(右)を、同じ行為の並びで横に並べる。

入力: data/derived/viz/veto_rate_by_group.json(analyses/viz_summary.py)、data/derived/rq1_label_by_action.csv(analyses/rq1/rq1.py)
出力: docs/mtg/figs/12-2_freq_meaning.png
実行: docker compose run --rm -T -e MPLCONFIGDIR=/tmp/mpl app python analyses/viz/fig_freq_meaning.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import INK2, LABEL_COLOR, plt  # noqa: E402

OUT = Path("docs/mtg/figs")
OUT.mkdir(parents=True, exist_ok=True)
rate = pd.DataFrame(json.load(open("data/derived/viz/veto_rate_by_group.json"))).set_index("grp")
mix = pd.read_csv("data/derived/rq1_label_by_action.csv").set_index("grp")
keep = [g for g in rate.sort_values("rate", ascending=False).index if g in mix.index and mix.loc[g, "n"] >= 40]
rate, mix = rate.loc[keep], mix.loc[keep]
LABS = ["やめさせた", "確認してから通した", "直させた"]

fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.5, 0.5 * len(keep) + 1.6), sharey=True,
                             gridspec_kw={"width_ratios": [1, 1.25], "wspace": 0.08})
y = np.arange(len(keep))[::-1]
a1.barh(y, rate.rate, color="#8f8d86", height=0.6)
a1.errorbar(rate.rate, y, xerr=[rate.rate - rate.lo, rate.hi - rate.rate], fmt="none", ecolor=INK2, lw=1)
for yy, r in zip(y, rate.rate):
    a1.text(r + 0.3, yy + 0.25, f"{r:.1f}", fontsize=9, color=INK2)
a1.set_yticks(y, keep)
a1.set_xlabel("1000 回の呼び出しのうち止められた回数(横線は 95% 区間)")
a1.set_title("どれだけ止められるか", fontsize=12)
a1.grid(axis="y", visible=False)

left = np.zeros(len(keep))
for lab in LABS:
    v = mix[lab].to_numpy()
    a2.barh(y, v, left=left, color=LABEL_COLOR[lab], height=0.6, edgecolor="white", linewidth=1.5, label=lab)
    for yy, l, w in zip(y, left, v):
        if w >= 12:
            a2.text(l + w / 2, yy, f"{w:.0f}", ha="center", va="center", fontsize=9, color="white")
    left += v
for yy, n in zip(y, mix.n):
    a2.text(101.5, yy, f"n={int(n)}", va="center", fontsize=8.5, color=INK2)
a2.set_xlim(0, 112)
a2.set_xlabel("止められた後の行動の割合(%、止めた後の会話 3 往復)")
a2.set_title("止められた後にどうなったか", fontsize=12)
a2.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.45, -0.13), frameon=False, fontsize=9.5)
a2.grid(axis="y", visible=False)
fig.savefig(OUT / "12-2_freq_meaning.png")
print("図:", OUT / "12-2_freq_meaning.png")

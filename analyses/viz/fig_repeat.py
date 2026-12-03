"""図: 行為ごとの繰り返しの倍率(前に同じ行為を止めた人 ÷ 別の行為だけ止めた人)。行為だけそろえた値と、モデルまでそろえた値。
入力: data/derived/repeat_by_action_model.csv(analyses/repeat/repeat_strata_model.py)
出力: docs/figs/paper/repeat_by_action.png
実行: docker compose run --rm -T -e MPLCONFIGDIR=/tmp/mpl app python analyses/viz/fig_repeat.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import BLUE, GRAY, INK2, plt  # noqa: E402

d = pd.read_csv("data/derived/repeat_by_action_model.csv")
order = ["テスト・ビルド", "commit", "ファイル編集", "push", "サブエージェントの起動", "実行", "読み取り"]
fig, ax = plt.subplots(figsize=(7.5, 4))
y = np.arange(len(order))[::-1]
for k, (s, col, off) in enumerate([("行為だけ", GRAY, 0.17), ("行為 × モデル", BLUE, -0.17)]):
    x = d[d.そろえるもの == s].set_index("行為").reindex(order)
    ax.errorbar(x.倍率, y + off, xerr=[x.倍率 - x.下限, x.上限 - x.倍率], fmt="o", color=col, ecolor=col, elinewidth=1.4,
                capsize=0, ms=6, label=("行為の違いだけそろえる" if s == "行為だけ" else "使っているモデルもそろえる"))
ax.axvline(1, color=INK2, lw=1, ls="--")
ax.set_xscale("log")
ax.set_xticks([0.5, 1, 2, 4, 8], ["0.5", "1", "2", "4", "8"])
ax.set_yticks(y, order)
ax.set_xlabel("後のセッションでまた止める率の倍率(前に同じ行為を止めた人 ÷ 別の行為だけ止めた人)")
ax.set_title("同じ人は同じ行為をまた止めるか")
ax.legend(frameon=False, fontsize=9, loc="lower right")
ax.grid(axis="y", visible=False)
Path("docs/figs/paper").mkdir(parents=True, exist_ok=True)
fig.savefig("docs/figs/paper/repeat_by_action.png")
print("図: docs/figs/paper/repeat_by_action.png")

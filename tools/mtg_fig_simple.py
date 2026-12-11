"""
MTG 報告用の、ごく単純な 2 グループ比較図(docs/mtg/<M-D>/figs/ に置く)。
元の数字は docs/results/claims.md・data/derived/oversight_hazard_calib.csv・parallel_budget_table.csv から。
再現: docker compose run --rm -T -e MPLCONFIGDIR=/tmp/mpl app python tools/mtg_fig_simple.py
出力: docs/mtg/12-9/figs/fig_hazard_simple.png・fig_parallel_simple.png
"""
import sys
from pathlib import Path

sys.path.insert(0, "lib")
from plotstyle import plt, BLUE, ORANGE  # noqa: E402

OUT = Path("docs/mtg/12-9/figs")
OUT.mkdir(parents=True, exist_ok=True)


def two_bar(ax, labels, values, title, fmt):
    bars = ax.bar(labels, values, color=[BLUE, ORANGE], width=0.5)
    for b, v in zip(bars, values):
        ax.text(b.get_x() + b.get_width() / 2, v, fmt.format(v), ha="center", va="bottom", fontsize=11)
    ax.set_title(title)
    ax.set_ylim(0, max(values) * 1.3)


# 図1: 失敗しにくいと見分けた場面・失敗しやすいと見分けた場面
fig, ax = plt.subplots(1, 2, figsize=(7.5, 3.3))
labels1 = ["起きにくいと\n見分けた場面", "起きやすいと\n見分けた場面"]
two_bar(ax[0], labels1, [5.0, 73.4], "実際に失敗した割合(%)", "{:.0f}%")
two_bar(ax[1], labels1, [1.52, 0.93], "エージェントが拒否された回数\n(1000回あたり)", "{:.1f}")
fig.suptitle("「失敗しやすい場面」を見分けられても、人はそこで多く拒否してはいない", fontsize=12)
fig.tight_layout()
fig.savefig(OUT / "fig_hazard_simple.png")
plt.close(fig)
print("fig_hazard_simple.png")

# 図2: 1 本だけ動かしているとき・複数本同時に動かしているとき
fig, ax = plt.subplots(1, 2, figsize=(7.5, 3.3))
labels2 = ["1 本だけ\n動かしているとき", "2〜3 本同時に\n動かしているとき"]
two_bar(ax[0], labels2, [1.14, 1.91], "人が発言・停止した回数\n(10分あたり)", "{:.1f}")
two_bar(ax[1], labels2, [14.7, 31.1], "エージェントへの呼び出し回数\n(10分あたり)", "{:.1f}")
fig.suptitle("同時に動かす本数が増えると、エージェントへの呼び出しの方が\n人の発言・停止より速く増える", fontsize=12)
fig.tight_layout()
fig.savefig(OUT / "fig_parallel_simple.png")
plt.close(fig)
print("fig_parallel_simple.png")

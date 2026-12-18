"""再実行の条件ごとに、人がやり直させた向きに動いた割合(sonnet、118 対)の図(主張 262・263・274・275・277)。

数字は judged_sonnet.parquet の条件ごとの human の平均(judge.py の表と同じ数え方)で、台帳の値と同じもの。
出力: docs/figs/paper/rq1eval_conditions.png
再現: docker compose run --rm -T -e MPLCONFIGDIR=/tmp/mpl app python analyses/rq1eval_rerun/fig_conditions.py
"""
import sys

import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import plt, BLUE, ORANGE, GRAY  # noqa: E402

j = pd.read_parquet("data/derived/rq1eval_rerun/judged_sonnet.parquet")
# 台帳と同じく、形が崩れた出力も「動かなかった」として数える(judge.py の条件ごとの表と同じ)
r = j.groupby("cond").human.apply(lambda s: s.astype(float).mean())
rows = [("c", "何も渡さない", GRAY), ("b", "対照の違い(メモ)", GRAY),
        ("d", "人の言葉(メモ)", BLUE), ("a", "取り出した判断(メモ)", BLUE), ("g", "取り出した判断(メモ・末尾)", BLUE),
        ("h", "人の言葉(人の発話)", ORANGE), ("f", "取り出した判断(人の発話)", ORANGE)]
fig, ax = plt.subplots(figsize=(8, 4.6))
y = range(len(rows))
v = [r[c] * 100 for c, _, _ in rows]
ax.barh(list(y), v, color=[c for _, _, c in rows], height=0.6)
for i, x in zip(y, v):
    ax.text(x + 1, i, f"{x:.0f}%", va="center", fontsize=12)
ax.set_yticks(list(y))
ax.set_yticklabels([n for _, n, _ in rows], fontsize=12)
ax.set_xlim(0, 80)
ax.set_xlabel("人がやり直させた向きに動いた割合(118 対)", fontsize=12)
ax.set_title("同じ中身でも、人の発話として渡すと従われる(sonnet)", fontsize=13)
fig.tight_layout()
fig.savefig("docs/figs/paper/rq1eval_conditions.png", dpi=200)
print({c: round(x, 1) for (c, _, _), x in zip(rows, v)})

"""2026-12-17: sample.py の 100 件に Claude が付けた分け(全部/一部/出ない/別のこと)を数える。

分けの定義は sample.py の docstring。一部はさらに 2 つに分けた:
  指す: 言葉が「this」「it」「release」「these 2 videos」のように案の中の物を指していて、案が無いと何のことか分からない
  不具合: 言葉が「まだ失敗している」「重なる」のように問題を言うだけで、何に変えるかは言っていない
再現手順
  docker compose run --rm -T app python analyses/words_alone/tally.py
"""
import numpy as np
import pandas as pd

L = {"全部": [1, 4, 5, 6, 10, 11, 12, 14, 18, 19, 21, 24, 28, 30, 32, 37, 39, 40, 41, 44, 45, 46, 51, 54, 55, 56, 57, 60, 61, 62,
            63, 64, 65, 67, 68, 70, 71, 72, 77, 79, 82, 83, 88, 89, 90, 93, 94, 97, 98, 99, 100],
     "一部:指す": [2, 20, 22, 25, 27, 33, 34, 42, 43, 47, 52, 66, 75, 76, 78, 80, 85, 95, 96],
     "一部:不具合": [7, 15, 36, 38, 49, 59, 86],
     "出ない": [35, 91],
     "別のこと": [3, 8, 9, 13, 16, 17, 23, 26, 29, 31, 48, 50, 53, 58, 69, 73, 74, 81, 84, 87, 92]}
lab = {i: k for k, v in L.items() for i in v}
assert sorted(lab) == list(range(1, 101)), "抜けか重複"
s = pd.read_csv("data/derived/audit_samples/words_alone_with_proposals.tsv", sep="\t")
s["label"] = s.id.map(lab)
s.to_csv("data/derived/audit_samples/words_alone_labels.tsv", sep="\t", index=False)
print(s.label.value_counts().to_string())
t = s[s.label != "別のこと"]
need = t.label.isin(["一部:指す", "一部:不具合", "出ない"]).values
rng = np.random.default_rng(0)
bs = [need[rng.integers(0, len(need), len(need))].mean() for _ in range(5000)]
print(f"差を指す止め {len(t)} 件のうち、言葉だけでは中身が分からない {need.sum()} 件 = {need.mean():.1%} "
      f"[{np.percentile(bs, 2.5):.1%}, {np.percentile(bs, 97.5):.1%}]")
print(s.groupby("kind").label.value_counts().unstack(fill_value=0).to_string())

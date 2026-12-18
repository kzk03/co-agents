"""T1-3 参照が空で突き合わせも何も出さなかった対を読む(2026-12-15、トラック 1)。

背景: 再現率の分母は「参照のある対」だけ。参照が空の対(340 対中 182)に、本当は差の要素を指していた対(参照の付け漏れ)や、
  差の外の物について判断を言っている対がどれだけあるかは読んでいなかった。
何をしたか: dump.py の 40 対(seed 103、人 92 のうちから)を Claude が言葉と差の要素だけ見て読み、3 つに分けた。
  付け漏れ   : 言葉が差の要素を名前か意味で指していた(あいまいなものも含める、上限の見積もり)
  差の外の判断 : 判断(する・するな・こうしろ)を言っているが、その対象が差の要素に無い(「skip compilation」「no eslint. its biome」「ne push pas」)
  判断なし   : 続けて・質問・状況の報告・貼り付け・感情
データ: data/derived/storyB_t1_negatives.parquet
出力: data/derived/storyB_t1_negatives_read.csv
再現: docker compose run --rm -T app python analyses/storyB_t1_negatives/dump.py → docker compose run --rm -T app python analyses/storyB_t1_negatives/read.py
"""
import numpy as np
import pandas as pd

LAB = {"付け漏れ": [27, 39],  # 27 「the application is already opened」↔ 新 install:app、39 「runewidth」↔ /tmp/rwtest(どちらもあいまい)
       "差の外の判断": [0, 2, 4, 9, 12, 15, 16, 23, 24, 26, 30, 38]}
z = pd.read_parquet("data/derived/storyB_t1_negatives.parquet")
lab = {i: k for k, v in LAB.items() for i in v}
z["読み"] = [lab.get(i, "判断なし") for i in range(len(z))]
z.drop(columns=["dfl"]).to_csv("data/derived/storyB_t1_negatives_read.csv", index=False)
rng = np.random.default_rng(0)
us = z.user_id.unique(); IX = {u: np.flatnonzero(z.user_id.values == u) for u in us}
for k in ["付け漏れ", "差の外の判断", "判断なし"]:
    v = (z.読み == k).values
    bs = [v[np.concatenate([IX[u] for u in rng.choice(us, len(us))])].mean() for _ in range(2000)]
    print(f"{k}: {v.sum()}/40 = {100*v.mean():.1f}% [{np.percentile(bs, 2.5)*100:.1f}, {np.percentile(bs, 97.5)*100:.1f}]")
# 母数 182 対に戻したときの見積もり
for k in ["付け漏れ", "差の外の判断"]:
    print(f"  182 対に戻すと {k} ≈ {182 * (z.読み == k).mean():.0f} 対")

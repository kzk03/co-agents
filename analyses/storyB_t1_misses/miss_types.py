"""T1-1 突き合わせ(名前の一致)の取りこぼしの型(2026-12-15、トラック 1)。

背景: 突き合わせの再現率は 49%(確かめ用 340 対、主張 193・225)。取りこぼしの中身(型と割合)は読んでいなかった。
  RQ1 の限界(名前で指す判断だけ取れる)の大きさと、どこを伸ばせば再現率が上がるかを知るため。
何をしたか: dump_misses.py が書き出した 76 対(参照があるのに突き合わせが参照に当たらない対、57 人)を Claude が全部読み、
  次の 5 型に分けた(1 対 1 型、方法の当たり外れの列は見えていたが型は言葉と参照だけで決めた)。
   名前の形の違い : 名前は言葉に出ているが、綴り・語形・一部だけが違う(no veeify / installed↔install / Makefile↔make / GRPO↔checkpoints/grpo_…)
   意味で指す     : 操作やフラグを概念で言う(branch 切って↔git -b / file-wise↔--stat / last 2 days↔--since / CI failed↔checks)
   他の言語       : 日中韓・仏などの言葉(意味で指すものを含む)
   案全体への問い・異議 : 特定の要素を名指しせず、案そのものを問う・拒む(why will it fail? / Already done / 20minutes is a long time)。
                          参照は読み手が案の主な要素に付けたもので、「人が指した要素」とは言いにくいものが多い
   差の外の物を名指し : 言葉は差に無い別の物(URL・別のファイル・別のホスト・正しい名前)を出し、参照は差の中の対応物
                          (use the ./gradlew in wsl ↔ cmd.exe / this is the repo, https://… ↔ git remote)
  型ごとに、VSM 1 位・埋め込み 1 位・ローカル LLM(主張 225 の出力)が参照に当たった割合を出す。
データ: data/derived/audit_samples/storyB_t1_misses.tsv(dump_misses.py)
出力: 同じ tsv の「型」列を埋めたもの、data/derived/storyB_t1_miss_types.csv
再現: docker compose run --rm -T app python analyses/storyB_t1_misses/dump_misses.py
      → docker compose run --rm -T app python analyses/storyB_t1_misses/miss_types.py
"""
import pandas as pd

T = {"名前の形の違い": [3, 7, 8, 14, 17, 22, 34, 35, 36, 41, 43, 48, 51, 53, 65, 70],
     "意味で指す": [2, 11, 13, 20, 39, 45, 49, 52, 54, 55, 56, 57, 59, 63, 64, 68, 71, 72, 73],
     "他の言語": [16, 26, 30, 46, 47, 60, 61, 66, 69],
     "案全体への問い・異議": [0, 1, 4, 9, 12, 15, 23, 24, 28, 29, 40, 42, 44, 74],
     "差の外の物を名指し": [5, 6, 10, 18, 19, 21, 25, 27, 31, 32, 33, 37, 38, 50, 58, 62, 67, 75]}
fn = "data/derived/audit_samples/storyB_t1_misses.tsv"
o = pd.read_csv(fn, sep="\t")
lab = {i: k for k, v in T.items() for i in v}
assert sorted(lab) == list(range(len(o))), "型の付け漏れ・重複"
o["型"] = [lab[i] for i in range(len(o))]
o.to_csv(fn, sep="\t", index=False)
g = o.groupby("型").agg(対=("pos", "size"), 人=("user_id", "nunique"), 却下=("kind_pair", lambda s: (s == "却下").sum()),
                       VSM1=("VSM1", "mean"), 埋め込み1=("EMB1", "mean"), LLM=("LLM", "mean"))
g["割合%"] = (100 * g.対 / g.対.sum()).round(1)
any_ = o.assign(どれか=(o[["VSM1", "EMB1", "LLM"]].max(axis=1))).groupby("型").どれか.mean()
g["どれかが当たる"] = any_
g = g.sort_values("対", ascending=False).round(2)
g.to_csv("data/derived/storyB_t1_miss_types.csv")
print(g.to_string())
print("計", len(o), "対・", o.user_id.nunique(), "人。参照のある 148 対に対する割合: ",
      {k: round(100 * len(v) / 148, 1) for k, v in T.items()})

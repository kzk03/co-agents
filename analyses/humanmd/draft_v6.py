"""DDD5: Human.md の試作 第 6 版。第 5 版(止めの言葉から作った項目)に、行動から取る項目を足す。
行動から取る項目: 「commit は人がやる」= commit が起きたセッションが 5 以上で、その 80% 以上を人が自分で commit した人(lib/self_commit.py)。
確かめ(行動だけ): 人ごとにセッションを時刻順に前半・後半に分け、前半だけで項目を作ったとき、後半でも 80% 以上を自分で commit しているか
(前半・後半とも commit が起きたセッションが 3 以上の人)。止めの言葉から作った項目と比べて、どれだけ人が増えるかも出す。
出力: docs/archive/humanmd/humanmd_draft_v6.md、data/derived/humanmd_v6_items.parquet
実行: docker compose run --rm -T app python analyses/humanmd/draft_v6.py(先に draft_v5.py を流しておく)
"""
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from self_commit import sessions  # noqa: E402

v5 = pd.read_parquet("data/derived/humanmd_v5_items.parquet")
s = sessions(duckdb.connect()).sort_values(["user_id", "st"])
u = s.groupby("user_id").agg(n=("self", "size"), h=("self", "mean"), 初=("st", "min"), 終=("st", "max"))
keep = u[(u.n >= 5) & (u.h >= 0.8)]
rows = [dict(user_id=k, 何を="commit", どんなときに="—", 行き先="Human.md", どう確認するか="人がやる(エージェントはしない)", 人の止め方="(行動)自分で commit",
             決定権の言い回し="—", 規則の型="—", セッション=int(r.n), 期間=f"{r.初:%m-%d}〜{r.終:%m-%d}",
             例=f"commit が起きた {int(r.n)} セッションのうち {r.h * 100:.0f}% を人が自分で commit") for k, r in keep.iterrows()]
it = pd.concat([v5.assign(出どころ="止めの言葉"), pd.DataFrame(rows).assign(出どころ="行動")], ignore_index=True)
it.to_parquet("data/derived/humanmd_v6_items.parquet", index=False)
hv5 = set(v5[v5.行き先 == "Human.md"].user_id)
hb = set(keep.index)
print(f"Human.md の項目を持つ人: 止めの言葉 {len(hv5)} 人、行動(commit を自分で) {len(hb)} 人、重なり {len(hv5 & hb)} 人、合わせて {len(hv5 | hb)} 人")

# 前半・後半での確かめ
s["i"] = s.groupby("user_id").cumcount()
s["k"] = s.groupby("user_id").user_id.transform("size")
s["half"] = (s.i >= s.k / 2).map({False: "前半", True: "後半"})
ph = s.groupby(["user_id", "half"]).agg(n=("self", "size"), h=("self", "mean")).unstack()
ph = ph[(ph[("n", "前半")] >= 3) & (ph[("n", "後半")] >= 3)]
pre = ph[("h", "前半")] >= 0.8
post = ph[("h", "後半")] >= 0.8
tab = pd.crosstab(pre.map({True: "前半で項目あり", False: "前半で項目なし"}), post.map({True: "後半も 80% 以上", False: "後半は 80% 未満"}))
print(f"\n前半だけで作った「commit は人がやる」は後半でも成り立つか(前半・後半とも 3 セッション以上の {len(ph)} 人)")
print(tab.to_string())
print(f"  前半で項目ありの人の後半の自分で commit の割合 平均 {ph[pre][('h', '後半')].mean() * 100:.1f}%、項目なしの人 {ph[~pre][('h', '後半')].mean() * 100:.1f}%")

lines = ["# Human.md の試作 第 6 版(ログから機械的に作った例)", "",
         "第 5 版(2 セッション以上で止めた (行為, 特徴) のうち、決定権の言い回しがあるもの)に、行動から取る項目を足した。",
         "行動から取る項目: commit が起きたセッションが 5 以上で、その 80% 以上を人が自分で commit した人に「commit は人がやる」。", "",
         f"- Human.md の項目を持つ人: 止めの言葉 {len(hv5)} 人、行動 {len(hb)} 人(重なり {len(hv5 & hb)} 人)", "",
         "## 行動から取った項目", "", "| 人 | 何を | どう確認するか | 根拠 | 期間 |", "|---|---|---|---|---|"]
for i, r in enumerate(pd.DataFrame(rows).sort_values("セッション", ascending=False).itertuples()):
    lines.append(f"| P{i + 1} | {r.何を} | {r.どう確認するか} | {r.例} | {r.期間} |")
lines += ["", "## 前半だけで作った項目は後半でも成り立つか", "", "| 前半 | " + " | ".join(tab.columns) + " |", "|---|" + "---|" * len(tab.columns)]
lines += [f"| {i} | " + " | ".join(str(x) for x in r) + " |" for i, r in zip(tab.index, tab.values)]
open("docs/archive/humanmd/humanmd_draft_v6.md", "w").write("\n".join(lines))
print("書き出し: docs/archive/humanmd/humanmd_draft_v6.md")

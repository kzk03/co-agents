"""DDD2: 今の読み(commit・push は慣れで動く習慣、merge は人が持つ判断)で、人ごとの Human.md の具体例を作る。

何をするか:
  1. commit・push などの項目: items_recency.py の B(前半の人×行為の最後の 5 場面、M 3)と同じ作り方を、全期間の最後の 5 場面で作る(今の Human.md)。
     あわせて、前半の項目と全期間の項目が違う行為を「変わった」として書く(慣れで手放した例)。
  2. merge の項目: self_merge_prs.csv(unknown を除く)の人ごとの PR で、人が merge した割合 h ≥ 0.8 かつ 5 本以上なら「merge は人がする」、
     そのうちエージェントが作った PR の割合が 3 割以上なら「PR はエージェントが作ってよい」を添える。
  3. 両方(merge の項目と commit・push の項目)がある人から、PR の多い順に 8 人を書き出す。人は A〜H の記号で伏せる。
     項目ごとの根拠の数(場面の数・人が持った割合・PR の本数)を付ける。
使ったデータ: humanmd_method.load() の入力、data/derived/self_merge_prs.csv(humanmd/self_merge.py)。
出力: docs/archive/humanmd/humanmd_cases_v4.md(内部用、git に入れない)
再現: self_merge.py と humanmd_method.py の前提の後に docker compose run --rm -T app python analyses/method/cases_v4.py(乱数なし)
"""
import sys

import pandas as pd

sys.path.insert(0, "analyses/method")
from humanmd_method import behavior_items, load, split  # noqa: E402

ses, t, v = load()
t = t.sort_values(["user_id", "st", "session_id"], kind="stable")
late = split(ses)
t["late"] = t.session_id.map(late).astype(bool)
now = behavior_items(t.groupby(["user_id", "A"]).tail(5), M=3)
first = behavior_items(t[~t.late].groupby(["user_id", "A"]).tail(5), M=3)
pr = pd.read_csv("data/derived/self_merge_prs.csv")
pr = pr[~pr.unknown.astype(bool) & pr.user_id.notna()]
pm = pr.groupby("user_id").agg(n=("n", "size"), h=("human_merged", "mean"),
                               ag=("agent_created", lambda s: s.mean()), repos=("repo", "nunique"))
mk = pm[(pm.n >= 5) & (pm.h >= 0.8)]
cand = [u for u in mk.sort_values("n", ascending=False).index if u in set(now.user_id)][:8]
L = ["# Human.md の具体例 第 4 版(2026-12-04、内部用)", "",
     "作り方: analyses/method/cases_v4.py。commit・push などは最近 5 場面から(習慣、慣れで動く)、merge は PR の記録から(人が持つ判断)。",
     "「人が持った」= 自分でやった・止めた・聞かれて人が決めた。人は A〜H の記号で伏せる。行為の merge(行動)は、エージェントのローカルの git merge と gh pr merge の呼び出しを含むので、PR の取り込み(merge(PR))とは別のものとして書く。", ""]
for k, u in enumerate(cand):
    m = mk.loc[u]
    L += [f"## 人 {chr(65 + k)}", "", "| 何を | どうするか | 根拠 |", "|---|---|---|"]
    note = "。PR はエージェントが作ってよい" if m.ag >= 0.3 else ""
    L.append(f"| merge(PR の取り込み) | 人がする{note} | PR {int(m.n)} 本の {m.h * 100:.0f}% を人が merge(エージェントが作った PR {m.ag * 100:.0f}%、{int(m.repos)} リポジトリ) |")
    for r in now[now.user_id == u].itertuples():
        cond = "" if r.条件 in ("—", None) else f"({r.条件} のとき)"
        f0 = first[(first.user_id == u) & (first.何を == r.何を)]
        ch = ""
        if len(f0) and f0.iloc[0].どう確認するか != r.どう確認するか:
            ch = f"。前半は「{f0.iloc[0].どう確認するか}」だった"
        name = "merge(ローカルの git merge を含むエージェントの呼び出し)" if r.何を == "merge" else r.何を
        L.append(f"| {name}{cond} | {r.どう確認するか} | 最近 {int(r.n)} 場面で人が持った割合 {r.h * 100:.0f}%{ch} |")
    L.append("")
open("docs/archive/humanmd/humanmd_cases_v4.md", "w").write("\n".join(L))
print("\n".join(L))

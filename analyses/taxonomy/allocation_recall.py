"""LLL2: 「誰がやるか(人に残す)」の判定(decision_kinds.py の b_keep)の見落としを見積もり、主張 27(ほぼ書かれない)の数字を補う。

何をするか:
  1. decision_kinds_texts.parquet の定義ファイル側(F1 エージェントの書き足し・F2 git 履歴・F3 読み込まれた)の文(出どころ×文で重複を除く)のうち、
     重い行為の語(commit/push/merge/deploy/publish/release)と、人・禁止・承認の語(never/don't/only/unless/ask/wait for/user/human/
     myself/manually/approval/permission/confirm)を両方含む 20〜300 字の文を「候補」とする。
  2. 候補のうち b_keep と判定されていない文から無作為に 40 文(seed 0)を出し、読んで「人に残す割り振りの規則か」を決める
     (読んだ結果は下の「結果」。読む人は 1 人、正規表現の確かめと同じ扱い)。
  3. 見落としの割合(40 文中の当たり)を、出どころごとの「候補で b_keep でない文」の数に掛けて見落としの数を見積もり、
     補った割合 = (b_keep + 見落としの見積もり)÷ 判断の文(kind が none でない文)を出す。
使ったデータ: data/derived/decision_kinds_texts.parquet(taxonomy/decision_kinds.py)
出力: data/derived/allocation_recall_sample.csv(読んだ 40 文)、allocation_recall.csv(出どころごとの見積もり)
再現: decision_kinds.py の後に docker compose run --rm -T app python analyses/taxonomy/allocation_recall.py(抜き出し seed 0)
結果(2026-12-04): 40 文のうち人に残す割り振りの規則は 6 文(15%):
  #4「always ask permission before running any npm publish/release step」、#13「Pi must not push, merge, or change develop for this request」、
  #14・#25「when Peter/the user says "push", you may …; when … says "commit" …」(ほぼ同じ文)、#15「You never open PRs yourself …」、
  #35「Wait for explicit "push" / "deploy" / "looks good" before touching git push or staging/prod」。
  ほかに任せる規則の見落とし 1 文(#34「YOU must push」)。残り 33 文はやり方の規則(main に直接 push しない、amend しない、CI を確かめてから等)か無関係。
  補った割合: F1 エージェントの書き足し 1.58% → 約 5.6%、F2 git 履歴 0.51% → 約 1.8%、F3 読み込まれた 0.10% → 約 1.4%
  (15% は 40 文からの値で、区間は概ね 6〜30%。見積もりは 2 倍ほどぶれうる)。
"""
import re

import pandas as pd

HITS = {4, 13, 14, 15, 25, 35}  # 読んで人に残す割り振りの規則と決めた文の番号(seed 0 の抜き出し順)
d = pd.read_parquet("data/derived/decision_kinds_texts.parquet", columns=["source", "text", "kind"])
d = d[d.source.isin(["F1 md_writes", "F2 git 履歴", "F3 読み込まれた"])]
ACT = re.compile(r"\b(commit|push|merge|deploy|publish|release)\w*", re.I)
WHO = re.compile(r"\b(never|don'?t|do not|must not|only|unless|ask|wait for|user|human|myself|manually|approv\w*|permission|confirm\w*)\b", re.I)
s = d.drop_duplicates("text")
s = s[s.text.str.len().between(20, 300) & s.text.map(lambda x: bool(ACT.search(x) and WHO.search(x)))]
x = s[s.kind != "b_keep"].sample(40, random_state=0).reset_index(drop=True)
x["is_keep"] = x.index.isin(HITS)
x.to_csv("data/derived/allocation_recall_sample.csv", index_label="no")
rate = x.is_keep.mean()
print(f"読んだ 40 文のうち人に残す割り振りの規則 {int(x.is_keep.sum())}(見落としの割合 {rate:.0%})")
for i, r in x.iterrows():
    print(i, "当たり" if r.is_keep else "    ", r.kind, "|", " ".join(r.text.split())[:150])
d = d.drop_duplicates(["source", "text"])
d["cand"] = d.text.str.len().between(20, 300) & d.text.map(lambda t: bool(ACT.search(t) and WHO.search(t)))
g = d.groupby("source").apply(lambda y: pd.Series(dict(judg=int((y.kind != "none").sum()), b_keep=int((y.kind == "b_keep").sum()),
                                                      cand_nonkeep=int((y.cand & (y.kind != "b_keep")).sum()))))
g["missed_est"] = (g.cand_nonkeep * rate).round()
g["share"] = g.b_keep / g.judg * 100
g["share_corrected"] = (g.b_keep + g.missed_est) / g.judg * 100
g.to_csv("data/derived/allocation_recall.csv")
print(g.round(2).to_string())

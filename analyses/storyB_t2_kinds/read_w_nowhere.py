"""dump_w_nowhere.py で書き出した 27 判断を Claude が読んだ判定(2026-12-15、トラック 2)。

読み方: 判断の言葉・止めた案と、止めた時点の commit の md の全文(storyB_t2_w_nowhere_md/<pid>.txt)を並べ、
  判断の話題の語(ライセンス・ssh・worktree・Copilot など)で md を grep したうえで該当する節を読んだ。
  書かれている = 同じ規則・事実が名前を出さずに書かれている / 一部 = 判断の一部(核)が書かれている /
  関連 = 同じ話題の記述はあるが判断そのものは無い / なし / md なし = 止めた時点に md が無い。
再現: docker compose run --rm -T app python analyses/storyB_t2_kinds/read_w_nowhere.py
"""
import pandas as pd

L = {375: "なし", 113: "関連", 386: "なし", 480: "関連", 635: "なし", 566: "なし", 103: "関連", 417: "なし", 568: "md なし",
     157: "md なし", 701: "なし", 563: "関連", 486: "一部", 676: "md なし", 657: "md なし", 47: "なし", 155: "関連", 557: "なし",
     102: "md なし", 611: "md なし", 534: "md なし", 693: "なし", 431: "なし", 262: "関連", 248: "なし", 596: "なし", 383: "なし"}
NOTE = {113: "SSH の仕組みはあるが sandman というホストは無い", 480: "ブランチの決まりはあるが worktree で分けることは無い",
        103: "../ の兄弟リポジトリの一覧はあるが ../node-zwave-js が無い", 563: "103 と同じ", 155: "format のコマンドはあるが .claude を除くことは無い",
        262: "npm の使い方はあるが「global の CLI を使い MCP を使わない」は無い",
        486: "「PR の後に Copilot のレビューコメントに対応する」は書かれている。「先に対応してから新しいブランチ」の順は無い"}
w = pd.read_csv("data/derived/audit_samples/storyB_t2_w_nowhere.tsv", sep="\t")
assert set(w.pid) == set(L), set(w.pid) ^ set(L)
w["判定"] = w.pid.map(L)
w["メモ"] = w.pid.map(NOTE).fillna("")
w.to_csv("data/derived/audit_samples/storyB_t2_w_nowhere_read.tsv", sep="\t", index=False)
print(w.判定.value_counts().to_dict())
m = w[w.判定 != "md なし"]
print(f"md がある {len(m)}: 書かれている {(m.判定 == '書かれている').sum()}・一部 {(m.判定 == '一部').sum()}・関連 {(m.判定 == '関連').sum()}・なし {(m.判定 == 'なし').sum()}")

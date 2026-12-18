"""T1-5 中断の対で、突き合わせが出したが参照に無かった要素の型(2026-12-15、トラック 1)。

背景: 突き合わせの精度は 却下 89%・中断 63%(確かめ用 340 対、主張 193)。中断で外れる型が分かれば手法の説明と改良の手がかりになる。
何をしたか: dump.py が書き出した中断 160 対の外れ 26 要素を Claude が読み、4 型に分けた。
  作業の語が名前の中にある : 言葉の語(marin・entire・sandcastle・workflow・release)が、エージェントが作業から付けたブランチ名・パスの一部に出る
  手順の指示の操作語     : 「commit and push」「add it to gitignore」のように、言葉が複数の手順を指示し、その操作名(commit・add・branch)が差の要素に当たる。
                         一部は参照の付け方しだいで当たりにもなりうる(「never commit the TODO file」↔ git commit)
  同じ名前の別の要素     : master・main を含む別の参照(origin/master・origin/master..master)
  その他                 : packages/mcp ↔ repo の URL、.title ↔ title、rustc --version ↔ rust
  あわせて、言葉の長さ(語数の中央値)を却下と中断で比べる。
データ: data/derived/audit_samples/storyB_t1_intfp.tsv、heldout.table()
出力: data/derived/storyB_t1_intfp_types.csv
再現: docker compose run --rm -T app python analyses/storyB_t1_intfp/dump.py → docker compose run --rm -T app python analyses/storyB_t1_intfp/read.py
"""
import contextlib, io, sys
import pandas as pd
sys.path.insert(0, "analyses/triples_spec")
with contextlib.redirect_stdout(io.StringIO()):
    from heldout import table  # noqa: E402
T = {"作業の語が名前の中にある": [0, 1, 2, 3, 4, 11, 16, 17, 21, 22, 24], "手順の指示の操作語": [5, 6, 7, 8, 9, 20, 23],
     "同じ名前の別の要素": [13, 14, 15, 18, 19], "その他": [10, 12, 25]}
o = pd.read_csv("data/derived/audit_samples/storyB_t1_intfp.tsv", sep="\t")
lab = {i: k for k, v in T.items() for i in v}
assert sorted(lab) == list(range(len(o)))
o["型"] = [lab[i] for i in range(len(o))]
g = o.groupby("型").agg(要素=("el", "size"), 対=("i", "nunique"), 人=("user_id", "nunique")).sort_values("要素", ascending=False)
g.to_csv("data/derived/storyB_t1_intfp_types.csv"); print(g.to_string())
t, _, _ = table()
t["語数"] = t.norm_reason.str.split().map(len)
print(t.groupby("kind").語数.describe()[["count", "25%", "50%", "75%"]])
hit = t[t.an.map(bool)]
print("突き合わせが何か出した対の語数の中央値", hit.groupby("kind").語数.median().to_dict())

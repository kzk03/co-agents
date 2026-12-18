"""2026-12-17: 止めの組(退けられた案・通った案)で LLM を調整する案の、使えるデータ量を数える。

なぜ
  ユーザー「LLM をチューニングする方向に持っていってもいい」。研究案にする前に、学習・評価に使える組の数と、
  プロジェクトの中で同じ判断が繰り返されるか(学習で持ち越せる判断があるか)を数える。

数えるもの(既存の出力を読むだけ。作り直さない)
  1. 却下の組: data/derived/triples.parquet のうち has_rej かつ has_acc、重複でない。command と file_edit。差あり(R か A がある)は judgment_sort から
  2. 中断の組: data/derived/interrupt_corrections.parquet(却下案と新しい案がそろい、同じ目的で差あり)。言葉あり(has_C)/なし
  3. 人・セッション・リポジトリの数、リポジトリごとの組の数の分布
  4. 繰り返し: 同じリポジトリで、同じ差の要素(新の側、A の要素)が 2 つ以上の別の止めに出るか
     (名前だけの一致なので上限。repeat_judgment.py の偽の対照の結果も合わせて読む)
出力
  data/derived/tuning_scope_counts.csv
再現手順
  docker compose run --rm -T app python analyses/tuning_scope/count_pairs.py
"""
import pandas as pd

D = "data/derived"
t = pd.read_parquet(f"{D}/triples_judgment_sort.parquet")
t = t[t.has_rej & t.has_acc & ~t.dup].copy()
t["diff"] = t.R.map(lambda x: len(x) if x is not None else 0) + t.A.map(lambda x: len(x) if x is not None else 0)
it = pd.read_parquet(f"{D}/interrupt_corrections.parquet")
it["diff"] = it.R.map(lambda x: len(x) if x is not None else 0) + it.A.map(lambda x: len(x) if x is not None else 0)
it["kind"] = "interrupt"

rows = []
def summ(name, df):
    r = dict(name=name, pairs=len(df), sessions=df.session_id.nunique(), users=df.user_id.nunique(), repos=df.repo_id.nunique())
    vc = df.groupby("repo_id").size()
    r.update(repos_ge5=(vc >= 5).sum(), repos_ge10=(vc >= 10).sum(), pairs_in_repos_ge10=vc[vc >= 10].sum(), top10_share=round(vc.sort_values(ascending=False).head(10).sum() / max(len(df), 1), 3))
    rows.append(r)

for k in ["command", "file_edit"]:
    summ(f"reject_{k}_all", t[t.kind == k])
    summ(f"reject_{k}_diff", t[(t.kind == k) & (t["diff"] > 0)])
    summ(f"reject_{k}_diff_words", t[(t.kind == k) & (t["diff"] > 0) & t.has_reason])
summ("interrupt_diff", it[it["diff"] > 0])
summ("interrupt_diff_words", it[(it["diff"] > 0) & it.has_C])
allp = pd.concat([t[t["diff"] > 0][["session_id", "user_id", "repo_id", "A", "kind"]], it[it["diff"] > 0][["session_id", "user_id", "repo_id", "A", "kind"]]])
summ("ALL_diff", allp)

# 繰り返し: 同じリポジトリで同じ「新の要素」が別の止めに出る
e = allp.explode("A").dropna(subset=["A"])
e = e[e.A.str.len() > 4]
g = e.groupby(["repo_id", "A"]).agg(n=("session_id", "size"), ns=("session_id", "nunique")).reset_index()
rep = g[g.n >= 2]
rows.append(dict(name="repeat_new_element_same_repo", pairs=int(rep.n.sum()), sessions=int((rep.ns >= 2).sum()),
                 users=None, repos=rep.repo_id.nunique(), repos_ge5=None, repos_ge10=None, pairs_in_repos_ge10=None, top10_share=None))
out = pd.DataFrame(rows)
out.to_csv(f"{D}/tuning_scope_counts.csv", index=False)
print(out.to_string())
print("\n繰り返す新の要素の例:")
print(rep.sort_values("n", ascending=False).head(25).to_string())

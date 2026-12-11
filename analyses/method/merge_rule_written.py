"""CCC2: 「PR はエージェント、merge は人」(主張 33)は定義ファイルに書かれているか。
merge を人が持つリポジトリと、ほかのリポジトリで、merge を人に残す規則の文がある割合を比べる。

何をするか:
  1. リポジトリの分け方は familiarity.py の merge の持ち越しと同じ: self_merge_prs.csv(unknown を除く)で PR が 6 本以上のリポジトリを
     merge の時刻の真ん中で前半・後半に分け、前半に人が merge した割合 h1 ≥ 0.8 を「人が持つ」、≤ 0.2 を「任せる」、ほかを「分け合う」。
  2. 文: decision_kinds_texts.parquet(taxonomy/decision_kinds.py)の F2 git 履歴(key = repo|path)と F1 エージェントの書き足し
     (key = session|turn。セッションのリポジトリは tool_calls_cond の最頻)。重複を除いた文。
  3. merge を人に残す規則 MERGE_KEEP: merge の語に、禁止・人の語(never/don't/do not/must not/only the user/human/manually/without approval/
     ask before/user will/I will/人/ユーザー/承認/勝手に)が同じ文にあるもの。例を出して読む(seed 0)。
  4. リポジトリごとに 1 つでも当たる文があれば「書いてある」。
使ったデータ: data/derived/self_merge_prs.csv(humanmd/self_merge.py)、data/derived/decision_kinds_texts.parquet、data/derived/tool_calls_cond.parquet
出力: data/derived/merge_rule_written.csv(リポジトリごと)
再現: self_merge.py・decision_kinds.py の後に docker compose run --rm -T app python analyses/method/merge_rule_written.py
結果(2026-12-04): 改訂後の判定で当たった文 21・7 リポジトリ。読むと merge を人に残すとはっきり書いてあるのは、人が持つ 20 リポジトリ(文の記録あり)のうち 2
  (「The human merges every pull request by hand. That merge is the approval. Automation never merges.」「done = green review-clean PR, NOT merged」)。
  ほかは CI の説明の誤当たり(同じ文の繰り返し)、条件つき(レビュー待ちの間は merge しない、CI が通るまで merge しない)。
"""
import re

import duckdb
import numpy as np
import pandas as pd

pr = pd.read_csv("data/derived/self_merge_prs.csv")
pr = pr[~pr.unknown.astype(bool)].copy()
pr["merged_at"] = pd.to_datetime(pr.merged_at, utc=True)
pr = pr.sort_values(["repo", "merged_at", "n"], kind="stable")
pr["i"] = pr.groupby("repo").cumcount()
pr["nr"] = pr.groupby("repo").n.transform("size")
q = pr[pr.nr >= 6]
h1 = q[q.i < q.nr / 2].groupby("repo").human_merged.mean()
grp = pd.Series(np.where(h1 >= 0.8, "人が持つ", np.where(h1 <= 0.2, "任せる", "分け合う")), index=h1.index)
print("リポジトリ:", grp.value_counts().to_dict())

T = pd.read_parquet("data/derived/decision_kinds_texts.parquet", columns=["source", "key", "text"])
T = T[T.source.isin(["F1 md_writes", "F2 git 履歴"])].copy()
T["sid"] = T.key.str.split("|").str[0]
srepo = duckdb.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet' where repo_id is not null group by 1, 2)
                      select session_id, repo_id from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
srepo = srepo.set_index("session_id").repo_id
T["repo"] = np.where(T.source == "F2 git 履歴", T.sid, T.sid.map(srepo))
T = T[T.repo.isin(set(grp.index))]
# 2026-12-04 改訂: 最初の版(merge の語 + 禁止・人の語が同じ文)は 20 例中 2〜3 しか正しくなかった(merge が名詞・別の話、禁止が別の行為)。
# 禁止が merge に直接かかる形、merge が承認・人に結びつく形に絞る。
MERGE = re.compile(r"\b(never|don'?t|do not|must not|should not|shouldn'?t|not allowed to|no)\s+(\w+\s+){0,3}(auto-?)?merg(e|ing)\b"
                   r"|\bmerg(e|ing)\b[^.\n]{0,60}\b(only|unless|until)\b[^.\n]{0,40}\b(user|human|asked|approv\w*|explicit\w*|me|i say)\b"
                   r"|\b(user|human|i|maintainer)s?\s+(will\s+|must\s+|should\s+)?(do\s+the\s+)?merg(e|es)\b"
                   r"|\bapprov\w*[^.\n]{0,40}\bmerg(e|ing)\b|\bmerg(e|ing)\b[^.\n]{0,40}\bapprov\w*"
                   r"|マージ[^。\n]{0,30}(しない|禁止|ユーザー|人が|承認|確認)|(ユーザー|人)が[^。\n]{0,10}マージ", re.I)
KEEP = re.compile(r".")
T["hit"] = T.text.map(lambda s: bool(MERGE.search(str(s)) and KEEP.search(str(s))))
H = T[T.hit].drop_duplicates(["repo", "text"])
print("当たった文:", len(H), "/ リポジトリ", H.repo.nunique())
for x in H.sample(min(20, len(H)), random_state=0).itertuples():
    print(f"  [{grp[x.repo]}] {' '.join(str(x.text).split())[:150]}")
R = pd.DataFrame({"group": grp, "written": grp.index.isin(set(H.repo)), "has_text": grp.index.isin(set(T.repo))})
R.to_csv("data/derived/merge_rule_written.csv")
print("\nmerge を人に残す文があるリポジトリの割合(文の記録があるリポジトリのうち):")
print(R[R.has_text].groupby("group").written.agg(["size", "sum", "mean"]).round(2).to_string())

# ---- merge を人が持つのはチームのリポジトリだからか(2026-12-04): リポジトリの記録上の人数(sessions の user_id の数)と、
# squash merge の commit の author の数を、群ごとに比べる ----
nu = duckdb.sql("select repo_id repo, count(distinct user_id) users from 'data/swe-chat/sessions.parquet' where user_id is not null group by 1").df().set_index("repo").users
na = pr.groupby("repo").author.nunique()
R["users"] = R.index.map(nu)
R["pr_authors"] = R.index.map(na)
print("\n群ごとの、記録上の人数・PR の author の数(中央値、2 人以上の割合):")
print(R.groupby("group").agg(n=("users", "size"), users_med=("users", "median"), users_2plus=("users", lambda s: (s >= 2).mean()),
                             authors_med=("pr_authors", "median"), authors_2plus=("pr_authors", lambda s: (s >= 2).mean())).round(2).to_string())
R.to_csv("data/derived/merge_rule_written.csv")

# ---- 取り込みの関門は本当に見ているか(2026-12-04): エージェントが作り人が merge した PR の、結びつくセッションの最後の記録から merge までの時間と、
# 結びつくセッションの数(PR の後に直しのセッションが入ったか)を、エージェントが作りエージェントが merge した PR と比べる ----
pr["lag_h"] = (pr.merged_at - pd.to_datetime(pr.en, utc=True, format="mixed")).dt.total_seconds() / 3600
for name, s in [("エージェントが作り人が merge", pr.agent_created & pr.human_merged), ("エージェントが作りエージェントが merge", pr.agent_created & pr.agent_merged),
                ("人が作り人が merge", pr.human_created & pr.human_merged)]:
    x = pr[s]
    print(f"[{name}] PR {len(x)}: セッションの最後から merge まで 中央値 {x.lag_h.median():.2f} 時間、1 時間以上 {(x.lag_h >= 1).mean() * 100:.0f}%、"
          f"24 時間以上 {(x.lag_h >= 24).mean() * 100:.0f}%、結びつくセッション 2 つ以上 {(x.sessions >= 2).mean() * 100:.0f}%")

"""EEE2: merge をエージェントに任せるリポジトリで、エージェントの merge は人に頼まれたものか、自分からか。
merge を人が持つリポジトリでは、PR 作成の後に人が merge を頼まないのか。

何をするか:
  1. エージェントの呼び出し: conversations.parquet の Claude Code の tool_use の command に `gh pr create` / `gh pr merge` が出るもの
     (turn_number・session_id)。リポジトリはセッションの repo_id(小文字)。
  2. 群: merge_rule_written.csv の group(人が持つ / 任せる / 分け合う。self_merge の名前のまとめ方の代表名なので、
     セッションの repo_id がそのまま一致するものだけを使う)。
  3. 頼む語 REQ: 300 字以下の人の発話で merge を頼む形(merge it / go ahead and merge / please merge / merge the pr / squash and merge /
     merge (it|this|that|now)/ "merge" 1 語 / マージして・マージお願い)。例を出して読む(seed 0)。
  4. (a) PR を作ったセッション: 作成の後に頼む語のある人の発話があるか。
     (b) エージェントの merge: 直前の人の発話(merge の呼び出しより前で最も近い発話)が頼む語に当たるか。
使ったデータ: data/swe-chat/conversations.parquet、data/derived/merge_rule_written.csv(method/merge_rule_written.py)、tool_calls_cond(repo_id)
出力: data/derived/merge_request.csv(セッション × 出来事)
再現: merge_rule_written.py の後に docker compose run --rm -T app python analyses/method/merge_request.py
結果(2026-12-04): 頼む語の例 15 件中 14 件が正しい(外れ「So if I merge this pr, …」)。PR 作成の後に人が merge を頼んだ割合: 人が持つ 4%(785)、任せる 25%(258)、分け合う 22%(111)。
  エージェントの merge の直前の発話が merge を頼んでいた割合: 人が持つ 53%(77)、任せる 29%(233)、分け合う 39%(51)。
"""
import re

import duckdb
import pandas as pd

con = duckdb.connect()
grp = pd.read_csv("data/derived/merge_rule_written.csv", index_col=0).group
con.register("g", grp.rename_axis("repo").reset_index())
E = con.sql("""select c.session_id, c.turn_number t, case when regexp_matches(c.command, 'gh pr merge') then 'merge' else 'create' end kind,
                      lower(s.repo_id) repo
               from 'data/swe-chat/conversations.parquet' c join 'data/swe-chat/sessions.parquet' s using (session_id)
               where c.agent = 'Claude Code' and c.turn_type = 'tool_use' and regexp_matches(coalesce(c.command, ''), 'gh pr (create|merge)')
                 and lower(s.repo_id) in (select repo from g)""").df()
E["group"] = E.repo.map(grp)
con.register("e", E[["session_id"]].drop_duplicates())
P = con.sql("""select session_id, turn_number t, content from 'data/swe-chat/conversations.parquet'
               where turn_type = 'user_prompt' and session_id in (select session_id from e)
                 and not regexp_matches(content, '^\\s*(<|Caveat:|\\[Request interrupted)')""").df()
REQ = re.compile(r"^\s*merge\s*[.!]?\s*$|\b(go ahead (and )?|please |pls |ok,? |now |then |and |just |can you |you can )merge\b|\bmerge (it|this|that|them|now|the pr|pr|the branch)\b"
                 r"|\bsquash[- ]and[- ]merge\b|\bmerge and\b|マージ(して|お願い|しちゃって|してください|OK|していい)", re.I)
P["req"] = P.content.map(lambda s: len(str(s)) <= 300 and bool(REQ.search(str(s))))
print("頼む語に当たった発話の例(seed 0):")
for s in P[P.req].sample(min(15, int(P.req.sum())), random_state=0).content:
    print("  -", " ".join(str(s).split())[:120])
rows = []
for x in E.itertuples():
    p = P[P.session_id == x.session_id]
    if x.kind == "create":
        rows.append(dict(session_id=x.session_id, group=x.group, kind="create", req=bool(p[p.t > x.t].req.any())))
    else:
        b = p[p.t < x.t]
        rows.append(dict(session_id=x.session_id, group=x.group, kind="merge", req=bool(len(b) and b.sort_values("t").req.iloc[-1])))
R = pd.DataFrame(rows).drop_duplicates(["session_id", "kind", "req"])
R.to_csv("data/derived/merge_request.csv", index=False)
print("\n(a) PR を作ったセッションで、作成の後に人が merge を頼んだ割合 / (b) エージェントの merge の直前の発話が merge を頼んでいた割合:")
print(R.groupby(["group", "kind"]).req.agg(["size", "mean"]).round(2).to_string())

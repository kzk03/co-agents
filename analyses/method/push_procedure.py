"""GGG2: push を任せる人のエージェントが頼まれずに push するのは、定義ファイル・書き足しに push の手順が書いてあるからか。

何をするか:
  1. 人の push の型: push_request.py と同じ(全期間の behavior_items、push の条件なしの項目が 人がやる / 任せる)。
  2. 文: decision_kinds_texts.parquet の F2 git 履歴(key = repo|path。定義ファイルの全版の行)と F1 エージェントの書き足し(key = session|turn)。
     人の文 = 人のセッションのリポジトリ(tool_calls_cond の最頻)の F2 の文 + 人のセッションの F1 の文。
  3. push の手順の文 PROC: commit and push / commit, push / push after (committing|each) / always push / then push / push to (origin|remote|main) /
     push the (changes|branch) / git push を手順として書く形。禁止(don't/never/not … push、without … approval)のある文は除く(別に NOPUSH として数える)。
     例を出して読む(seed 0)。
  4. 人ごとに PROC の文が 1 つでもあるか、NOPUSH の文が 1 つでもあるかを、型で比べる(文の記録がある人だけ)。
使ったデータ: data/derived/decision_kinds_texts.parquet(taxonomy/decision_kinds.py)、data/derived/tool_calls_cond.parquet、humanmd_method.load() の入力
出力: data/derived/push_procedure.csv(人ごと)
再現: decision_kinds.py と humanmd_method.py の前提の後に docker compose run --rm -T app python analyses/method/push_procedure.py
結果(2026-12-04、最初の版): push の手順の文がある人 人がやる 26%(77 人)・任せる 47%(43 人)。例を読んだ精度は PROC 約 8/15(手順の中の git push は正しい、
  CI の説明「on push to main」・注意書き「requires explicit user confirmation」は誤り)、NOPUSH 約 3/10(PushKit・pushing one 等の誤り)。NOPUSH の比べは使わない。
結果(2026-12-04、改訂後): 人がやる 6%(77 人)・任せる 16%(43 人)。例 15 件中約 10 件が正しい(誤り: 「then push out」(画面の操作)、
  「Commit, push, … only when the user explicitly requests it」(禁止の文の断片)、「call advisor() before commit, push」)。
"""
import re
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "analyses/method")
from humanmd_method import behavior_items, load  # noqa: E402

ses, t, v = load()
B = behavior_items(t)
typ = B[(B.何を == "push") & (B.条件 == "—")].set_index("user_id")["どう確認するか"]
typ = typ[typ.isin(["人がやる", "任せる"])]
sr = duckdb.sql("""with c as (select session_id, any_value(user_id) user_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                   where repo_id is not null group by session_id, repo_id)
                   select session_id, user_id, lower(repo_id) repo from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
sr = sr[sr.user_id.isin(set(typ.index))]
T = pd.read_parquet("data/derived/decision_kinds_texts.parquet", columns=["source", "key", "text"])
T = T[T.source.isin(["F1 md_writes", "F2 git 履歴"])].copy()
T["k0"] = T.key.str.split("|").str[0]
f2 = T[T.source == "F2 git 履歴"].assign(repo=lambda d: d.k0.str.lower()).merge(sr[["user_id", "repo"]].drop_duplicates(), on="repo")
f1 = T[T.source == "F1 md_writes"].merge(sr[["session_id", "user_id"]], left_on="k0", right_on="session_id")
U = pd.concat([f2[["user_id", "source", "text"]], f1[["user_id", "source", "text"]]]).drop_duplicates()
# 2026-12-04 改訂: 最初の版は約 8/15(CI の説明「on push to main」、注意書き「requires explicit user confirmation」、「git push」の言及だけを拾った)。
# 手順として push させる形に絞る: commit と push を並べる、push を後ろに続ける、手順の行(番号・箇条書き・コードの行)の先頭近くの git push。
# 確認・承認・CI の起動条件(on push / when pushed / requires)と一緒の文は除く。
PROC = re.compile(r"\bcommit(s|ting)?\s*(,|and|&|\+|then|→|->)\s*push\b|\bpush (after|once) (commit|each|every|you)|\balways push\b|\bthen push\b"
                  r"|^\s*(\d+[.)]|[-*]|`|\$)?\s*(\*\*)?\s*(push\W{0,4}\s*)?`?git (pull --rebase && )?(\S+ && )?git push\b|^\s*(\d+[.)]|[-*])\s*(\*\*)?push(\*\*)?\s*[:：]", re.I)
SKIP = re.compile(r"\bon push\b|\bwhen pushed\b|\bpush(es)? (trigger|event)|requires?|confirm|approv|ask|permission|never|don'?t|do not", re.I)
NEG = re.compile(r"\b(don'?t|do not|never|not|no|without|unless|until|only (when|if|after) (the )?(user|human|asked))\b[^.\n]{0,40}\bpush"
                 r"|\bpush\b[^.\n]{0,40}\b(unless|only (when|if)|without)\b|勝手に|しないで", re.I)
U["proc"] = U.text.map(lambda s: bool(PROC.search(str(s))) and not NEG.search(str(s)) and not SKIP.search(str(s)))
U["nopush"] = U.text.map(lambda s: bool(NEG.search(str(s))) and bool(re.search(r"\bpush", str(s), re.I)))
print("push の手順の文の例(seed 0):")
for s in U[U.proc].drop_duplicates("text").sample(min(15, int(U.proc.sum())), random_state=0).text:
    print("  -", " ".join(str(s).split())[:130])
print("push を止める文の例(seed 0):")
for s in U[U.nopush].drop_duplicates("text").sample(min(10, int(U.nopush.sum())), random_state=0).text:
    print("  -", " ".join(str(s).split())[:130])
P = U.groupby("user_id").agg(proc=("proc", "any"), nopush=("nopush", "any")).reindex(typ.index)
P["has_text"] = P.proc.notna()
P["type"] = typ
P = P[P.has_text]
P.to_csv("data/derived/push_procedure.csv")
print("\n文の記録がある人のうち、push の手順の文・push を止める文がある割合:")
print(P.groupby("type").agg(users=("proc", "size"), proc=("proc", "mean"), nopush=("nopush", "mean")).round(2).to_string())

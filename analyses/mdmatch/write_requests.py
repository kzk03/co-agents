"""2026-12-10: 人が「md に書いといて」と頼んだとき、何を書けと言ったか。

なぜ
  ユーザー: 「md に書いといて、とかは判断とか理解を支持しているように思える」。
  止めから Human.md を作ると 6 項目しか出ない(主張 94)。しかし**人が自分で「これは残せ」と言った場面**は
  それより直接的な証拠で、ここを見ていなかった。

やったこと
  (1) md への書き込みのうち、人が頼んだもの(md_writes.parquet の 頼まれた = true)1,018 件。
  (2) `prompt` は**発話全体**なので、その中から **頼みの文だけ**を取り出す
      (remember / commit to memory / add to CLAUDE.md / update CLAUDE.md / 書いといて / 覚えておいて などを含む文)。
      **規則の中身は頼みの文と別の文にあることが多い**(「Never reduce sequence length … / Commit these 2 rules to memory.」)ので、
      頼みの文の**前後 1 文**までを一組にして見る(2026-12-10 に例を読んで直した)。
  (3) その文を、中身で分ける:
      誰が決めるか … 人の許可・承認・「〜しない限り」「自分がやる」を含む
      やり方      … 手順・コマンド・書式の指定
      丸投げ      … 「学んだことを覚えておいて」のように、何を書くかをエージェントに任せている
  (4) 「誰が決めるか」の文は全部出し、そのまま md に貼れる形かを見る。
      注: `I'll` は「I'll close it down」(会話の締め)を拾ってしまうので、後ろに行為の動詞が来るときだけにした。

出力
  data/derived/write_requests.csv              頼みの文 × 分類
  docs/results/write_requests_examples.md      「誰が決めるか」の頼みの全文(実例)

再現手順
  docker compose run --rm -T app python analyses/mdmatch/write_requests.py(約 1 分)
"""
import os
import re

import duckdb
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
os.makedirs("docs/results", exist_ok=True)

# 2026-12-10: はじめ「commit *these* to memory」のように代名詞を要る形にしていて、
# 「commit to memory that we will not push until …」を取りこぼしていた(89 文しか取れなかった)。広げた。
ASKW = re.compile(
    r"(?i)\b(?:remember|memoriz)\w*\b"
    r"|\bcommit\b[^.!?]{0,40}?\bto\b[^.!?]{0,20}?\bmemory\b"
    r"|\b(?:add|append|put|write|save|store|record|note)\b[^.!?]{0,60}?"
    r"\b(?:to|in|into)\b[^.!?]{0,20}?\b(?:claude\.md|agents\.md|gemini\.md|memory|instructions?)\b"
    r"|\bupdate\b[^.!?]{0,30}?\b(?:claude\.md|agents\.md|memory)\b"
    r"|\bnote (?:this|that|it) down\b|\btake note\b"
    r"|書いといて|書いておいて|覚えておいて|記録しておいて|メモしておいて|追記して|残しておいて")

DEC = re.compile(
    r"(?i)\b(?:never|don'?t|do not|must not)\s+(?:\w+\s+){0,5}?(?:without|unless|until)\b"
    r"|\bonly (?:when|if|after)\b|\bask (?:me|first|before|the user)\b"
    r"|\bexplicit(?:ly)?\s+(?:told|asked|requested|command|permission|approval)\b"
    r"|\bi'?ll\s+(?:do|handle|push|commit|merge|deploy|release|decide|review)\b|\bmyself\b"
    r"|\buser says\b|\b(?:permission|approval|sign[- ]?off)\b"
    r"|\bwe (?:will|won'?t|do not|don'?t)\s+\w+\s+(?:until|unless|without)\b"
    r"|聞いて|許可|承認|勝手に|自分で|してから")
VAGUE = re.compile(
    r"(?i)\b(?:any|all)\s+(?:valuable |important |useful )?(?:lessons?|learnings?|things?|takeaways?)\b"
    r"|\blessons? learned\b|\bwhat you learned\b|学んだこと|気づいたこと")
HOW = re.compile(
    r"(?i)\b(?:use|run|prefer|always use|format|style|naming|convention|command|script|path|directory)\b"
    r"|使って|走らせ|書式|命名|手順")


def sentences(t):
    return [s.strip() for s in re.split(r"(?<=[.!?。！？\n])\s+", str(t)) if s.strip()]


print("== 読む ==", flush=True)
d = con.sql("select session_id, file_path, prompt from 'data/derived/md_writes.parquet' where 頼まれた").df()
print(f"  人が頼んだ md への書き込み {len(d):,}", flush=True)
rows = []
for _, r in d.iterrows():
    ss = sentences(r.prompt)
    for i, s in enumerate(ss):
        if not (10 <= len(s) <= 400 and ASKW.search(s)):
            continue
        win = " ".join(ss[max(0, i - 1):i + 2])
        rows.append(dict(session_id=r.session_id, file_path=r.file_path,
                         頼みの文=" ".join(s.split()), 文=" ".join(win.split())[:600]))
a = pd.DataFrame(rows).drop_duplicates("文")
print(f"  「書いといて」の文 {len(a):,}(重複を除く)", flush=True)
a["誰が決めるか"] = a.文.str.contains(DEC, regex=True)
a["丸投げ"] = a.文.str.contains(VAGUE, regex=True) & ~a.誰が決めるか
a["やり方"] = a.文.str.contains(HOW, regex=True) & ~a.誰が決めるか & ~a.丸投げ
a["分類"] = ["誰が決めるか" if x else ("丸投げ" if y else ("やり方" if z else "そのほか"))
             for x, y, z in zip(a.誰が決めるか, a.丸投げ, a.やり方)]
a.to_csv("data/derived/write_requests.csv", index=False)
print(a.分類.value_counts().to_string(), flush=True)
print(f"  「誰が決めるか」の割合 {a.誰が決めるか.mean() * 100:.0f}%", flush=True)

L = ["# 人が「md に書いといて」と頼んだとき、何を書けと言ったか", "",
     f"作り方: `analyses/mdmatch/write_requests.py`。人が頼んだ md への書き込み {len(d):,} 件の発話から、",
     "頼みの文だけを取り出して分けた(重複を除いて " + f"{len(a):,} 文)。", "",
     "| 分類 | 文 | 割合 |", "|---|---|---|"]
for k, n in a.分類.value_counts().items():
    L.append(f"| {k} | {n} | {n / len(a) * 100:.0f}% |")
L += ["", "## 「誰が決めるか」を頼んだ文(全部)", ""]
for t in a[a.誰が決めるか].文:
    L.append(f"- 「{t}」")
L += ["", "## 「丸投げ」の例(何を書くかをエージェントに任せている)", ""]
for t in a[a.分類 == "丸投げ"].文.head(10):
    L.append(f"- 「{t}」")
open("docs/results/write_requests_examples.md", "w").write("\n".join(L))
print("  → docs/results/write_requests_examples.md", flush=True)

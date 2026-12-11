"""2026-12-10: 方針は汎化できるか —— 言い回しではなく「何について決めているか」で見る。

なぜ
  policy_generality.py で行の完全一致を見たら、E/P/X のどれも約 9 割が 1 リポジトリだけだった。
  だがこれは**言い回しが違うだけ**かもしれない(「never push without asking」と
  「Do not push unless the user explicitly requests it」は同じ方針)。
  ユーザーの問い「プロジェクトごとに方針も変わるのか、汎化できるのか」に答えるには、
  **何について決めているか(対象)**の単位で数える必要がある。

  あわせて policy_generality.py では **entireio/cli(このデータセット自身の開発ツール)**が混ざっていた
  (「33 リポジトリ・著者 1 人」の行はすべてこれ)。ここでは除く。

やったこと
  (1) 行は policy_generality.py と同じ正規化。entireio のリポジトリを除く。
  (2) E(誰が・どう進めるか)/ P(規則・方針)の印が付いた行について、**対象の語**を当てる
      (commit・push・merge/PR・依存・CI・デプロイ/リリース・マイグレーション・秘密情報・テスト・
       整形/lint・ドキュメント・スキーマ/DB・設定/環境変数・削除・API・ログ)。
      1 行が複数の対象に当たることは許す(「don't commit secrets」は commit と 秘密情報)。
  (3) 対象ごとに **何リポジトリ・何人がその対象について規則を書いているか**を数える。
      汎化の指標は「その対象の規則を持つリポジトリの割合」。
  (4) 同じ対象の中で、**実際の書き方が何通りあるか**(異なる正規化行の数 / リポジトリ数)も出す。
      これが 1 に近いほど「みんな違う言い方で同じことを書いている」= 雛形にする価値がある。
  (5) 対象ごとに実例を 8 行ずつ書き出す(数字だけでなく貼れる形を見るため)。

出力
  data/derived/policy_topics.csv           対象 × 種類 × 広がり
  data/derived/policy_topics_examples.md   対象ごとの実例

再現手順
  docker compose run --rm -T app python analyses/mdgeneral/policy_topics.py(約 2 分)
"""
import os
import re

import duckdb
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

MARK = re.compile(r"^\s*(?:#{1,6}\s*|[-*+]\s+|\d+[.)]\s+|>\s*)+")
WS = re.compile(r"\s+")


def norm(t):
    s = str(t).strip()
    if s.startswith("```"):
        return ""
    s = WS.sub(" ", MARK.sub("", s)).strip()
    if len(s) < 15 or not re.search(r"[\w぀-ヿ一-鿿]", s):
        return ""
    return s


E = re.compile(
    # 2026-12-10: はじめ \b(approval|permission|authorization)\b だけで拾っていたら、
    # OAuth・JWT・permission_sets.rs のような**ソフトウェアの権限**の記述が大量に混ざった。
    # 人を指す語(user/human/operator/owner/maintainer)か explicit を必ず要るようにした。
    r"(?i)\bask (?:the )?(?:user|human|me|operator|owner|maintainer)\b"
    r"|\bask (?:first|before|for permission)\b"
    r"|\bexplicit(?:ly)?\s+(?:user\s+)?(?:approval|permission|request(?:ed)?|consent|instruction|sign[- ]?off|asked|told|approved|requested)\b"
    r"|\b(?:without|unless|until)\b[^.]{0,50}\b(?:explicit|user|human|operator|owner|maintainer)\b[^.]{0,30}"
    r"\b(?:approval|permission|consent|sign[- ]?off|asks?|asked|request|requests?|requested|approves?|approved|says?|instruct)\b"
    r"|\b(?:user|human|operator|owner|maintainer)(?:'s)?\s+(?:approval|permission|consent|sign[- ]?off|review|decision|confirmation)\b"
    r"|\b(?:the )?(?:user|human|operator|owner)\s+(?:will|does|must|should|is responsible|decides|reviews)\b"
    r"|\bhuman (?:in the loop|review|approval)\b"
    r"|\bconfirm with (?:the )?(?:user|human|me)\b"
    r"|\bnever decide unilaterally\b|\bdefer to (?:the )?(?:user|human)\b"
    r"|ユーザーに(?:確認|承認|聞)|許可を(?:求め|得|取)|勝手に|確認してから|承認を")
P = re.compile(
    r"(?i)\b(?:always|never|must|must not|should|should not|do not|don'?t|avoid|ensure|require[sd]?)\b"
    r"|\b(?:rule|policy|convention|standard|guideline|invariant|constraint)s?\b"
    r"|必ず|してはいけない|しないこと|原則|方針|規約")

TOPIC = {
    "commit": r"(?i)\bcommit(?:s|ting|ted)?\b|コミット",
    "push": r"(?i)\bpush(?:es|ing|ed)?\b|プッシュ",
    "merge/PR": r"(?i)\bmerg(?:e|es|ing|ed)\b|\bpull request\b|\bPR\b|マージ",
    "依存": r"(?i)\bdependenc(?:y|ies)\b|\b(?:npm|pip|cargo|go get|yarn|pnpm)\s+(?:install|add)\b|\bpackage\b.{0,20}\badd\b|依存",
    "CI": r"(?i)\bCI\b|\bgithub actions?\b|\bworkflow file\b|\bpipeline\b",
    "デプロイ/リリース": r"(?i)\bdeploy(?:s|ing|ment)?\b|\brelease[sd]?\b|\bpublish(?:es|ing|ed)?\b|\bproduction\b|デプロイ|リリース|本番",
    "マイグレーション": r"(?i)\bmigrat(?:e|ion|ions)\b|マイグレ",
    "秘密情報": r"(?i)\bsecret[s]?\b|\bcredential[s]?\b|\bAPI key[s]?\b|\btoken[s]?\b|\b\.env\b|秘密|鍵",
    "テスト": r"(?i)\btest(?:s|ing)?\b|\bcoverage\b|テスト",
    "整形/lint": r"(?i)\blint(?:er|ing)?\b|\bformat(?:ter|ting)?\b|\bprettier\b|\bruff\b|\bgofmt\b|整形",
    "ドキュメント": r"(?i)\bdocumentation\b|\bREADME\b|\bdocs?\b|ドキュメント",
    "スキーマ/DB": r"(?i)\bschema\b|\bdatabase\b|\bSQL\b|\btable\b|スキーマ",
    "設定/環境": r"(?i)\bconfig(?:uration)?\b|\benvironment variable\b|\benv var\b|設定|環境変数",
    "削除": r"(?i)\bdelete[sd]?\b|\bremov(?:e|es|ing|ed)\b|\brm -rf\b|\bdrop\b|削除",
    "API": r"(?i)\bAPI (?:endpoint|route|contract|surface)\b|\bbreaking change\b|\bbackward[s]? compat",
    "ログ": r"(?i)\blog(?:s|ging)?\b|ログ",
}
TOPIC = {k: re.compile(v) for k, v in TOPIC.items()}

print("== md の行(entireio を除く)==")
ent = con.sql("select distinct repo_id from 'data/derived/tool_calls_cond.parquet' where is_entireio").df().repo_id.tolist()
d = con.sql("select repo_id, file, text, author from 'data/derived/def_additions.parquet'").df()
d = d[~d.repo_id.isin(ent)].copy()
d["line"] = d.text.map(norm)
d = d[d.line != ""].drop_duplicates(subset=["repo_id", "file", "line"])
NR = d.repo_id.nunique()
print(f"  {len(d):,} 行・{NR:,} リポジトリ(entireio の {len(ent)} 本を除いた)")

d["種類"] = d.line.map(lambda s: "E 誰が・どう進めるか" if E.search(s) else ("P 規則・方針" if P.search(s) else None))
k = d[d.種類.notna()].copy()
print(k.種類.value_counts().to_string())

rows, ex = [], {}
for tp, rx in TOPIC.items():
    for kd, g in k[k.line.str.contains(rx, regex=True)].groupby("種類"):
        rows.append({"対象": tp, "種類": kd, "行": len(g),
                     "リポジトリ": g.repo_id.nunique(), "著者": g.author.nunique(),
                     "リポジトリの割合(%)": round(g.repo_id.nunique() / NR * 100, 1),
                     "異なる書き方": g.line.nunique(),
                     "書き方/リポジトリ": round(g.line.nunique() / g.repo_id.nunique(), 2)})
        ex.setdefault(tp, {})[kd] = g
t = pd.DataFrame(rows)
t.to_csv(f"{OUT}/policy_topics.csv", index=False)

for kd in ["E 誰が・どう進めるか", "P 規則・方針"]:
    print(f"\n== {kd}:何について決めているか ==")
    print(t[t.種類 == kd].sort_values("リポジトリの割合(%)", ascending=False)
          [["対象", "行", "リポジトリ", "著者", "リポジトリの割合(%)", "異なる書き方", "書き方/リポジトリ"]].to_string(index=False))

with open(f"{OUT}/policy_topics_examples.md", "w", encoding="utf-8") as f:
    f.write("# 対象ごとの実例(entireio を除く、原文のまま・研究の内部用)\n\n")
    f.write("作り方: `analyses/mdgeneral/policy_topics.py`\n\n")
    for tp in TOPIC:
        f.write(f"## {tp}\n\n")
        for kd, g in ex.get(tp, {}).items():
            f.write(f"### {kd}({g.repo_id.nunique()} リポジトリ・{g.author.nunique()} 人)\n\n")
            for s in g.drop_duplicates("line").sample(min(8, g.line.nunique()), random_state=0).line:
                f.write(f"- {s[:200]}\n")
            f.write("\n")
print(f"\n{OUT}/policy_topics_examples.md を書いた")

# 印の確かめ: E の行を seed 0 で 20 件
import os as _os
_os.makedirs(f"{OUT}/audit_samples", exist_ok=True)
a = k[k.種類.str.startswith("E")].drop_duplicates("line").sample(20, random_state=0)[["repo_id", "line"]].copy()
a["判定"] = ""
a.to_csv(f"{OUT}/audit_samples/policy_topics_E.tsv", sep="\t", index=False)
print("E の確かめ用 20 件を書いた")

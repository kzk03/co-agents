"""2026-12-12: 新しい 7 論点は md に書かれているか(主張 178 の次)。

なぜ
  主張 104 で、既存の 8 論点について「誰が決めるか」まで書いてある論点は**中央値 0 個**、
  1 つ以上あるのは 22.9% のリポジトリだけ、と分かった。
  主張 178 で、止めの言葉から拾える規則の **69.1%** は 8 論点に入らず、**新しい 7 論点**が見つかった。
  **7 論点も書かれていないなら、穴は 8 論点ぶんではなく 15 論点ぶん**だと言える。
  逆に 7 論点のほうは書かれているなら、「書く論点は選ばれている」という別の話になる。

やったこと
  `analyses/mdgeneral/checklist_coverage.py` と**同じ作り**にそろえる:
    - md の行は `def_additions.parquet`(entireio を除く)
    - E(誰が決めるかまで書いてある)/ P(規則だけ)の印は 104 と同じものを使う
    - 論点ごとに、リポジトリ単位で E / P / 無し を出す
  論点は主張 178 で名付けた 7 つ。
  **既存の 8 論点も同じ流れで出し直して、横に並べる**(104 の数字と合うかの確かめにもなる)。

  **印の確かめ**: 新しい 7 論点に当たった行を 20 行読む。

出力
  data/derived/new_topics_in_md.csv
  data/derived/audit_samples/new_topics_in_md.tsv

再現手順
  docker compose run --rm -T app python analyses/decision/new_topics_in_md.py(約 3 分)
"""
import os
import re

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
os.makedirs(f"{OUT}/audit_samples", exist_ok=True)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

MARK = re.compile(r"^\s*(?:#{1,6}\s*|[-*+]\s+|\d+[.)]\s+|>\s*)+")
WS = re.compile(r"\s+")
E = re.compile(
    r"(?i)\bask (?:the )?(?:user|human|me|operator|owner|maintainer)\b"
    r"|\bask (?:first|before|for permission)\b"
    r"|\bexplicit(?:ly)?\s+(?:user\s+)?(?:approval|permission|request(?:ed)?|consent|instruction|sign[- ]?off|asked|told|approved|requested)\b"
    r"|\b(?:without|unless|until)\b[^.]{0,50}\b(?:explicit|user|human|operator|owner|maintainer)\b[^.]{0,30}"
    r"\b(?:approval|permission|consent|sign[- ]?off|asks?|asked|request|requests?|requested|approves?|approved|says?|instruct)\b"
    r"|\b(?:user|human|operator|owner|maintainer)(?:'s)?\s+(?:approval|permission|consent|sign[- ]?off|review|decision|confirmation)\b"
    r"|\b(?:the )?(?:user|human|operator|owner)\s+(?:will|does|must|should|is responsible|decides|reviews)\b"
    r"|\bhuman (?:in the loop|review|approval)\b|\bconfirm with (?:the )?(?:user|human|me)\b"
    r"|\bnever decide unilaterally\b|\bdefer to (?:the )?(?:user|human)\b"
    r"|ユーザーに(?:確認|承認|聞)|許可を(?:求め|得|取)|勝手に|確認してから|承認を")
P = re.compile(
    r"(?i)\b(?:always|never|must|must not|should|should not|do not|don'?t|avoid|ensure|require[sd]?)\b"
    r"|\b(?:rule|policy|convention|standard|guideline|invariant|constraint)s?\b"
    r"|必ず|してはいけない|しないこと|原則|方針|規約")

OLD = {
    "commit する": r"(?i)\bcommit(?:s|ting|ted)?\b|コミット",
    "push する": r"(?i)\bpush(?:es|ing|ed)?\b|プッシュ",
    "merge / PR を出す": r"(?i)\bmerg(?:e|es|ing|ed)\b|\bpull request\b|\bPR\b|マージ",
    "デプロイ / リリースする": r"(?i)\bdeploy(?:s|ing|ment)?\b|\brelease[sd]?\b|\bpublish(?:es|ing|ed)?\b|デプロイ|リリース|本番",
    "消す": r"(?i)\bdelete[sd]?\b|\bremov(?:e|es|ing|ed)\b|\brm -rf\b|削除",
    "依存を足す": r"(?i)\bdependenc(?:y|ies)\b|\b(?:npm|pip|cargo|yarn|pnpm)\s+(?:install|add)\b|依存",
    "テストを書く / 落ちたテストを扱う": r"(?i)\btest(?:s|ing)?\b|\bcoverage\b|テスト",
    "秘密情報を扱う": r"(?i)\bsecret[s]?\b|\bcredential[s]?\b|\bAPI key[s]?\b|\b\.env\b|秘密|鍵",
}
NEW = {
    "どの道具・ライブラリを使うか":
        r"(?i)\b(?:use|prefer|stick to|standardi[sz]e on)\b[^.]{0,40}\b(?:instead of|over|rather than|not)\b"
        r"|\bpackage manager\b|\btooling\b|\bprefer\s+\w+\s+(?:to|over)\b"
        r"|\b(?:use|prefer)\s+(?:bun|pnpm|yarn|uv|poetry|ruff|biome|vite|esbuild)\b"
        r"|ツールは|ライブラリは|の代わりに",
    "どこに書いてよいか(触ってよい場所)":
        r"(?i)\b(?:do not|don'?t|never)\s+(?:touch|modify|edit|write to|create|place)\b"
        r"|\boutside (?:of )?(?:this|the)\s+(?:folder|directory|dir|repo|project)\b"
        r"|\bonly\s+(?:in|under|within|inside)\b[^.]{0,30}\b(?:folder|directory|dir|path|repo)\b"
        r"|\b(?:belongs?|goes?|should live|must live)\s+(?:in|under)\b"
        r"|触らない|触っては|の外|配置",
    "依存の向き・構造":
        r"(?i)\bone[- ]way\b|\b(?:circular|cyclic)\s+(?:import|dependenc)\w*"
        r"|\b(?:import|dependenc\w+)\s+(?:direction|cycle|graph)\b"
        r"|\blayer(?:ing|ed|s)?\b|\bcoupling\b|\babstraction\b|\barchitectur\w+\b"
        r"|\bdo(?:es)? not (?:import|depend on)\b|依存の向き|循環|レイヤ",
    "使うバージョン":
        r"(?i)\bversion\s+(?:is |must |should |pinned|lock)|\bpin(?:ned|ning)?\b"
        r"|\b(?:node|python|go|rust|java)\s+\d+(?:\.\d+)?\b|\bminimum\s+version\b"
        r"|バージョンは|固定",
    "どこまで進んでよいか / 先に計画を出すか":
        r"(?i)\bplan\s+(?:first|before)\b|\bbefore (?:you )?(?:start|begin|implement|proceed|writing)\b"
        r"|\bdo(?:n'?t| not)\s+(?:move on|proceed|jump|continue|go ahead)\b"
        r"|\bstop\s+(?:after|at|once)\b|\bout of scope\b|\bscope\b"
        r"|計画を|先に出|進めないで|勝手に進",
    "その場しのぎを認めるか":
        r"(?i)\b(?:hack|hacky|workaround|quick fix|band[- ]?aid|patch over|temporary fix|stopgap)\b"
        r"|\bproper(?:ly)?\s+(?:fix|solution|implementation)\b|\broot cause\b"
        r"|その場しのぎ|応急|根本",
    "利用者に警告を出すか":
        r"(?i)\bwarn(?:ing)?\b[^.]{0,40}\b(?:user|end[- ]user|caller)\b"
        r"|\b(?:user|end[- ]user)\b[^.]{0,40}\bwarn(?:ing|ed)?\b"
        r"|\bprompt the user\b|\bnotify (?:the )?user\b|利用者に(?:警告|知らせ)",
}
OLD = {k: re.compile(v) for k, v in OLD.items()}
NEW = {k: re.compile(v) for k, v in NEW.items()}


def norm(t):
    s = str(t).strip()
    if s.startswith("```"):
        return ""
    s = WS.sub("", MARK.sub("", s)) if False else WS.sub(" ", MARK.sub("", s)).strip()
    if len(s) < 15 or not re.search(r"[\w぀-ヿ一-鿿]", s):
        return ""
    return s


ent = con.sql("select distinct repo_id from 'data/derived/tool_calls_cond.parquet' where is_entireio").df()
d = con.sql("select repo_id, file, text from 'data/derived/def_additions.parquet'").df()
d = d[~d.repo_id.isin(ent.repo_id)].copy()
d["line"] = d.text.map(norm)
d = d[d.line != ""].drop_duplicates(subset=["repo_id", "file", "line"])
NR = d.repo_id.nunique()
d["E"] = d.line.str.contains(E, regex=True)
d["P"] = d.line.str.contains(P, regex=True)
print(f"== md の行 {len(d):,}・リポジトリ {NR:,} ==")

rows = []
for grp, T in [("既存の 8 論点(主張 104)", OLD), ("新しい 7 論点(主張 178)", NEW)]:
    for k, rx in T.items():
        g = d[d.line.str.contains(rx, regex=True)]
        e = g[g.E].repo_id.nunique()
        p = g[g.P & ~g.E].repo_id.nunique()
        rows.append({"群": grp, "論点": k,
                     "E 誰が決めるかまで(%)": round(e / NR * 100, 1),
                     "P 規則だけ(%)": round(p / NR * 100, 1),
                     "無し(%)": round((NR - e - p) / NR * 100, 1),
                     "行": len(g)})
t = pd.DataFrame(rows)
for grp in t.群.unique():
    print(f"\n== {grp} ==")
    print(t[t.群 == grp].drop(columns="群").sort_values("E 誰が決めるかまで(%)", ascending=False).to_string(index=False))

for grp, T in [("既存の 8", OLD), ("新しい 7", NEW)]:
    cnt = pd.Series(0, index=d.repo_id.unique())
    for k, rx in T.items():
        g = d[d.line.str.contains(rx, regex=True) & d.E]
        cnt = cnt.add(pd.Series(1, index=g.repo_id.unique()), fill_value=0)
    print(f"\n  {grp} 論点のうち『誰が決めるか』まで書いてある数: "
          f"中央値 {cnt.median():.0f} 個・平均 {cnt.mean():.2f} 個・1 つ以上あるリポジトリ {(cnt>0).mean()*100:.1f}%")

t.to_csv(f"{OUT}/new_topics_in_md.csv", index=False)
a = []
for k, rx in NEW.items():
    g = d[d.line.str.contains(rx, regex=True)]
    for x in g.drop_duplicates("line").sample(min(3, g.line.nunique()), random_state=0).itertuples():
        a.append({"論点": k, "行": x.line[:150], "E": x.E, "判定": ""})
pd.DataFrame(a).to_csv(f"{OUT}/audit_samples/new_topics_in_md.tsv", sep="\t", index=False)
print(f"\n{OUT}/new_topics_in_md.csv と 確かめ用 {len(a)} 行を書いた")

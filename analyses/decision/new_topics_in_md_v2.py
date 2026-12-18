"""2026-12-12: 新しい 7 論点のうち、印が緩かった 3 つを締め直す(主張 179 の残り)。

なぜ
  `docs/research/direction_rules_live_in_chat.md` の「次にやること (9)」。
  主張 179 で、新しい 7 論点の印を 21 行読むと、はっきり 7 行・広く取れば 14 行(8 論点の E の印は
  16/20)と分かった。弱いと名指しされたのは 3 つ:
    - 依存の向き・構造: architectur+ワイルドカード 単体が、見出し `## Architecture` やファイル名への
      言及(`docs/ARCHITECTURE.md`)まで拾っていた
    - 使うバージョン: pin/pinned/pinning 単体が、`pinned wiring`(テストの話)のような
      無関係な「pin」まで拾っていた
    - どこまで進んでよいか: `\bscope\b` 単体が、見出しの `## Scope` や製品名の `Scope` まで拾っていた
  `new_topics_in_md.py` は直さず(共有のため)、この 3 論点の正規表現だけを締めた版をここに複製する。

やったこと
  `new_topics_in_md.py` から E/P の印・データの作り・集計方法をそのまま複製し、
  3 論点の正規表現だけを変えた(他の 4 論点・8 論点は元のまま)。
    - 依存の向き・構造: `architectur\w+` 単体を外し、
      「must/should/follow + architecture」「architecture + decision/principle」のように、
      決定・原則を示す語と近接するときだけ拾う
    - 使うバージョン: `pin` の前後に version/dependency/number を要求する
    - どこまで進んでよいか: `\bscope\b` 単体を外し、`in scope only`・`within scope` を足す
      (`out of scope` は元のまま残す)
  締める前後の割合を並べて出し、締めた版の E 行を 20 行読んで精度を確かめる。

出力
  data/derived/new_topics_in_md_v2.csv
  data/derived/audit_samples/new_topics_in_md_v2.tsv

再現手順
  docker compose run --rm -T app python analyses/decision/new_topics_in_md_v2.py(約 3 分)
"""
import os
import re

import duckdb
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

# 元の 7 論点のうち、3 つだけ正規表現を締めた版。他の 4 つは new_topics_in_md.py と同一。
NEW_OLD = {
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
    "その場しのぎを認めるか":
        r"(?i)\b(?:hack|hacky|workaround|quick fix|band[- ]?aid|patch over|temporary fix|stopgap)\b"
        r"|\bproper(?:ly)?\s+(?:fix|solution|implementation)\b|\broot cause\b"
        r"|その場しのぎ|応急|根本",
    "利用者に警告を出すか":
        r"(?i)\bwarn(?:ing)?\b[^.]{0,40}\b(?:user|end[- ]user|caller)\b"
        r"|\b(?:user|end[- ]user)\b[^.]{0,40}\bwarn(?:ing|ed)?\b"
        r"|\bprompt the user\b|\bnotify (?:the )?user\b|利用者に(?:警告|知らせ)",
}
NEW_TIGHT = {
    "依存の向き・構造(締め直し)":
        r"(?i)\bone[- ]way\b|\b(?:circular|cyclic)\s+(?:import|dependenc)\w*"
        r"|\b(?:import|dependenc\w+)\s+(?:direction|cycle|graph)\b"
        r"|\blayer(?:ing|ed|s)?\b|\bcoupling\b"
        r"|\b(?:must|should|never|don'?t|follow|respect)\b[^.]{0,30}\barchitectur\w+\b"
        r"|\barchitectur\w+\b[^.]{0,30}\b(?:decision|principle|must|should|constraint)s?\b"
        r"|\bdo(?:es)? not (?:import|depend on)\b|依存の向き|循環|レイヤ",
    "使うバージョン(締め直し)":
        r"(?i)\bversion\s+(?:is |must |should |pinned|lock)"
        r"|\bpin(?:ned|ning)?\b[^.]{0,20}\b(?:version|dependenc\w*|to \d|at \d)\b"
        r"|\b(?:version|dependenc\w*)\b[^.]{0,20}\bpin(?:ned|ning)?\b"
        r"|\b(?:node|python|go|rust|java)\s+\d+(?:\.\d+)?\b|\bminimum\s+version\b"
        r"|バージョンは|固定",
    "どこまで進んでよいか / 先に計画を出すか(締め直し)":
        r"(?i)\bplan\s+(?:first|before)\b|\bbefore (?:you )?(?:start|begin|implement|proceed|writing)\b"
        r"|\bdo(?:n'?t| not)\s+(?:move on|proceed|jump|continue|go ahead)\b"
        r"|\bstop\s+(?:after|at|once)\b|\bout of scope\b|\bin scope only\b|\bwithin scope\b"
        r"|計画を|先に出|進めないで|勝手に進",
}
NEW = {**NEW_OLD, **NEW_TIGHT}
NEW = {k: re.compile(v) for k, v in NEW.items()}
# 締める前(主張 179)の 3 論点も比較のために残す
NEW_BEFORE = {
    "依存の向き・構造(締める前)":
        r"(?i)\bone[- ]way\b|\b(?:circular|cyclic)\s+(?:import|dependenc)\w*"
        r"|\b(?:import|dependenc\w+)\s+(?:direction|cycle|graph)\b"
        r"|\blayer(?:ing|ed|s)?\b|\bcoupling\b|\babstraction\b|\barchitectur\w+\b"
        r"|\bdo(?:es)? not (?:import|depend on)\b|依存の向き|循環|レイヤ",
    "使うバージョン(締める前)":
        r"(?i)\bversion\s+(?:is |must |should |pinned|lock)|\bpin(?:ned|ning)?\b"
        r"|\b(?:node|python|go|rust|java)\s+\d+(?:\.\d+)?\b|\bminimum\s+version\b"
        r"|バージョンは|固定",
    "どこまで進んでよいか / 先に計画を出すか(締める前)":
        r"(?i)\bplan\s+(?:first|before)\b|\bbefore (?:you )?(?:start|begin|implement|proceed|writing)\b"
        r"|\bdo(?:n'?t| not)\s+(?:move on|proceed|jump|continue|go ahead)\b"
        r"|\bstop\s+(?:after|at|once)\b|\bout of scope\b|\bscope\b"
        r"|計画を|先に出|進めないで|勝手に進",
}
NEW_BEFORE = {k: re.compile(v) for k, v in NEW_BEFORE.items()}


def norm(t):
    s = str(t).strip()
    if s.startswith("```"):
        return ""
    s = WS.sub(" ", MARK.sub("", s)).strip()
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
for grp, T in [("締める前(主張 179)", NEW_BEFORE), ("締め直し後", {k: v for k, v in NEW.items() if "締め直し" in k})]:
    for k, rx in T.items():
        g = d[d.line.str.contains(rx, regex=True)]
        e = g[g.E].repo_id.nunique()
        p = g[g.P & ~g.E].repo_id.nunique()
        rows.append({"群": grp, "論点": k,
                     "E 誰が決めるかまで(%)": round(e / NR * 100, 1),
                     "P 規則だけ(%)": round(p / NR * 100, 1),
                     "行": len(g)})
t = pd.DataFrame(rows)
print(t.drop(columns="群").to_string(index=False))

# 締め直した新 7 論点(他 4 つは元のまま)で、1 つ以上あるリポジトリ・中央値・平均を出し直す
cnt = pd.Series(0, index=d.repo_id.unique())
for k, rx in NEW.items():
    g = d[d.line.str.contains(rx, regex=True) & d.E]
    cnt = cnt.add(pd.Series(1, index=g.repo_id.unique()), fill_value=0)
print(f"\n  締め直した新 7 論点のうち『誰が決めるか』まで書いてある数: "
      f"中央値 {cnt.median():.0f} 個・平均 {cnt.mean():.2f} 個・1 つ以上あるリポジトリ {(cnt>0).mean()*100:.1f}%"
      f"(締める前は中央値 0 個・平均 0.12 個・9.4%、主張 179)")

t.to_csv(f"{OUT}/new_topics_in_md_v2.csv", index=False)

# 締め直した 3 論点の E 行を読む(各論点最大 7 行、計 20 件程度)
a = []
for k in NEW_TIGHT:
    g = d[d.line.str.contains(NEW[k], regex=True) & d.E]
    for x in g.drop_duplicates("line").sample(min(7, g.line.nunique()), random_state=0).itertuples():
        a.append({"論点": k, "行": x.line[:160], "判定": ""})
pd.DataFrame(a).to_csv(f"{OUT}/audit_samples/new_topics_in_md_v2.tsv", sep="\t", index=False)
print(f"\n{OUT}/new_topics_in_md_v2.csv と 確かめ用 {len(a)} 行を書いた")

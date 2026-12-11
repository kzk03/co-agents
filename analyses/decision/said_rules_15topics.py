"""2026-12-12: 拾った規則に 15 論点(既存 8 + 新しい 7)を当て直し、まだ「どれにも入らない」ものを読む。

なぜ
  `docs/research/direction_rules_live_in_chat.md` の「次にやること (6)」。
  `said_rules_all.py`(主張 178)は、拾った規則の形の文に**既存 8 論点**だけを当て、
  入らない 159 件(69.1%)を読んで**新しい 7 論点**を名付けた。
  しかし 7 論点はその 159 件を分類し直すところまではやっていない —— 名付けただけ。
  7 論点の正規表現は `new_topics_in_md.py`(md の行向け)に既にあるので、
  それを理由文にもそのまま当てて、**15 論点でもなお「どれにも入らない」ものが残るか**を見る。
  残りを読めば、本当に抜けている論点が分かる。

やったこと
  `said_rules_all.py` と同じ手順で規則の形の文(重複除く)を取り出し、
  既存 8 論点(`said_rules_all.py` の TOPIC)+ 新 7 論点(`new_topics_in_md.py` の NEW、
  md の行向けだが理由文にもそのまま適用)の 15 論点を当てる。
  **まだどれにも入らないもの**を行為ごとに書き出し、読む。

出力
  docs/results/said_rules_15topics.md
  data/derived/said_rules_15topics.csv

再現手順
  docker compose run --rm -T app python analyses/decision/said_rules_15topics.py(約 1 分)
"""
import os
import re

import duckdb
import pandas as pd

OUT = "data/derived"
os.makedirs(f"{OUT}/audit_samples", exist_ok=True)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

PASTE = re.compile(r"teammate-message|tool exec_command result|^\s*(?:#|```|/\w+\b)", re.M)
RULE = re.compile(r"(?i)\b(?:don'?t|do not|never|always|should|must|instead of|rather than)\b"
                  r"|使わ|使って|してから|ではなく|必ず|いつも|やめ")

# 既存 8 論点(said_rules_all.py と同じ)
OLD8 = {
    "commit する": r"(?i)\bcommit(?:s|ting|ted)?\b|コミット",
    "push する": r"(?i)\bpush(?:es|ing|ed)?\b|プッシュ",
    "merge / PR を出す": r"(?i)\bmerg(?:e|es|ing|ed)\b|\bpull request\b|\bPR\b|マージ",
    "テストを書く / 落ちたテスト": r"(?i)\btest(?:s|ing)?\b|\bcoverage\b|テスト",
    "依存を足す": r"(?i)\bdependenc(?:y|ies)\b|\b(?:npm|pip|cargo|yarn|pnpm|uv|bun)\s+(?:install|add)\b|依存",
    "デプロイ / リリース": r"(?i)\bdeploy\w*\b|\brelease[sd]?\b|\bpublish\w*\b|\bproduction\b|デプロイ|リリース|本番",
    "秘密情報": r"(?i)\bsecret[s]?\b|\bcredential[s]?\b|\bAPI key\b|\btoken[s]?\b|\.env\b|秘密|鍵",
    "消す": r"(?i)\bdelete[sd]?\b|\bremov(?:e|es|ing|ed)\b|\brm -rf\b|削除|消し",
}
# 新しい 7 論点(new_topics_in_md.py と同じ正規表現。md の行向けだが理由文にそのまま適用)
NEW7 = {
    "どの道具・ライブラリを使うか":
        r"(?i)\b(?:use|prefer|stick to|standardi[sz]e on)\b[^.]{0,40}\b(?:instead of|over|rather than|not)\b"
        r"|\bpackage manager\b|\btooling\b|\bprefer\s+\w+\s+(?:to|over)\b"
        r"|\b(?:use|prefer)\s+(?:bun|pnpm|yarn|uv|poetry|ruff|biome|vite|esbuild)\b"
        r"|ツールは|ライブラリは|の代わりに",
    "どこに書いてよいか": r"(?i)\b(?:do not|don'?t|never)\s+(?:touch|modify|edit|write to|create|place)\b"
        r"|\boutside (?:of )?(?:this|the)\s+(?:folder|directory|dir|repo|project)\b"
        r"|\bonly\s+(?:in|under|within|inside)\b[^.]{0,30}\b(?:folder|directory|dir|path|repo)\b"
        r"|\b(?:belongs?|goes?|should live|must live)\s+(?:in|under)\b"
        r"|触らない|触っては|の外|配置",
    "依存の向き・構造": r"(?i)\bone[- ]way\b|\b(?:circular|cyclic)\s+(?:import|dependenc)\w*"
        r"|\b(?:import|dependenc\w+)\s+(?:direction|cycle|graph)\b"
        r"|\blayer(?:ing|ed|s)?\b|\bcoupling\b|\babstraction\b|\barchitectur\w+\b"
        r"|\bdo(?:es)? not (?:import|depend on)\b|依存の向き|循環|レイヤ",
    "使うバージョン": r"(?i)\bversion\s+(?:is |must |should |pinned|lock)|\bpin(?:ned|ning)?\b"
        r"|\b(?:node|python|go|rust|java)\s+\d+(?:\.\d+)?\b|\bminimum\s+version\b"
        r"|バージョンは|固定",
    "どこまで進んでよいか": r"(?i)\bplan\s+(?:first|before)\b|\bbefore (?:you )?(?:start|begin|implement|proceed|writing)\b"
        r"|\bdo(?:n'?t| not)\s+(?:move on|proceed|jump|continue|go ahead)\b"
        r"|\bstop\s+(?:after|at|once)\b|\bout of scope\b|\bscope\b"
        r"|計画を|先に出|進めないで|勝手に進",
    "その場しのぎを認めるか": r"(?i)\b(?:hack|hacky|workaround|quick fix|band[- ]?aid|patch over|temporary fix|stopgap)\b"
        r"|\bproper(?:ly)?\s+(?:fix|solution|implementation)\b|\broot cause\b"
        r"|その場しのぎ|応急|根本",
    "利用者に警告を出すか": r"(?i)\bwarn(?:ing)?\b[^.]{0,40}\b(?:user|end[- ]user|caller)\b"
        r"|\b(?:user|end[- ]user)\b[^.]{0,40}\bwarn(?:ing|ed)?\b"
        r"|\bprompt the user\b|\bnotify (?:the )?user\b|利用者に(?:警告|知らせ)",
}
TOPIC = {k: re.compile(v) for k, v in {**OLD8, **NEW7}.items()}

v = con.sql("""select session_id, user_id, act, action, reason_text
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null
                 and length(coalesce(reason_text,'')) >= 10""").df()
v = v[(v.reason_text.str.len() < 300) & (~v.reason_text.str.match(r"\s*[#`]"))
      & (~v.reason_text.str.contains(PASTE, regex=True))].copy()
v["規則の形"] = v.reason_text.str.contains(RULE, regex=True)

r = v[v.規則の形].copy()
r["言葉"] = r.reason_text.map(lambda x: " ".join(str(x).split()))
r = r.drop_duplicates(subset=["言葉"])
for k, rx in TOPIC.items():
    r[k] = r.言葉.str.contains(rx, regex=True)
r["どれにも入らない"] = ~r[list(TOPIC)].any(axis=1)
print(f"== 規則の形(重複を除く){len(r):,} 件に 15 論点(既存 8 + 新 7)を当てた ==")
tt = pd.DataFrame({"件数": r[list(TOPIC)].sum().astype(int)})
tt["割合(%)"] = (tt.件数 / len(r) * 100).round(1)
print(tt.sort_values("件数", ascending=False).to_string())
print(f"\n  主張 178(8 論点だけ)の『どれにも入らない』: 159 件(69.1%)")
print(f"  **15 論点でも『どれにも入らない』: {int(r.どれにも入らない.sum()):,} 件"
      f"({r.どれにも入らない.mean()*100:.1f}%)**")

g = r[r.どれにも入らない]
with open("docs/results/said_rules_15topics.md", "w", encoding="utf-8") as f:
    f.write("# 15 論点でも「どれにも入らない」もの\n\n")
    f.write("作り方: `analyses/decision/said_rules_15topics.py`。原文のまま(研究の内部用)。\n\n")
    f.write(f"規則の形(重複を除く){len(r):,} 件に、既存 8 論点(主張 104・178)+ "
            f"新しい 7 論点(主張 178・179)の 15 論点を当てた。\n")
    f.write(f"**それでも「どれにも入らない」のは {len(g):,} 件({r.どれにも入らない.mean()*100:.1f}%)**"
            f"(8 論点だけでは 69.1%)。\n\n")
    f.write(f"行為の内訳: {g.act.value_counts().to_dict()}\n\n")
    for act, gg in g.groupby("act"):
        f.write(f"## {act}({len(gg)} 件)\n\n")
        for x in gg.itertuples():
            f.write(f"- 「{x.言葉[:180]}」\n")
        f.write("\n")
print(f"\ndocs/results/said_rules_15topics.md を書いた({len(g)} 件)")
r.to_csv(f"{OUT}/said_rules_15topics.csv", index=False)
print(f"{OUT}/said_rules_15topics.csv を書いた")

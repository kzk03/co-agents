"""2026-12-12: 全部の止めから「言われた規則」を拾い、8 論点に当てる(主張 177 の拡張)。

なぜ
  主張 177 は**コマンドの対がある止め 597 件**だけだった。
  だが規則を拾うのに要るのは**理由文だけ**で、対は要らない。
  人が打った理由文のある止めは **1,622 件**(主張 141)で、
  **いちばん多い `file_edit` の止めもここに入る**。広げる。

  さらに、拾った規則を**主張 104 の 8 論点**(commit・テスト・merge/PR・push・デプロイ・依存・秘密・削除)に
  当てて、**どれにも入らないもの**を新しい論点として出す(主張 105 で 11 論点を出したのと同じやり方)。

  **この分析が「会話履歴を見る理由」そのものになる**:
    - 主張 97・104: 誰が決めるかは md に**書かれていない**(8 論点で中央値 0 個)
    - 主張 174・176: **行動からは取れない**(行動から取れるのは言葉からも取れるものだけ)
    - 主張 177・ここ: **言葉からは取れる**
    → **規則は会話にしかない。**

やったこと
  `veto_labels` の止めで、人が打った理由文(10〜300 文字・貼り付けを除く)のある 1,622 件。
  規則の形の印(主張 177 と同じ)で拾い、**行為ごと**に数える。
  拾った文を 8 論点の正規表現に当て、**どれにも入らないもの**を書き出す。
  **印の確かめ**: 行為別に 20 件読む(とくに `file_edit`)。

出力
  docs/results/said_rules.md    書き直し(全部の止めから)
  data/derived/said_rules_all.csv

再現手順
  docker compose run --rm -T app python analyses/decision/said_rules_all.py(約 3 分)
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
WRITE = re.compile(r"(?i)claude\.md|agents?\.md|global memory|(?:add to|have a) memory|leave a note"
                   r"|remember this|書いといて|書いておいて|メモ")
TOPIC = {
    "commit する": r"(?i)\bcommit(?:s|ting|ted)?\b|コミット",
    "push する": r"(?i)\bpush(?:es|ing|ed)?\b|プッシュ",
    "merge / PR を出す": r"(?i)\bmerg(?:e|es|ing|ed)\b|\bpull request\b|\bPR\b|マージ",
    "テストを書く / 落ちたテスト": r"(?i)\btest(?:s|ing)?\b|\bcoverage\b|テスト",
    "依存を足す": r"(?i)\bdependenc(?:y|ies)\b|\b(?:npm|pip|cargo|yarn|pnpm|uv|bun)\s+(?:install|add)\b|依存",
    "デプロイ / リリース": r"(?i)\bdeploy\w*\b|\brelease[sd]?\b|\bpublish\w*\b|\bproduction\b|デプロイ|リリース|本番",
    "秘密情報": r"(?i)\bsecret[s]?\b|\bcredential[s]?\b|\bAPI key\b|\btoken[s]?\b|\.env\b|秘密|鍵",
    "消す": r"(?i)\bdelete[sd]?\b|\bremov(?:e|es|ing|ed)\b|\brm -rf\b|削除|消し",
}
TOPIC = {k: re.compile(v) for k, v in TOPIC.items()}

v = con.sql("""select session_id, user_id, act, action, reason_text
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null
                 and length(coalesce(reason_text,'')) >= 10""").df()
v = v[(v.reason_text.str.len() < 300) & (~v.reason_text.str.match(r"\s*[#`]"))
      & (~v.reason_text.str.contains(PASTE, regex=True))].copy()
v["規則の形"] = v.reason_text.str.contains(RULE, regex=True)
v["書けと言った"] = v.reason_text.str.contains(WRITE, regex=True)
print(f"== 人が打った理由文のある止め {len(v):,} ==")
print(f"  規則の形 {int(v.規則の形.sum()):,}({v.規則の形.mean()*100:.1f}%)")
print(f"  本人が『書いておいて』と言ったもの {int(v.書けと言った.sum()):,}({v.書けと言った.mean()*100:.1f}%)")
print("\n  行為ごとの『規則の形』:")
t = pd.DataFrame({"止め": v.act.value_counts(), "規則の形": v[v.規則の形].act.value_counts()}).fillna(0)
t["割合(%)"] = (t.規則の形 / t.止め * 100).round(1)
print(t.sort_values("規則の形", ascending=False).head(10).astype({"止め": int, "規則の形": int}).to_string())

r = v[v.規則の形].copy()
r["言葉"] = r.reason_text.map(lambda x: " ".join(str(x).split()))
r = r.drop_duplicates(subset=["言葉"])
for k, rx in TOPIC.items():
    r[k] = r.言葉.str.contains(rx, regex=True)
r["どれにも入らない"] = ~r[list(TOPIC)].any(axis=1)
print(f"\n  規則の形(重複を除く){len(r):,} 件の論点:")
tt = pd.DataFrame({"件数": r[list(TOPIC)].sum().astype(int)})
tt["割合(%)"] = (tt.件数 / len(r) * 100).round(1)
print(tt.sort_values("件数", ascending=False).to_string())
print(f"  **どれにも入らない {int(r.どれにも入らない.sum()):,} 件"
      f"({r.どれにも入らない.mean()*100:.1f}%)**")

with open("docs/results/said_rules.md", "w", encoding="utf-8") as f:
    f.write("# 人がその場で言った規則(止めたときの言葉)\n\n")
    f.write("作り方: `analyses/decision/said_rules_all.py`。原文のまま(研究の内部用)。\n\n")
    f.write("**なぜこの形か** —— **規則は会話にしかない**:\n\n")
    f.write("- 主張 97・104: 誰が決めるかは md に**書かれていない**(8 論点で中央値 0 個)\n")
    f.write("- 主張 174・176: **行動からは取れない**(行動から取れるのは言葉からも取れるものだけ)\n")
    f.write("- 主張 177・ここ: **言葉からは取れる**\n\n")
    f.write(f"人が打った理由文のある止め {len(v):,} 件のうち、"
            f"**規則の形の文は {int(v.規則の形.sum()):,} 件({v.規則の形.mean()*100:.1f}%)**。"
            f"重複を除くと {len(r):,} 件。\n")
    f.write(f"**本人が「書いておいて」と言ったものが {int(v.書けと言った.sum()):,} 件**。\n\n")
    f.write("## 既存の 8 論点(主張 104)に入るもの\n\n")
    for k in TOPIC:
        g = r[r[k]]
        if not len(g):
            continue
        f.write(f"### {k}({len(g)} 件)\n\n")
        for x in g.head(12).itertuples():
            f.write(f"- 【{x.act}】「{x.言葉[:150]}」\n")
        f.write("\n")
    f.write("## どれにも入らないもの(新しい論点の候補)\n\n")
    g = r[r.どれにも入らない]
    f.write(f"{len(g)} 件。行為の内訳: {g.act.value_counts().head(8).to_dict()}\n\n")
    for act, gg in g.groupby("act"):
        f.write(f"### {act}({len(gg)} 件)\n\n")
        for x in gg.head(10).itertuples():
            f.write(f"- 「{x.言葉[:150]}」\n")
        f.write("\n")
print(f"\ndocs/results/said_rules.md を書き直した({len(r)} 件)")

a = pd.concat([r[r.act == "file_edit"].head(12), r[r.act != "file_edit"].sample(8, random_state=0)])
a = a[["act", "言葉", "どれにも入らない"]].copy()
a["判定"] = ""
a.to_csv(f"{OUT}/audit_samples/said_rules_all.tsv", sep="\t", index=False)
pd.concat([t.assign(表="行為ごと"), tt.assign(表="論点")], ignore_index=False).to_csv(f"{OUT}/said_rules_all.csv")
print(f"{OUT}/audit_samples/said_rules_all.tsv に確かめ用 {len(a)} 件を書いた")

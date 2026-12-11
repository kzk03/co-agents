"""2026-12-12: 人がその場で言った「規則の文」を集めて、Human.md に貼れる形にする。

なぜ
  主張 174・176 で「**行動から取れるのは、言葉からも取れるものだけ**」と分かった。
  だったら**言葉のほうを拾う**のが筋。
  主張 167 で、止めの **88.0%** に言葉が残っていると分かっている。
  その中から**規則の形**の文を集めれば、Human.md の中身がそのまま出てくる。
  主張 105(前もって書けるのは 23.7%)に対して、**「後から拾えば何割か」**の答えにもなる。

やったこと
  止めたコマンドと通ったコマンドの対(597 件、人が打った理由文があるもの)から、
  **規則の形**の文を拾う(禁止・指定・いつも/必ず・ではなく、など)。
  拾った文を、**実際に何が変わったか**(止めたコマンド → 通ったコマンド)と並べて書き出す。
  あわせて、**本人が「書いておいて」と言っている**ものを数える
  (CLAUDE.md・global memory・メモ など。これは「書く要求」が実在する証拠)。
  **印の確かめ**: 20 件読んで、本当に規則かを数える。

出力
  docs/results/said_rules.md         Human.md に貼れる形(研究の内部用。原文のまま)
  data/derived/said_rules.csv        集計

再現手順
  docker compose run --rm -T app python analyses/decision/said_rules.py(約 2 分)
"""
import re

import duckdb
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
PASTE = re.compile(r"teammate-message|tool exec_command result|^\s*(?:#|```|/\w+\b)", re.M)
RULE = re.compile(r"(?i)\b(?:don'?t|do not|never|always|should|must|instead of|rather than)\b"
                  r"|使わ|使って|してから|ではなく|必ず|いつも|やめ")
WRITE = re.compile(r"(?i)claude\.md|agents?\.md|global memory|add to memory|leave a note|書いといて|書いておいて|メモ")

d = con.sql("select tool_call_id from 'data/derived/change_diff.parquet'").df()
v = con.sql("""select tool_call_id, user_id, repo_id, act, command, follow_cmd_k3, reason_text
               from 'data/derived/veto_labels.parquet' where not is_entireio""").df().drop_duplicates("tool_call_id")
m = d.merge(v, on="tool_call_id", how="inner")
m = m[m.command.notna() & m.follow_cmd_k3.notna()].drop_duplicates(["user_id", "command", "follow_cmd_k3"])
rt = m.reason_text.fillna("")
m = m[(rt.str.len() >= 10) & (rt.str.len() < 300) & (~rt.str.contains(PASTE, regex=True))].copy()
m["規則の形"] = m.reason_text.str.contains(RULE, regex=True)
m["書けと言った"] = m.reason_text.str.contains(WRITE, regex=True)
print(f"== 人が打った理由文つきの対 {len(m):,} ==")
print(f"  規則の形 {int(m.規則の形.sum()):,}({m.規則の形.mean()*100:.1f}%)")
print(f"  本人が『書いておいて』と言ったもの {int(m.書けと言った.sum()):,}"
      f"({m.書けと言った.mean()*100:.1f}%)・規則の形の中では "
      f"{int((m.規則の形 & m.書けと言った).sum()):,}")
print(f"  行為の内訳(規則の形):")
print("   " + m[m.規則の形].act.value_counts().head(6).to_dict().__str__())

r = m[m.規則の形].copy()
r["言葉"] = r.reason_text.map(lambda x: " ".join(str(x).split()))
r["止めた"] = r.command.map(lambda x: " ".join(str(x).split())[:150])
r["通った"] = r.follow_cmd_k3.map(lambda x: " ".join(str(x).split())[:150])
r = r.drop_duplicates(subset=["言葉"]).sort_values("act")

with open("docs/results/said_rules.md", "w", encoding="utf-8") as f:
    f.write("# 人がその場で言った規則(止めたときの言葉)\n\n")
    f.write("作り方: `analyses/decision/said_rules.py`。原文のまま(研究の内部用)。\n\n")
    f.write("**なぜこの形か**: 主張 174・176 で「**行動から取れるのは、言葉からも取れるものだけ**」"
            "と分かったので、**言葉のほうを拾う**。\n")
    f.write(f"止めたコマンドと通ったコマンドの対 {len(m):,} 件のうち、"
            f"**規則の形の文があるのは {len(r):,} 件({len(r)/len(m)*100:.1f}%)**。\n\n")
    f.write("**使い方**: 自分のプロジェクトで似たことを言っていないか見る。"
            "言っているなら、それは Human.md に書ける。\n\n")
    for act, g in r.groupby("act"):
        f.write(f"## {act}({len(g)} 件)\n\n")
        for x in g.itertuples():
            f.write(f"- **「{x.言葉[:160]}」**\n")
            f.write(f"  - 止めた: `{x.止めた[:110]}`\n")
            f.write(f"  - 通った: `{x.通った[:110]}`\n")
        f.write("\n")
print(f"\ndocs/results/said_rules.md に {len(r)} 件を書いた")

a = r.sample(min(20, len(r)), random_state=0)[["act", "言葉"]].copy()
a["判定"] = ""
a.to_csv(f"{OUT}/audit_samples/said_rules.tsv", sep="\t", index=False)
pd.DataFrame([{"対": len(m), "規則の形": len(r), "割合(%)": round(len(r) / len(m) * 100, 1),
               "書けと言った": int(m.書けと言った.sum())}]).to_csv(f"{OUT}/said_rules.csv", index=False)
print(f"{OUT}/audit_samples/said_rules.tsv に確かめ用 20 件を書いた")

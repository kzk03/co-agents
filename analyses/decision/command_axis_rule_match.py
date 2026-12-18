"""2026-12-12: コマンド側の却下案→採択案(723 対・7 軸)にも、理由文の「規則の形」を突き合わせる。

なぜ
  `docs/research/direction_rules_live_in_chat.md` の「次にやること (8)」。
  主張 182 は編集側(file_edit、276 対)だけで、各軸の対は 9〜99 件と少なかった。
  コマンド側(`change_diff.parquet`、723 対・7 軸: program/subcmd/flags/targets/message/
  steps/work_before)のほうが件数が多いので、より確かな「軸 × 規則の形」の対応が測れる。
  7 軸は主張 172 の `person_rule.py` が既に使っているものをそのまま使う(新しく作らない)。

やったこと
  `change_diff` の 723 対に `veto_labels` の reason_text を結合し、
  `said_rules_all.py` と同じ「規則の形」の印を当てた。
  軸は 1 対で複数当たりうる(例えば message と targets が同時に変わる)ので、
  「当たった軸のうち最初のもの」ではなく、**軸ごとに別々に**規則の形の割合を出す
  (軸は排他ではないことに注意。主張 182 の 5 分類とは単位が違う)。

出力
  data/derived/command_axis_rule_match.csv
  data/derived/audit_samples/command_axis_rule_match.tsv(読む用、message 軸を中心に 20 件)

再現手順
  docker compose run --rm -T app python analyses/decision/command_axis_rule_match.py(約 1 分)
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

PASTE = re.compile(r"teammate-message|tool exec_command result|^\s*(?:#|```|/\w+\b)", re.M)
RULE = re.compile(r"(?i)\b(?:don'?t|do not|never|always|should|must|instead of|rather than)\b"
                  r"|使わ|使って|してから|ではなく|必ず|いつも|やめ")

AX = ["program", "subcmd", "flags", "targets", "message", "steps", "work_before"]
d = con.sql("select * from 'data/derived/change_diff.parquet'").df()
v = con.sql("""select tool_call_id, session_id, user_id, repo_id, act, ts, label_k3, reason_text
               from 'data/derived/veto_labels.parquet' where not is_entireio""").df().drop_duplicates("tool_call_id")
c = d.merge(v, on="tool_call_id", how="inner")
print(f"== コマンド側の対 {len(c):,}・人 {c.user_id.nunique():,} ==")

c["理由文あり"] = c.reason_text.fillna("").str.len().ge(10) & ~c.reason_text.fillna("").str.match(r"\s*[#`]") \
    & ~c.reason_text.fillna("").str.contains(PASTE, regex=True)
c["規則の形"] = c.理由文あり & c.reason_text.fillna("").str.contains(RULE, regex=True)
print(f"  理由文あり {c.理由文あり.sum():,}・規則の形 {c.規則の形.sum():,}"
      f"({c[c.理由文あり].規則の形.mean()*100:.1f}%、理由文ありの中)")

rows = []
for ax in AX:
    sub = c[c[ax].astype(bool)]
    withr = sub[sub.理由文あり]
    rows.append({
        "軸": ax, "件数": len(sub), "理由文あり": len(withr),
        "規則の形": int(withr.規則の形.sum()),
        "規則の形の割合(理由文ありの中,%)": round(withr.規則の形.mean() * 100, 1) if len(withr) else np.nan,
    })
t = pd.DataFrame(rows).sort_values("規則の形", ascending=False)
print("\n== 軸ごとの『規則の形』の割合(軸は排他ではない) ==")
print(t.to_string(index=False))

# いちばん多い軸 message に絞って読む
mid = c[c.message.astype(bool) & c.理由文あり & c.規則の形].copy()
print(f"\n== message 軸(理由文あり・規則の形){len(mid)} 件 ==")
a = mid.copy()
a["人の言葉"] = a.reason_text.map(lambda x: " ".join(str(x).split())[:150])
a_n = min(20, len(a))
a_sample = a.sample(a_n, random_state=1)[["session_id", "act_x", "人の言葉"]].rename(
    columns={"act_x": "act"}).copy()
a_sample["判定(規則か/誤検出か)"] = ""
a_sample.to_csv(f"{OUT}/audit_samples/command_axis_rule_match.tsv", sep="\t", index=False)

t.to_csv(f"{OUT}/command_axis_rule_match.csv", index=False)
print(f"\n{OUT}/command_axis_rule_match.csv と 読む用 {a_n} 件"
      f"({OUT}/audit_samples/command_axis_rule_match.tsv)を書いた")

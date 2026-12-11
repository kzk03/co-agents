"""2026-12-12: 拾った規則は、その場を知らなくても読んで分かるか(展望の裏づけ)。

なぜ
  主張 178 で「止めの 16.0% は規則の形で言われている」、主張 180 で「95% 以上が md に書かれていない」
  と分かった。だが**拾ったものが使えるか**はまだ測っていない。
  拾った文が**その場の文脈を知らないと意味が通らない**なら、拾うだけでは成果物にならない。
  逆に**自己完結している**なら、拾って並べるだけで Human.md になる。
  「拾う仕組み」を作らずに**展望として出す**には、ここの裏づけが要る。

やったこと
  主張 178 で拾った規則 230 件について、**自己完結しているか**を 2 通りで測る。
  (1) 機械の目安(3 つ。どれも「文脈が要る」側の印):
      - **指示語だけで対象を指す**(`this` `that` `it` `these` `there` / 「これ」「それ」「ここ」)が
        あって、**具体物の語が無い**(ファイル名・コマンド名・大文字の識別子など)
      - **短すぎる**(20 文字未満)
      - **一人称の出来事**(`I just`, `I told`, 「さっき」「今」)—— その場の話
  (2) 目で読む: 20 件を「その場を知らなくても意味が通るか」で分ける。

  機械の目安は粗いので、**読みの結果を主**にする。

出力
  data/derived/rule_standalone.csv
  data/derived/audit_samples/rule_standalone.tsv  読む用 20 件

再現手順
  docker compose run --rm -T app python analyses/decision/rule_standalone.py(約 2 分)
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
DEIXIS = re.compile(r"(?i)\b(?:this|that|it|these|those|there|here)\b|これ|それ|この|その|ここ|あれ")
CONCRETE = re.compile(r"[\w.\-/]+\.(?:py|ts|tsx|js|json|ya?ml|toml|md|rs|go|sh|sql|rb|php|java|cs)\b"
                      r"|`[^`]{2,}`|\b[a-z]+[-_][a-z]+\b|\b(?:git|npm|pnpm|yarn|bun|uv|pip|docker|make|cargo"
                      r"|pytest|ruff|eslint|prettier|mypy|gh|ssh|curl)\b|\b[A-Z][a-zA-Z]{3,}[A-Z]\w*\b")
NOW = re.compile(r"(?i)\bI (?:just|told|said|asked|already)\b|\bwe (?:just|already)\b"
                 r"|さっき|今の|いまの|だけど今")

v = con.sql("""select session_id, act, reason_text from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null
                 and length(coalesce(reason_text,'')) >= 10""").df()
v = v[(v.reason_text.str.len() < 300) & (~v.reason_text.str.match(r"\s*[#`]"))
      & (~v.reason_text.str.contains(PASTE, regex=True))]
r = v[v.reason_text.str.contains(RULE, regex=True)].copy()
r["言葉"] = r.reason_text.map(lambda x: " ".join(str(x).split()))
r = r.drop_duplicates("言葉").reset_index(drop=True)
print(f"== 拾った規則 {len(r):,} 件 ==")

r["指示語だけ"] = r.言葉.str.contains(DEIXIS, regex=True) & ~r.言葉.str.contains(CONCRETE, regex=True)
r["短すぎる"] = r.言葉.str.len() < 20
r["その場の話"] = r.言葉.str.contains(NOW, regex=True)
r["文脈が要る(目安)"] = r[["指示語だけ", "短すぎる", "その場の話"]].any(axis=1)
t = pd.DataFrame({
    "印": ["指示語だけで対象を指す", "短すぎる(20 文字未満)", "その場の話(I just / さっき)",
           "どれかに当たる = 文脈が要る", "どれにも当たらない = 自己完結(目安)"],
    "件数": [int(r.指示語だけ.sum()), int(r.短すぎる.sum()), int(r.その場の話.sum()),
             int(r["文脈が要る(目安)"].sum()), int((~r["文脈が要る(目安)"]).sum())]})
t["割合(%)"] = (t.件数 / len(r) * 100).round(1)
print("\n== 機械の目安 ==")
print(t.to_string(index=False))
print(f"\n  言葉の長さ 四分位: {[int(x) for x in r.言葉.str.len().quantile([.25,.5,.75])]} 文字")

a = r.sample(20, random_state=0)[["act", "言葉", "文脈が要る(目安)"]].copy()
a["言葉"] = a.言葉.str[:150]
a["読んだ判定"] = ""
a.to_csv(f"{OUT}/audit_samples/rule_standalone.tsv", sep="\t", index=False)
t.to_csv(f"{OUT}/rule_standalone.csv", index=False)
print(f"\n{OUT}/audit_samples/rule_standalone.tsv に読む用 20 件を書いた")

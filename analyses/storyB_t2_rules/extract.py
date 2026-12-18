"""案 L の 1:md に足された「X instead of Y」型の規則を取り出す(2026-12-15、トラック 2)。

何をしたか: def_additions(定義ファイルに足された行、repo・日時・ファイルつき)の行から、
  「use `X` instead of / rather than / not / over `Y`」「`X` instead of `Y`」「prefer `X` over `Y`」の形を正規表現で取る(X・Y はバッククォートの中)。
  同じ repo・同じ (X, Y) は最初に足された日時を規則の始まりにする。entireio は除く。
  X・Y のうち、コマンドの語(先頭がコマンドらしいもの)とコードの語に分ける目安も付ける(後で読む)。
データ: data/derived/def_additions.parquet
出力: data/derived/storyB_t2_rules.parquet(repo, file, date, X, Y, line)・標準出力
再現: docker compose run --rm -T app python analyses/storyB_t2_rules/extract.py
"""
import re

import pandas as pd

d = pd.read_parquet("data/derived/def_additions.parquet")
d = d[d.repo_id != "entireio/cli"]
R = [re.compile(r"\buse\s+`([^`]{1,50})`[^`]{0,30}?\b(?:instead of|rather than|not|over)\s+`([^`]{1,50})`", re.I),
     re.compile(r"\bprefer\s+`([^`]{1,50})`[^`]{0,30}?\b(?:over|to|instead of)\s+`([^`]{1,50})`", re.I),
     re.compile(r"`([^`]{1,50})`\s*(?:,\s*)?(?:instead of|rather than|not)\s+`([^`]{1,50})`", re.I)]
rows = []
for r in d.itertuples():
    t = r.text or ""
    for p in R:
        for m in p.finditer(t):
            x, y = m.group(1).strip(), m.group(2).strip()
            if x and y and x != y:
                rows.append(dict(repo_id=r.repo_id, file=r.file, date=r.date, X=x, Y=y, line=t.strip()[:300]))
        if rows and rows[-1]["line"] == t.strip()[:300] and rows[-1]["repo_id"] == r.repo_id:
            break
x = pd.DataFrame(rows).sort_values("date").drop_duplicates(["repo_id", "X", "Y"])
x.to_parquet("data/derived/storyB_t2_rules.parquet", index=False)
print(f"規則 {len(x)}・repo {x.repo_id.nunique()}")
print(x.file.str.split("/").str[-1].value_counts().head(8).to_dict())
for r in x.sample(min(40, len(x)), random_state=0).itertuples():
    print(f"  {r.repo_id[:30]:30s} {r.X[:30]:30s} ← {r.Y[:30]}")

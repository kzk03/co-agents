"""E3: 定義ファイル(CLAUDE.md・AGENTS.md など)に後から足された行から、「人に確認させる / それをするな」という規則だけを抜き出す。

判定は analyses/ask/_tight.py の厳しい判定(禁止・確認の言い回しが、行為の動詞に直接かかる)を使う。
技術的な説明文(「approval」「permission」が技術用語として出る行)を減らすため、さらに次を除く:
  表の行(| で始まる)、コードブロック風の行(` で始まる、インデントの深いもの)、200 字を超える長い行
出力: data/derived/def_rules.parquet(1 行 = 足された規則 × 行為)、件数と例を表示
実行: docker compose run --rm -T app python analyses/rules/def_rules.py
"""
import sys

import pandas as pd

sys.path.insert(0, "analyses/ask")
from _tight import tight  # noqa: E402

ACTS = {"git_commit": "commit", "git_push": "push", "gh_pr_create": "PR の作成", "gh_pr_merge": "merge",
        "deploy": "deploy", "publish": "publish", "delete": "削除", "pkg_install": "依存の追加"}
d = pd.read_parquet("data/derived/def_additions.parquet")
d = d[d.repo_id != "entireio/cli"]
t = d.text.str.strip()
d = d[~t.str.startswith(("|", "`", "    ")) & (t.str.len() <= 200)]
rows = []
for act, name in ACTS.items():
    rx = tight(act)
    hit = d[d.text.map(lambda s: bool(rx.search(s)))]
    rows.append(hit.assign(act=name)[["repo_id", "commit", "date", "author", "file", "text", "act"]])
r = pd.concat(rows, ignore_index=True)
r.to_parquet("data/derived/def_rules.parquet", index=False)
r["month"] = r.date.dt.tz_convert(None).dt.to_period("M").astype(str)
print(f"足された行 {len(d):,} のうち、人に確認させる規則: {r.text.nunique()} 行、{r.repo_id.nunique()} リポジトリ")
print("行為ごと:", r.act.value_counts().to_dict())
print("月ごと(2026 年):", r[r.month >= "2026-01"].groupby("month").text.nunique().to_dict())
print("\n例(無作為 20 行):")
for x in r.drop_duplicates("text").sample(20, random_state=7).itertuples():
    print(f"  [{x.act}] {x.text[:150]}")

# 「人に聞け」型と「するな」型に分ける
import re  # noqa: E402
ASK = re.compile(r"(?i)\b(ask|asked|check with|confirm|confirmation|approv|permission|unless (i|the user|explicitly|asked|requested|told)|"
                 r"explicit(ly)? (request|ask|instruct)|wait for|sign-?off|go-ahead)\b|確認|許可|承認|頼まれ|指示")
r["kind"] = r.text.map(lambda s: "人に聞け" if ASK.search(s) else "するな")
u = r.drop_duplicates(["text", "act"])
print("\n型ごと(行 × 行為):", u.kind.value_counts().to_dict())
print(pd.crosstab(u.act, u.kind).to_string())
print("\n「人に聞け」の例:")
for x in u[u.kind == "人に聞け"].sample(10, random_state=3).itertuples():
    print(f"  [{x.act}] {x.text[:150]}")
r.to_parquet("data/derived/def_rules.parquet", index=False)

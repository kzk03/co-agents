"""PP2: AIDev の人のレビューの文を、SWE-chat の止めた理由と同じ語の型(lib/reason_words.py)と、決定権の言い回しで分けて比べる。
対象: 人(bot でない)のレビューで本文のあるもの。(a) CHANGES_REQUESTED、(b) マージされずに閉じた PR へのレビュー。
比べる相手: SWE-chat の止めた理由の型(data/derived/reason_types.parquet)。
出力: data/derived/aidev_review_reasons.csv
実行: docker compose run --rm -T app python analyses/aidev/review_reasons.py
"""
import re
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from reason_words import RX  # noqa: E402

DEC = re.compile(r"(?i)\b(myself|i'?ll (do|handle|fix|merge)|manually|not yet|wait|hold|don'?t merge|do not merge|no need|unnecessary|"
                 r"not needed|close this|won'?t merge|we don'?t want)\b")
rv = duckdb.sql("""select r.pr_id, upper(r.state) st, r.body, p.state pst, p.merged_at
                   from 'data/aidev/pr_reviews.parquet' r join 'data/aidev/pull_request.parquet' p on p.id = r.pr_id
                   where lower(coalesce(r.user_type, '')) <> 'bot' and length(coalesce(r.body, '')) >= 10""").df()
rv["closed_unmerged"] = (rv.pst == "closed") & rv.merged_at.isna()
rows = []
for name, d in [("変更を求めた", rv[rv.st == "CHANGES_REQUESTED"]), ("閉じた PR へのレビュー", rv[rv.closed_unmerged])]:
    r = {k: round(100 * d.body.map(lambda s: bool(rx.search(str(s)))).mean(), 1) for k, rx in RX.items()}
    r["決定権の言い回し"] = round(100 * d.body.map(lambda s: bool(DEC.search(str(s)))).mean(), 1)
    rows.append(dict(場面="AIDev: " + name, 件数=len(d), **r))
s = pd.read_parquet("data/derived/reason_types.parquet")
rows.append(dict(場面="SWE-chat: 止めた理由", 件数=len(s), **{k: round(100 * s[k].mean(), 1) for k in RX}))
res = pd.DataFrame(rows)
res.to_csv("data/derived/aidev_review_reasons.csv", index=False)
pd.set_option("display.width", 250)
print(res.T.to_string())
ex = rv[(rv.st == "CHANGES_REQUESTED")].sort_values(["pr_id", "body"], kind="stable").body.dropna().astype(str)
for t in ex[ex.str.len() < 160].sample(6, random_state=2):
    print("  ", repr(re.sub(r"\s+", " ", t))[:140])

"""PP3: AIDev で、同じレビュアーが別々の PR に付けた「変更を求める」の理由の型は、別のレビュアーと組ませた場合より重なるか。
理由の型は lib/reason_words.py(続けて を除く)。型が 1 つ以上ある本文だけ。Jaccard の平均を比べる。
出力: data/derived/aidev_review_repeat.csv
実行: docker compose run --rm -T app python analyses/aidev/review_repeat.py
"""
import itertools
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from reason_words import RX  # noqa: E402

T = [k for k in RX if k != "続けて"]
rv = duckdb.sql("""select r.pr_id, r.user, r.body, p.repo_id from 'data/aidev/pr_reviews.parquet' r
                   join 'data/aidev/pull_request.parquet' p on p.id = r.pr_id
                   where upper(r.state) = 'CHANGES_REQUESTED' and lower(coalesce(r.user_type, '')) <> 'bot'
                     and length(coalesce(r.body, '')) >= 10""").df()
rv["types"] = rv.body.map(lambda s: frozenset(k for k in T if RX[k].search(str(s))))
rv = rv[rv.types.map(len) > 0].drop_duplicates(["user", "pr_id"])
rv = rv.sort_values(["user", "pr_id"], kind="stable").reset_index(drop=True)  # 2026-12-03: 入力の並びを固定(DuckDB の結果の順は実行ごとに変わり、乱数の当たり方が変わっていた)
rng = np.random.default_rng(17)
pool = rv.types.tolist()
same, other = [], []
for u, g in rv.groupby("user"):
    if g.pr_id.nunique() < 2:
        continue
    ts = g.types.tolist()[:30]
    for a, b in itertools.combinations(ts, 2):
        same.append(len(a & b) / len(a | b))
        c = pool[rng.integers(len(pool))]
        other.append(len(a & c) / len(a | c))
res = pd.DataFrame({"比べ方": ["同じレビュアーの別々の PR", "別のレビュアーと組ませる"], "Jaccard の平均": [np.mean(same), np.mean(other)],
                    "組": [len(same), len(other)]}).round(3)
res.to_csv("data/derived/aidev_review_repeat.csv", index=False)
print(f"2 つ以上の PR に変更を求めたレビュアー {rv.groupby('user').pr_id.nunique().ge(2).sum()} 人")
print(res.to_string(index=False))
print("参考(SWE-chat、同じ人・同じ行為の別のセッション): 0.28 対 0.24(analyses/repeat/repeat_content.py)")

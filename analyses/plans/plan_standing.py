"""BBB2: 計画の拒否で、同じ人が別々のセッション(2 つ以上)で繰り返した理由の型を、その人の「いつも言っている注文」の候補として数える。
行為の止めの理由(veto_labels)でも同じ数え方をして並べる。
出力: data/derived/plan_standing.csv
実行: docker compose run --rm -T app python analyses/plans/plan_standing.py
"""
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from reason_words import RX  # noqa: E402

T = [k for k in RX if k not in ("続けて", "質問")]
u = duckdb.sql("select distinct session_id, user_id from 'data/derived/tool_calls_cond.parquet'").df()


def standing(df, text_col):
    rows = []
    for k in T:
        hit = df[df[text_col].fillna("").map(lambda s: bool(RX[k].search(str(s))))]
        g = hit.groupby("user_id").session_id.nunique()
        rows.append(dict(型=k, 繰り返した人=int((g >= 2).sum())))
    return pd.DataFrame(rows).set_index("型")


p = pd.read_csv("data/derived/plan_rejects.csv").merge(u, on="session_id")
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False)]
res = standing(p, "text").rename(columns={"繰り返した人": "計画の拒否で繰り返した人"}).join(
      standing(v, "reason_text").rename(columns={"繰り返した人": "行為の止めで繰り返した人"}))
res.to_csv("data/derived/plan_standing.csv")
print(res.sort_values("計画の拒否で繰り返した人", ascending=False).to_string())
print(f"\n計画を拒否したことのある人 {p.user_id.nunique()}、行為を止めたことのある人 {v.user_id.nunique()}")

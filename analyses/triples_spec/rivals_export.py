"""GPU の対抗馬(埋め込み・LLM)に渡す表: 開発用 60 + 確かめ用 340 の言葉・差の要素(旧/新)・参照・突き合わせの出力。
出力 data/derived/triples_rivals_input.parquet。再現: docker compose run --rm -T app python analyses/triples_spec/rivals_export.py"""
import sys

import pandas as pd

sys.path.insert(0, "analyses/triples_spec")
from rivals_lib import dev_table, table  # noqa: E402

t, _, _ = table()
d = pd.concat([dev_table().assign(split="dev"), t.assign(split="test")], ignore_index=True)
for c in ("ref", "df", "an"):
    d[c] = d[c].map(sorted)
d["old"] = [[v for v in D if v in set(R)] for D, R in zip(d.df, d.R)]
d["new"] = [[v for v in D if v not in set(R)] for D, R in zip(d.df, d.R)]
d[["split", "kind", "sample", "pos", "user_id", "norm_reason", "old", "new", "df", "ref", "an"]].to_parquet("data/derived/triples_rivals_input.parquet", index=False)
print(d.split.value_counts().to_dict(), "要素の数の最大", d.df.map(len).max(), "平均", round(d.df.map(len).mean(), 1))

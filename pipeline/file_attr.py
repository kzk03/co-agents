"""commit ごとのファイル単位の書き手(commits.file_attribution の attribution: agent_only / mixed / human_only など)を 1 行 1 ファイルの表にする。
出力: data/derived/file_attr.parquet(commit_sha, user_id, repo_id, commit_date, checkpoint_pk, path, attr)
実行: docker compose run --rm -T app python pipeline/file_attr.py
"""
import json

import pandas as pd
import pyarrow.parquet as pq

rows = []
f = pq.ParquetFile("data/swe-chat/commits.parquet")
for b in f.iter_batches(columns=["commit_sha", "user_id", "repo_id", "commit_date", "checkpoint_pk", "file_attribution"], batch_size=2000):
    for r in b.to_pylist():
        fa = r.pop("file_attribution")
        if not fa or len(fa) < 5:
            continue
        try:
            d = json.loads(fa)
        except ValueError:
            continue
        for p, x in d.items():
            rows.append({**r, "path": p, "attr": (x or {}).get("attribution") if isinstance(x, dict) else None})
df = pd.DataFrame(rows).drop_duplicates(["commit_sha", "checkpoint_pk", "path"])
df.to_parquet("data/derived/file_attr.parquet", index=False)
print(len(df), "行")
print(df.groupby("attr", dropna=False).agg(n=("path", "size"), u=("user_id", "nunique")).sort_values("n", ascending=False).to_string())

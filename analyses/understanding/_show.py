"""探索用: comprehension_samples.csv を読みやすく出す。
実行: docker compose run --rm -T app python analyses/understanding/_show.py(comprehension.py / rework_mixed.py の後)
"""
import pandas as pd, sys
d = pd.read_csv("data/derived/comprehension_samples.csv")
for (c, s), g in d.groupby(["cat", "sub"]):
    if len(sys.argv) > 1 and sys.argv[1] not in c: continue
    print(f"\n#### {c} {s} ({len(g)})")
    for _, r in g.iterrows():
        print(f" - [{r.source}] {r.snippet}  || {str(r.files)[:120]}")

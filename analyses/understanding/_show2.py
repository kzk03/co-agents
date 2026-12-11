"""探索用: rework_mixed_samples.csv を読む。
実行: docker compose run --rm -T app python analyses/understanding/_show2.py(comprehension.py / rework_mixed.py の後)
"""
import pandas as pd
d = pd.read_csv("data/derived/rework_mixed_samples.csv")
for i, r in d.iterrows():
    print(f"\n=== [{i}] {r.cls} | {r.user_id} | {r.path} | a={r.len_a} c={r.len_c} +{r.n_add} -{r.n_del} shell={r.shell}")
    print(str(r["diff"])[:1400])

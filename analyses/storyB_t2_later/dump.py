"""later.py で「止めた後に指した名前が md に足された」判断から 20 件(seed 201、同じ対は 1 件)を、人の言葉と足された行の横に書き出す(2026-12-15、トラック 2)。
読む判定: 判断が書かれた(人の言った判断がそのまま規則・事実として足された)/ 関連(同じ話題)/ 名前だけ(語の偶然の一致)。判定は read.py。
出力: data/derived/audit_samples/storyB_t2_later20.tsv
再現: later.py の後に docker compose run --rm -T app python analyses/storyB_t2_later/dump.py
"""
import sys

import pandas as pd

sys.path.insert(0, "analyses/storyB_t2_md_at_start")
from pairs import load_pairs  # noqa: E402

h = pd.read_csv("data/derived/audit_samples/storyB_t2_later_hits.tsv", sep="\t").drop_duplicates("pid")
P = load_pairs()[["pid", "norm_reason", "rej_cmd"]]
s = h.sample(20, random_state=201).merge(P, on="pid")
s.to_csv("data/derived/audit_samples/storyB_t2_later20.tsv", sep="\t", index=False)
print(f"足された対 {len(h)}")
for i, r in enumerate(s.itertuples()):
    print(f"[{i}] pid {r.pid} {r.repo_id} 名前={r.name} +{r.days}日\n   言葉: {str(r.norm_reason)[:220]}\n   止めた案: {str(r.rej_cmd)[:120]}\n   足された行: {r.line[:220]}")

"""T2-4 前もって書けそう(W)で、名前が止めた時点の md・md 以外に出た判断を書き出して読む(2026-12-15、トラック 2)。
出力: data/derived/audit_samples/storyB_t2_kinds_w_written.tsv(判定は read_w.py の辞書)
再現: kinds.py の後に docker compose run --rm -T app python analyses/storyB_t2_kinds/dump_w.py
"""
import re

import pandas as pd

OUT = "data/derived"
A = pd.read_csv(f"{OUT}/storyB_t2_kinds.csv")
E = pd.read_parquet(f"{OUT}/storyB_t2_elsewhere.parquet").set_index("pid")
T = pd.read_parquet(f"{OUT}/storyB_t2_tree_files.parquet")
B = pd.read_parquet(f"{OUT}/storyB_t2_blobs.parquet").drop_duplicates(["repo_id", "sha"])
txt = {(r.repo_id, r.sha): r.text for r in B.itertuples() if r.state == "ok"}
SHA = {(r.repo_id, r.commit, r.path): r.sha for r in T.itertuples()}
W = A[(A.ok == 1) & A.W & A.level.notna() & (A.level != "どこにも出ない")]
rows = []
for a in W.itertuples():
    r = E.loc[a.pid]
    pats = [re.compile(r"(?<![\w-])" + re.escape(n.lower()) + r"(?![\w-])") for n in r.names.split()]
    out = []
    for c in ["md", "skill", "readme", "doc", "config"]:
        for p in getattr(r, f"{c}_files").split():
            for ln in txt.get((r.repo_id, SHA.get((r.repo_id, r.commit, p))), "").splitlines():
                if any(q.search(ln.lower()) for q in pats):
                    out.append(f"[{c}] {p}: {ln.strip()[:200]}")
            if len(out) >= 10:
                break
    rows.append(dict(pid=a.pid, user_id=a.user_id, level=a.level, 言葉=a.言葉[:300], 要素=a.要素, 行=" ⏎ ".join(out[:10])))
pd.DataFrame(rows).to_csv(f"{OUT}/audit_samples/storyB_t2_kinds_w_written.tsv", sep="\t", index=False)
print(len(rows))

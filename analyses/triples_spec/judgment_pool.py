"""突き合わせで取れた判断を 4 つの母数から 1 つの表にまとめる(2026-12-14 朝、A)。
母数: 却下・差あり 485(主張 193)、中断・C あり差あり 668、中断・C なし差あり 1,432(主張 219)、却下・通った案なし 494(主張 222)。
出力: data/derived/triples_judgments_all.parquet(source・user_id・session_id・norm_reason・rej_cmd・acc_cmd・an(旧/新の印つき要素)・kinds)
再現: docker compose run --rm -T app python analyses/triples_spec/judgment_pool.py"""
import sys

import pandas as pd

sys.path.insert(0, "analyses/triples")
from prompt_corrections_lib import anchor, anchor_code  # noqa: E402


def an_sided(txt, R, A):
    return sorted(set(anchor(str(txt), set(R), set(A))) | set(anchor_code(txt, set(R), set(A))))


j = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
x = pd.read_parquet("data/derived/interrupt_corrections.parquet")
x = x[(x.R.map(len) + x.A.map(len)) > 0]
q = pd.read_parquet("data/derived/triples_noacc_pool.parquet"); q = q[q.rej_cmd.notna()]
F = [("却下・差あり", j.assign(A=j.A if "A" in j else [[]] * len(j))), ("中断・C あり", x[x.has_C]), ("中断・C なし", x[~x.has_C]),
     ("却下・通った案なし", q.assign(A=[[]] * len(q), acc_cmd=None))]
rows = []
for src, d in F:
    for r in d.itertuples():
        a = an_sided(r.norm_reason, r.R, r.A)
        if a:
            rows.append(dict(source=src, user_id=r.user_id, session_id=r.session_id, norm_reason=str(r.norm_reason),
                             rej_cmd=str(r.rej_cmd), acc_cmd=str(getattr(r, "acc_cmd", "")), an=a,
                             label=getattr(r, "label_k3", "中断")))
P = pd.DataFrame(rows)
P["kinds"] = P.an.map(lambda L: sorted({v[1] for v in L}))
P.to_parquet("data/derived/triples_judgments_all.parquet", index=False)
print(P.groupby("source").agg(対=("an", "size"), 人=("user_id", "nunique")).to_string())
print("合わせて", len(P), "人", P.user_id.nunique())

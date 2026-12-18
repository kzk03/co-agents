import sys
import pandas as pd
sys.path.insert(0, "analyses/triples"); sys.path.insert(0, "analyses/triples_spec")
from prompt_corrections_lib import anchor, anchor_code
from spec_lib import load_ref
x = pd.read_parquet("data/derived/interrupt_corrections.parquet")
x = x[x.has_C & ((x.R.map(len) + x.A.map(len)) > 0)]
o = x.sample(40, random_state=2)
S = [(o.reset_index(drop=True), load_ref("analyses/triples/anchor_eval_interrupt.py", "REF_INT")),
     (x.drop(o.index).sample(40, random_state=3).reset_index(drop=True), load_ref("analyses/triples_spec/anchor_eval_interrupt2.py", "REF_INT2"))]
for k, (z, ref) in enumerate(S):
    for i, r in z.iterrows():
        an = {a[1:] for a in anchor(str(r.norm_reason), set(r.R), set(r.A))} | {a[1:] for a in anchor_code(r.norm_reason, set(r.R), set(r.A))}
        fp = an - set(ref[i])
        if fp:
            print(f"{k}-{i} 誤={sorted(fp)} 正={sorted(an & set(ref[i]))} | {' '.join(str(r.norm_reason).split())[:160]}")
print("---- repo_id")
for k, (z, ref) in enumerate(S):
    for i in [4, 18, 8, 37, 39, 26, 33]:
        print(k, i, z.repo_id[i], z.user_id[i])

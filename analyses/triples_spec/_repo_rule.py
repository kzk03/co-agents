import re, sys
import pandas as pd
sys.path.insert(0, "analyses/triples"); sys.path.insert(0, "analyses/triples_spec")
from prompt_corrections_lib import anchor, anchor_code, STOP
from spec_lib import load_ref, matched
s = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
dev = s.sample(60, random_state=0); rest = s.drop(dev.index); test = rest.sample(60, random_state=1); t2 = rest.drop(test.index).sample(60, random_state=4)
x = pd.read_parquet("data/derived/interrupt_corrections.parquet"); x = x[x.has_C & ((x.R.map(len) + x.A.map(len)) > 0)]
o = x.sample(40, random_state=2)
SS = {"rej_dev": (dev.reset_index(drop=True), load_ref("analyses/triples/anchor_eval.py", "REF")),
      "rej_test": (test.reset_index(drop=True), load_ref("analyses/triples/anchor_eval_test.py", "REF_TEST")),
      "rej_test2": (t2.reset_index(drop=True), load_ref("analyses/triples_spec/anchor_eval_test2.py", "REF_TEST2")),
      "int1": (o.reset_index(drop=True), load_ref("analyses/triples/anchor_eval_interrupt.py", "REF_INT")),
      "int2": (x.drop(o.index).sample(40, random_state=3).reset_index(drop=True), load_ref("analyses/triples_spec/anchor_eval_interrupt2.py", "REF_INT2"))}
def own(r):
    w = set()
    for v in [r.repo_id, r.user_id]:
        for p in re.split(r"[-_./:]+", str(v).lower()):
            if len(p) >= 4: w.add(p)
    return w
for k, (z, ref) in SS.items():
    a = b = ok_a = ok_b = 0
    for i, r in z.iterrows():
        acc = set(ref[i])
        an = {v[1:] for v in anchor(str(r.norm_reason), set(r.R), set(r.A))}
        code = {v[1:] for v in anchor_code(r.norm_reason, set(r.R), set(r.A))}
        O = own(r)
        an_f = {v for v in an if (matched(r.norm_reason, v) - O)} | code
        an |= code
        a += len(an); ok_a += len(an & acc); b += len(an_f); ok_b += len(an_f & acc)
        lost = (an - an_f)
        if lost: print("   ", k, i, sorted(lost), "正" if lost & acc else "誤")
    print(f"{k}: 前 {ok_a}/{a}={ok_a/max(a,1):.0%} → 後 {ok_b}/{b}={ok_b/max(b,1):.0%}")

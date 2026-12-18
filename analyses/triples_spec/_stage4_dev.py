import sys
import pandas as pd
sys.path.insert(0, "analyses/triples"); sys.path.insert(0, "analyses/triples_spec")
from prompt_corrections_lib import anchor, anchor_code
from spec_lib import load_ref, anchor4
s = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
dev = s.sample(60, random_state=0); rest = s.drop(dev.index); test = rest.sample(60, random_state=1); t2 = rest.drop(test.index).sample(60, random_state=4)
x = pd.read_parquet("data/derived/interrupt_corrections.parquet"); x = x[x.has_C & ((x.R.map(len) + x.A.map(len)) > 0)]
o = x.sample(40, random_state=2); s2 = x.drop(o.index).sample(40, random_state=3); s3 = x.drop(o.index.union(s2.index)).sample(40, random_state=5)
SS = {"rej_dev": (dev, "analyses/triples/anchor_eval.py", "REF"), "rej_test": (test, "analyses/triples/anchor_eval_test.py", "REF_TEST"),
      "rej_test2": (t2, "analyses/triples_spec/anchor_eval_test2.py", "REF_TEST2"), "int1": (o, "analyses/triples/anchor_eval_interrupt.py", "REF_INT"),
      "int2": (s2, "analyses/triples_spec/anchor_eval_interrupt2.py", "REF_INT2"), "int3": (s3, "analyses/triples_spec/anchor_eval_interrupt3.py", "REF_INT3")}
for k, (z, f, var) in SS.items():
    z = z.reset_index(drop=True); ref = load_ref(f, var)
    n1 = ok1 = n2 = ok2 = h1 = h2 = hr = 0
    for i, r in z.iterrows():
        acc = set(ref[i]); R, A = set(r.R), set(r.A)
        an = {a[1:] for a in anchor(str(r.norm_reason), R, A)} | {a[1:] for a in anchor_code(r.norm_reason, R, A)}
        a4 = an | anchor4(r.norm_reason, R, A)
        n1 += len(an); ok1 += len(an & acc); n2 += len(a4); ok2 += len(a4 & acc)
        if acc: hr += 1; h1 += bool(an & acc); h2 += bool(a4 & acc)
        new = a4 - an
        if new: print("   ", k, i, "正" if new & acc else "誤", sorted(new)[:4], "|", " ".join(str(r.norm_reason).split())[:90])
    print(f"{k}: 精度 {ok1}/{n1}={ok1/max(n1,1):.0%} → {ok2}/{n2}={ok2/max(n2,1):.0%}・再現 {h1}/{hr} → {h2}/{hr}")

import re, sys
import pandas as pd
sys.path.insert(0, "analyses/triples"); sys.path.insert(0, "analyses/triples_spec")
from prompt_corrections_lib import anchor, anchor_code, name, STOP
from spec_lib import load_ref
import importlib.util
def stem(w):
    for suf in ("ing", "ed"):
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            b = w[: -len(suf)]
            return {b, b + "e", b[:-1] if len(b) > 4 and b[-1] == b[-2] else b}
    return set()
s = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
dev = s.sample(60, random_state=0); rest = s.drop(dev.index); test = rest.sample(60, random_state=1); rest = rest.drop(test.index)
t2 = rest.sample(60, random_state=4); rest = rest.drop(t2.index); r4 = rest.sample(60, random_state=6)
x = pd.read_parquet("data/derived/interrupt_corrections.parquet"); x = x[x.has_C & ((x.R.map(len) + x.A.map(len)) > 0)]
o = x.sample(40, random_state=2); s2 = x.drop(o.index).sample(40, random_state=3); s3 = x.drop(o.index.union(s2.index)).sample(40, random_state=5)
i4 = x.drop(o.index.union(s2.index).union(s3.index)).sample(40, random_state=7)
SS = [(dev, "analyses/triples/anchor_eval.py", "REF"), (test, "analyses/triples/anchor_eval_test.py", "REF_TEST"),
      (t2, "analyses/triples_spec/anchor_eval_test2.py", "REF_TEST2"), (r4, "analyses/triples_spec/anchor_eval_stage4.py", "REF_R4"),
      (o, "analyses/triples/anchor_eval_interrupt.py", "REF_INT"), (s2, "analyses/triples_spec/anchor_eval_interrupt2.py", "REF_INT2"),
      (s3, "analyses/triples_spec/anchor_eval_interrupt3.py", "REF_INT3"), (i4, "analyses/triples_spec/anchor_eval_stage4.py", "REF_I4")]
gain = loss = 0
for z, f, var in SS:
    z = z.reset_index(drop=True); ref = load_ref(f, var)
    for i, r in z.iterrows():
        acc = set(ref.get(i, []) if isinstance(ref, dict) else ref[i])
        R, A = set(r.R), set(r.A)
        an = {a[1:] for a in anchor(str(r.norm_reason), R, A)} | {a[1:] for a in anchor_code(r.norm_reason, R, A)}
        W = set().union(*[stem(w) for w in re.findall(r"[a-z]+", str(r.norm_reason).lower())])
        new = {v for v in R | A if v not in an and name(v) and name(v) in W and name(v) not in STOP}
        if new:
            ok = new & acc
            gain += len(ok); loss += len(new - ok)
            print(f.split("/")[-1][:22], i, "正" if ok else "誤", sorted(new), "|", " ".join(str(r.norm_reason).split())[:80])
print("増える正しい要素", gain, "増える誤り", loss)

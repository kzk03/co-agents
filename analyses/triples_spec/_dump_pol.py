import sys; sys.path.insert(0,"analyses/triples_spec")
from spec_lib import *
out=[]
for k,(z,ref) in samples().items():
    for i,r in z.iterrows():
        for v in ref[i]:
            side="旧" if v in set(r.R) else ("新" if v in set(r.A) else "?")
            out.append(f"{k}\t{i}\t{side}\t{v}\t{' '.join(str(r.norm_reason).split())[:400]}")
open("analyses/triples_spec/_pol_items.tsv","w").write("\n".join(out))
print(len(out))

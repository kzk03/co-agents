import sys,re; sys.path.insert(0,"analyses/triples_spec")
from spec_lib import *
from collections import defaultdict
s=pd.read_parquet("data/derived/triples_judgment_sort.parquet")
x=pd.read_parquet("data/derived/interrupt_corrections.parquet"); x=x[x.has_C&((x.R.map(len)+x.A.map(len))>0)]
P=pd.concat([s.assign(src="rej")[["user_id","norm_reason","R","A","src"]],x.assign(src="int")[["user_id","norm_reason","R","A","src"]]],ignore_index=True)
print(len(P),P.user_id.nunique())
SW=set("the a an to of in on for and or is it this that be not do don't dont you we i with as at by from use using just please instead can should will what why how".split())
def W(t): return {w for w in re.findall(r"[a-z][a-z'-]{2,}",str(t).lower()) if w not in SW}
def E(v):  # element key, generalised
    return v
co=defaultdict(set)
for i,r in P.iterrows():
    for w in W(r.norm_reason):
        for v in set(r.R)|set(r.A):
            if v.startswith("P:") and v[2:] in GENERIC: continue
            co[(w,v)].add(r.user_id)
c=pd.Series({k:len(u) for k,u in co.items()})
print(c[c>=3].sort_values(ascending=False).head(60).to_string())
import numpy as np
def assoc(reasons):
    co=defaultdict(set); nw=defaultdict(set); ne=defaultdict(set)
    for (u,R,A),t in zip(zip(P.user_id,P.R,P.A),reasons):
        Ws=W(t); Es={v for v in set(R)|set(A) if not(v.startswith("P:") and v[2:] in GENERIC)}
        for w in Ws: nw[w].add(u)
        for v in Es: ne[v].add(u)
        for w in Ws:
            for v in Es:
                if w in name_parts(v)|{name(v)}: continue
                co[(w,v)].add(u)
    U=P.user_id.nunique()
    out=[(w,v,len(us),len(us)/(len(nw[w])*len(ne[v])/U)) for (w,v),us in co.items() if len(us)>=3]
    return pd.DataFrame(out,columns=["w","v","n","lift"])
real=assoc(P.norm_reason.tolist())
rng=np.random.default_rng(0)
fake=[]
for k in range(20):
    fake.append(assoc(list(rng.permutation(P.norm_reason.values))))
for L in [3,5,10]:
    print(L, (real.lift>=L).sum(), np.mean([(f.lift>=L).sum() for f in fake]))
print(real[real.lift>=5].sort_values("n",ascending=False).head(50).to_string())

import sys; sys.path.insert(0,"analyses/triples_spec")
from spec_lib import *
def parts_all(v): return name_parts(v)|{name(v)}
def run(rule,tau=9):
    res={}
    for k,(z,ref) in samples().items():
        n=ok=0; hit=[];hasref=[]
        for i,r in z.iterrows():
            acc=set(ref[i]); R,A,C=set(r.R),set(r.A),set(r.C)
            Cw=set().union(*[parts_all(c) for c in C]) if C else set()
            out=set()
            for v in R|A:
                ws=matched(r.norm_reason,v)
                if not ws: continue
                if spec(ws)>=tau: continue
                if rule=="contrast":
                    ws2={w for w in ws if w not in Cw}
                    if not ws2: continue
                if rule=="side":  # word also matches an element on the other side -> drop
                    other=A if v in R else R
                    Ow=set().union(*[parts_all(o) for o in other]) if other else set()
                    if not (ws-Ow): continue
                if rule=="both":
                    other=A if v in R else R
                    Ow=set().union(*[parts_all(o) for o in other|C]) if other|C else set()
                    if not (ws-Ow): continue
                out.add(v)
            out|={a[1:] for a in anchor_code(r.norm_reason,R,A)}
            n+=len(out); ok+=len(out&acc); hasref.append(bool(acc)); hit.append(bool(out&acc))
        rec=sum(h for h,a in zip(hit,hasref) if a)/sum(hasref)
        res[k]=f"{ok}/{n}={ok/max(n,1):.0%} rec={rec:.0%}"
    print(rule,tau,res)
for rule in ["base","contrast","side","both"]: run(rule)
for t in [0.3,0.45,0.6]: run("base",t)

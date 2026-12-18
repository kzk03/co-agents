import sys; sys.path.insert(0,"analyses/triples_spec")
from spec_lib import *
rows=[]
for k,(z,ref) in samples().items():
    for i,r in z.iterrows():
        acc=set(ref[i])
        for v in set(r.R)|set(r.A):
            ws=matched(r.norm_reason,v)
            if ws: rows.append((k,v,ok:=v in acc,sorted(ws),spec(ws,"df_user"),spec(ws,"df_prompt")))
d=pd.DataFrame(rows,columns=["s","v","ok","ws","du","dp"])
pd.set_option("display.width",200); pd.set_option("display.max_rows",300)
print(d.sort_values("du").to_string())

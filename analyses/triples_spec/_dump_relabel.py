"""付け直し用の 60 対(却下 30・中断 30、seed 0)を、参照も方法の出力も出さずに書き出す。"""
import sys
import pandas as pd
sys.path.insert(0, "analyses/triples_spec")
from heldout import table
t, s, x = table()
z = pd.concat([t[t.kind == "却下"].sample(30, random_state=0), t[t.kind == "中断"].sample(30, random_state=0)])
z[["sample", "pos", "user_id", "session_id"]].to_csv("data/derived/audit_samples/relabel60_ids.tsv", sep="\t")
for n, (i, r) in enumerate(z.iterrows()):
    print(f"### {n} [{r.kind}] {r['sample']}:{r.pos}")
    print("言葉:", r.norm_reason[:700].replace("\n", " "))
    print("旧のみ R:", [v for v in r.R if v in r.df] , "| 新のみ A:", [v for v in r.A if v in r.df])
    print()

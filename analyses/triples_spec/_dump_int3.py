import pandas as pd
x = pd.read_parquet("data/derived/interrupt_corrections.parquet")
x = x[x.has_C & ((x.R.map(len) + x.A.map(len)) > 0)]
old = x.sample(40, random_state=2)
s2 = x.drop(old.index).sample(40, random_state=3)
z = x.drop(old.index.union(s2.index)).sample(40, random_state=5).reset_index(drop=True)
z[["session_id", "user_id"]].to_csv("data/derived/audit_samples/anchor_eval_interrupt3_ids.tsv", sep="\t")
with open("analyses/triples_spec/_int3.txt", "w") as f:
    for i, r in z.iterrows():
        f.write(f"#{i} user={str(r.user_id)[:8]}\n言葉: {' '.join(str(r.norm_reason).split())[:600]}\n旧: {r.rej_cmd[:300]}\n新: {r.acc_cmd[:300]}\n"
                f"C: {list(r.C)}\nR: {list(r.R)}\nA: {list(r.A)}\n\n")
print(len(z), z.user_id.nunique())

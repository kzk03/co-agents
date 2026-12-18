import pandas as pd
s = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
dev = s.sample(60, random_state=0); rest = s.drop(dev.index); test = rest.sample(60, random_state=1); rest = rest.drop(test.index)
t2 = rest.sample(60, random_state=4); rest = rest.drop(t2.index)
zr = rest.sample(60, random_state=6).reset_index(drop=True)
x = pd.read_parquet("data/derived/interrupt_corrections.parquet"); x = x[x.has_C & ((x.R.map(len) + x.A.map(len)) > 0)]
o = x.sample(40, random_state=2); s2 = x.drop(o.index).sample(40, random_state=3); s3 = x.drop(o.index.union(s2.index)).sample(40, random_state=5)
zi = x.drop(o.index.union(s2.index).union(s3.index)).sample(40, random_state=7).reset_index(drop=True)
zr[["session_id", "user_id"]].to_csv("data/derived/audit_samples/anchor_eval_rej4_ids.tsv", sep="\t")
zi[["session_id", "user_id"]].to_csv("data/derived/audit_samples/anchor_eval_int4_ids.tsv", sep="\t")
with open("analyses/triples_spec/_fresh4.txt", "w") as f:
    for tag, z in (("R", zr), ("I", zi)):
        for i, r in z.iterrows():
            f.write(f"#{tag}{i}\n言葉: {' '.join(str(r.norm_reason).split())[:450]}\n旧: {' '.join(str(r.rej_cmd).split())[:200]}\n新: {' '.join(str(r.acc_cmd).split())[:200]}\n"
                    f"R: {list(r.R)}\nA: {list(r.A)}\n\n")
print(len(zr), zr.user_id.nunique(), len(zi), zi.user_id.nunique())

import pandas as pd
s = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
dev = s.sample(60, random_state=0)
rest = s.drop(dev.index)
test = rest.sample(60, random_state=1)
z = rest.drop(test.index).sample(60, random_state=4).reset_index(drop=True)
z[["session_id", "user_id"]].to_csv("data/derived/audit_samples/anchor_eval_test2_ids.tsv", sep="\t")
cols = [c for c in ["rej_cmd", "acc_cmd"] if c in s.columns]
with open("analyses/triples_spec/_rej3.txt", "w") as f:
    for i, r in z.iterrows():
        f.write(f"#{i}\n言葉: {' '.join(str(r.norm_reason).split())[:500]}\n" + "".join(f"{c}: {' '.join(str(r[c]).split())[:250]}\n" for c in cols)
                + f"R: {list(r.R)}\nA: {list(r.A)}\n\n")
print(len(z), z.user_id.nunique(), cols)

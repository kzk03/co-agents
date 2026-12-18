"""取れた判断 729 から seed 0 で 100 を書き出す(分類を読む用)。"""
import pandas as pd
P = pd.read_parquet("data/derived/triples_judgments_all.parquet")
z = P.sample(100, random_state=0).reset_index(drop=True)
z[["source", "user_id", "session_id"]].to_csv("data/derived/audit_samples/judgment_kind100_ids.tsv", sep="\t")
for i, r in z.iterrows():
    print(f"### {i} [{r.source}]\n言葉: {r.norm_reason[:400]}\n旧: {r.rej_cmd[:160]}\n新: {r.acc_cmd[:160]}\n当たり: {list(r.an)}\n")

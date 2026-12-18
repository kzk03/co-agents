"""却下で理由文はあるが通った案が無い対(旧の側だけ)から 60 対(seed 9)を、方法の出力を出さずに書き出す。"""
import sys
import pandas as pd
sys.path.insert(0, "analyses/triples")
from prompt_corrections_lib import els
t = pd.read_parquet("data/derived/triples.parquet").drop_duplicates(["session_id", "tool_call_id"])
p = t[(t.kind == "command") & ~t.dup & t.has_reason & ~t.has_acc].copy()
p = p.sort_values("session_id").drop_duplicates(["user_id", "ts", "rej_cmd"])
p["R"] = p.rej_cmd.map(lambda c: sorted(els(str(c))))
print("kind", t.kind.value_counts().to_dict(), "label", p.label_k3.value_counts().to_dict())
print("母数", len(p), "人", p.user_id.nunique(), "要素あり", (p.R.map(len) > 0).sum())
p = p[p.R.map(len) > 0]
p.to_parquet("data/derived/triples_noacc_pool.parquet", index=False)
z = p.sample(60, random_state=9).reset_index(drop=True)
z[["session_id", "tool_call_id", "user_id"]].to_csv("data/derived/audit_samples/anchor_eval_noacc_ids.tsv", sep="\t")
for i, r in z.iterrows():
    print(f"### {i} [{r.label_k3}]\n言葉: {str(r.norm_reason)[:500]}\n却下案: {str(r.rej_cmd)[:250]}\nR: {r.R}\n")

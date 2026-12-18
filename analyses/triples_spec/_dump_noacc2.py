"""通った案なしの却下: 母数から却下案が空(nan、Bash 以外)を除く。seed 9 の 60 のうち有効な 40 に、残りから seed 10 で 20 を足す。"""
import pandas as pd
p = pd.read_parquet("data/derived/triples_noacc_pool.parquet")
z9 = p.sample(60, random_state=9).reset_index(drop=True)
q = p[p.rej_cmd.notna()]
print("Bash の母数", len(q), "人", q.user_id.nunique(), "やめさせた", (q.label_k3 == "やめさせた").sum())
keep = z9[z9.rej_cmd.notna()]
extra = q[~q.tool_call_id.isin(z9.tool_call_id)].sample(20, random_state=10).reset_index(drop=True)
for i, r in extra.iterrows():
    print(f"### e{i} [{r.label_k3}]\n言葉: {str(r.norm_reason)[:500]}\n却下案: {str(r.rej_cmd)[:250]}\nR: {r.R}\n")

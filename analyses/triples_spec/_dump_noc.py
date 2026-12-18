"""中断で条件 C の無い(差あり)対から 40 対(seed 8)を、方法の出力を出さずに書き出す。"""
import sys
import pandas as pd
sys.path.insert(0, "analyses/triples")
from prompt_corrections_lib import GENERIC
x = pd.read_parquet("data/derived/interrupt_corrections.parquet")
z = x[~x.has_C & ((x.R.map(len) + x.A.map(len)) > 0)].sample(40, random_state=8).reset_index(drop=True)
z[["session_id", "tool_call_id", "user_id"]].to_csv("data/derived/audit_samples/anchor_eval_noc_ids.tsv", sep="\t")
for i, r in z.iterrows():
    f = lambda L: [v for v in L if not (v.startswith("P:") and v[2:] in GENERIC)]
    print(f"### {i}\n言葉: {str(r.norm_reason)[:600]}\n旧の案: {str(r.rej_cmd)[:250]}\n新の案: {str(r.acc_cmd)[:250]}\nR: {f(r.R)}\nA: {f(r.A)}\n")

"""T1-2: 新しい標本 115 対に、主張 225 と同じローカル LLM(Qwen2.5-7B-Instruct、bf16、貪欲)と同じ指示文を当てる。
指示文は analyses/triples_spec/gpu/rivals_llm.py の SYS・user をそのまま読む(ast で取り出し、変えない)。
入力 data/derived/storyB_t1_holdout.parquet、出力 data/derived/storyB_t1_holdout_llm.parquet。
再現: docker run --rm --gpus all -u 1038:1038 -e HF_HOME=/hf -v /mnt/data1/kazuki-h/hf_cache:/hf -v $PWD:/work -w /work co-agents-gpu python analyses/storyB_t1_combo/llm_holdout.py"""
import ast
import re
import pandas as pd
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

src = open("analyses/triples_spec/gpu/rivals_llm.py").read()
tree = ast.parse(src)
ns = {}
for node in tree.body:
    if (isinstance(node, ast.Assign) and any(getattr(t, "id", "") in ("SYS", "MODEL") for t in node.targets)) or (isinstance(node, ast.FunctionDef) and node.name == "user"):
        exec(compile(ast.Module([node], []), "rivals_llm", "exec"), {"os": __import__("os")}, ns)
SYS, MODEL = ns["SYS"], ns["MODEL"]
g = {}
exec(compile(ast.Module([n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "user"], []), "rivals_llm", "exec"), g)
user = g["user"]
d = pd.read_parquet("data/derived/storyB_t1_holdout.parquet")
tok = AutoTokenizer.from_pretrained(MODEL); tok.padding_side = "left"
mod = AutoModelForCausalLM.from_pretrained(MODEL, torch_dtype=torch.bfloat16, device_map="cuda").eval()
P = [tok.apply_chat_template([{"role": "system", "content": SYS}, {"role": "user", "content": user(r)}], tokenize=False, add_generation_prompt=True)
     for r in d.itertuples()]
ans = []
for b in range(0, len(P), 8):
    x = tok(P[b:b + 8], return_tensors="pt", padding=True).to("cuda")
    with torch.no_grad():
        y = mod.generate(**x, max_new_tokens=40, do_sample=False, pad_token_id=tok.eos_token_id)
    ans += tok.batch_decode(y[:, x.input_ids.shape[1]:], skip_special_tokens=True)
pick = []
for a, r in zip(ans, d.itertuples()):
    ks = {int(k) for k in re.findall(r"\d+", a)} if "NONE" not in a.upper() else set()
    pick.append(sorted(r.df[k - 1] for k in ks if 1 <= k <= len(r.df)))
d.assign(answer=ans, pick=pick, model=MODEL)[["kind", "pos", "answer", "pick", "model"]].to_parquet("data/derived/storyB_t1_holdout_llm.parquet", index=False)
print("done", len(d), "NONE", sum("NONE" in a.upper() for a in ans))

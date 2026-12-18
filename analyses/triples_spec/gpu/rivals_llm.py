"""対抗馬 4: ローカル LLM(Qwen/Qwen2.5-7B-Instruct、bf16、貪欲)に、言葉と差の要素の一覧だけを渡して判断の対象を選ばせる。
指示文は確かめ用 340 対の結果を見る前に固定した(下の SYS・USER)。調整はしない(ゼロショット)。
入力 data/derived/triples_rivals_input.parquet、出力 data/derived/triples_rivals_llm.parquet(answer・pick)。
再現: docker run --rm --gpus all -u 1038:1038 -e HF_HOME=/hf -v /mnt/data1/kazuki-h/hf_cache:/hf -v $PWD:/work -w /work co-agents-gpu python analyses/triples_spec/gpu/rivals_llm.py"""
import os
import re

import pandas as pd
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL = os.environ.get("MODEL", "Qwen/Qwen2.5-7B-Instruct")
SYS = ("You analyze logs of a developer working with an AI coding agent. The developer stopped the agent's shell command and wrote a message. "
       "You get the message and the elements that differ between the stopped command (OLD) and the agent's next command (NEW). "
       "Elements are programs (P:), subcommands (S:), flags (F:), or targets such as files, branches, hosts, packages (T:). "
       "Select the elements that are the objects of the developer's judgment in the message: what they reject, want instead, or ask about. "
       "Select an element only if the message clearly refers to it, by name or by meaning. If the message refers to none of them, answer NONE. "
       "Answer only with the element numbers separated by commas (for example: 2, 5), or NONE.")


def user(r):
    L = [f"{k}. [{'OLD' if v in set(r.old) else 'NEW'}] {v}" for k, v in enumerate(r.df, 1)]
    return f"Message:\n{r.norm_reason[:3000]}\n\nElements:\n" + "\n".join(L)


d = pd.read_parquet("data/derived/triples_rivals_input.parquet")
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
d.assign(answer=ans, pick=pick, model=MODEL)[["split", "sample", "pos", "answer", "pick", "model"]].to_parquet(
    f"data/derived/triples_rivals_llm_{MODEL.split('/')[-1]}.parquet", index=False)
print("done", len(d), "NONE", sum("NONE" in a.upper() for a in ans))

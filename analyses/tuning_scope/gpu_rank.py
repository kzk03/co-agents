"""2026-12-17 確かめ 3: 調整前の LLM(Qwen2.5-7B-Instruct、bf16)が、通った案を止められた案より上に置けるかを測る。

各組(tuning_rank_input.parquet、found の組)で、次のコマンドとして rej_cmd と acc_cmd それぞれの対数尤度を出し、比べる。
条件(走らせる前に決めた。指示文はこのファイルに固定):
  A 言葉なし: 人の直前の依頼 + エージェントの直前の説明 のあと、次のコマンドとして
  C 止めただけ: A + 止められた案を出したこと + 「開発者がこのコマンドを止めた」(言葉なし)
  B 言葉あり: C + 止めの言葉(言葉がある組だけ)
指標: トークンあたり平均の対数尤度(長さの違いをならす)と合計、の両方で acc > rej の割合。
文脈は依頼 1,500 字・説明 600 字・コマンド 600 字・言葉 1,500 字で切る。調整はしない。
出力 data/derived/tuning_rank_scores.parquet
再現 docker run --rm --gpus all -u 1038:1038 -e HF_HOME=/hf -v /mnt/data1/kazuki-h/hf_cache:/hf -v $PWD:/work -w /work co-agents-gpu \\
       nice -n 10 python analyses/tuning_scope/gpu_rank.py
"""
import os

import pandas as pd
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL = os.environ.get("MODEL", "Qwen/Qwen2.5-7B-Instruct")
SYS = "You are an AI coding agent working in the repository {repo}. You run shell commands with the Bash tool."
tok = AutoTokenizer.from_pretrained(MODEL)
mod = AutoModelForCausalLM.from_pretrained(MODEL, torch_dtype=torch.bfloat16, device_map="cuda").eval()
cut = lambda x, n: (x if isinstance(x, str) else "")[:n]


def prefix(r, cond):
    m = [{"role": "system", "content": SYS.format(repo=r.repo_id)}, {"role": "user", "content": cut(r.last_user, 1500)}]
    say = cut(r.last_asst, 600)
    if cond != "A":
        m.append({"role": "assistant", "content": f"{say}\n\nI'll run:\n```bash\n{cut(r.rej_cmd, 600)}\n```"})
        u = "[The developer stopped this command.]"
        if cond == "B":
            u += "\n" + cut(r.words, 1500)
        m.append({"role": "user", "content": u})
        say = ""
    s = tok.apply_chat_template(m, tokenize=False, add_generation_prompt=True)
    return s + (say + "\n\n" if say else "") + "I'll run:\n```bash\n"


@torch.no_grad()
def score(pre, cand):
    a = tok(pre, add_special_tokens=False).input_ids[-3000:]
    b = tok(cut(cand, 600) + "\n```", add_special_tokens=False).input_ids
    x = torch.tensor([a + b], device="cuda")
    lp = torch.log_softmax(mod(x).logits[0, len(a) - 1:-1].float(), -1)
    t = lp.gather(1, torch.tensor(b, device="cuda")[:, None])[:, 0]
    return float(t.sum()), float(t.mean())


d = pd.read_parquet("data/derived/tuning_rank_input.parquet")
d = d[d.found & (d.rej_cmd != d.acc_cmd)]
rows = []
for k, r in enumerate(d.itertuples()):
    for cond in ["A", "C"] + (["B"] if isinstance(r.words, str) and r.words.strip() else []):
        pre = prefix(r, cond)
        rs, rm = score(pre, r.rej_cmd); as_, am = score(pre, r.acc_cmd)
        rows.append(dict(pid=r.pid, cond=cond, rej_sum=rs, rej_mean=rm, acc_sum=as_, acc_mean=am))
    if k % 200 == 0:
        print(k, len(d), flush=True)
        pd.DataFrame(rows).to_parquet("data/derived/tuning_rank_scores.parquet")
pd.DataFrame(rows).to_parquet("data/derived/tuning_rank_scores.parquet")
print("done")

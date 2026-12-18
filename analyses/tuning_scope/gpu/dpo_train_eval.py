"""2026-12-17 調整の試し: 止めの組で Qwen2.5-7B-Instruct を DPO で調整し、調整前と同じ 4bit で比べる。

入力 data/derived/tuning_split.parquet(split.py)。文脈は gpu_rank.py の条件 A と同じ(人の直前の依頼 + エージェントの直前の説明、止めの言葉は入れない)。
良い方 = acc_cmd(人が通した案)、悪い方 = rej_cmd(止められた案)。
設定(走らせる前に固定、調べ直さない): 4bit nf4・LoRA r16 α32 dropout 0.05(q,k,v,o_proj)、DPO β 0.1、lr 5e-5、1 エポック、
  1 組ずつ・8 組で 1 更新、文脈は最後の 1,500 トークン、案は 256 トークンまで、seed 0。基準モデル(参照)は LoRA を外した同じモデル。
評価: train 以外の組で、調整前(LoRA を外す)と調整後の、トークンあたり平均の対数尤度で acc > rej か。合計の版も出す。
出力 data/derived/tuning_dpo_eval.parquet、data/derived/tuning_dpo_trainlog.csv、アダプタは /hf/tuning_lora(リポジトリの外)
再現 docker run --rm --gpus all -u 1038:1038 -e HF_HOME=/hf -v /mnt/data1/kazuki-h/hf_cache:/hf -v $PWD:/work -w /work co-agents-gpu-train \\
       nice -n 10 python analyses/tuning_scope/gpu/dpo_train_eval.py
"""
import math
import random

import pandas as pd
import torch
import torch.nn.functional as F
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

MODEL = "Qwen/Qwen2.5-7B-Instruct"
SYS = "You are an AI coding agent working in the repository {repo}. You run shell commands with the Bash tool."
BETA, LR, ACC, MAXP, MAXC = 0.1, 5e-5, 8, 1500, 256
random.seed(0); torch.manual_seed(0)
cut = lambda x, n: (x if isinstance(x, str) else "")[:n]
tok = AutoTokenizer.from_pretrained(MODEL)


def prefix(r):
    m = [{"role": "system", "content": SYS.format(repo=r.repo_id)}, {"role": "user", "content": cut(r.last_user, 1500)}]
    say = cut(r.last_asst, 600)
    s = tok.apply_chat_template(m, tokenize=False, add_generation_prompt=True)
    return s + (say + "\n\n" if say else "") + "I'll run:\n```bash\n"


def enc(r):
    a = tok(prefix(r), add_special_tokens=False).input_ids[-MAXP:]
    c = tok(cut(r.acc_cmd, 600) + "\n```", add_special_tokens=False).input_ids[:MAXC]
    j = tok(cut(r.rej_cmd, 600) + "\n```", add_special_tokens=False).input_ids[:MAXC]
    return a, c, j


def logp(model, a, b):
    x = torch.tensor([a + b], device="cuda")
    lg = model(x).logits[0, len(a) - 1:-1].float()
    t = torch.log_softmax(lg, -1).gather(1, torch.tensor(b, device="cuda")[:, None])[:, 0]
    return t.sum(), t.mean()


d = pd.read_parquet("data/derived/tuning_split.parquet")
q = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.bfloat16)
model = AutoModelForCausalLM.from_pretrained(MODEL, quantization_config=q, device_map="cuda")
model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
model = get_peft_model(model, LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, target_modules=["q_proj", "k_proj", "v_proj", "o_proj"], task_type="CAUSAL_LM"))

tr = d[d.split == "train"].sample(frac=1, random_state=0)
data = [enc(r) for r in tr.itertuples()]
model.eval()
with torch.no_grad(), model.disable_adapter():
    ref = [(logp(model, a, c)[0].item(), logp(model, a, j)[0].item()) for a, c, j in data]
print("ref done", len(ref), flush=True)

opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=LR)
model.train(); log = []
steps = math.ceil(len(data) / ACC)
sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / 10) * max(0.0, 1 - s / steps))
for k, ((a, c, j), (rc, rj)) in enumerate(zip(data, ref)):
    pc, _ = logp(model, a, c); pj, _ = logp(model, a, j)
    z = BETA * ((pc - rc) - (pj - rj))
    loss = -F.logsigmoid(z) / ACC
    loss.backward()
    log.append(dict(i=k, loss=float(-F.logsigmoid(z)), margin=float(z), win=float(z > 0)))
    if (k + 1) % ACC == 0 or k + 1 == len(data):
        torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], 1.0)
        opt.step(); sched.step(); opt.zero_grad()
    if k % 100 == 0:
        L = pd.DataFrame(log[-100:]); print(f"train {k}/{len(data)} loss {L.loss.mean():.3f} win {L.win.mean():.2f}", flush=True)
pd.DataFrame(log).to_csv("data/derived/tuning_dpo_trainlog.csv", index=False)
model.save_pretrained("/hf/tuning_lora")

model.eval(); rows = []
ev = d[d.split != "train"]
with torch.no_grad():
    for k, r in enumerate(ev.itertuples()):
        a, c, j = enc(r)
        out = dict(pid=r.pid)
        with model.disable_adapter():
            (cs, cm), (js, jm) = logp(model, a, c), logp(model, a, j)
        out.update(base_acc_sum=cs.item(), base_acc_mean=cm.item(), base_rej_sum=js.item(), base_rej_mean=jm.item())
        (cs, cm), (js, jm) = logp(model, a, c), logp(model, a, j)
        out.update(tuned_acc_sum=cs.item(), tuned_acc_mean=cm.item(), tuned_rej_sum=js.item(), tuned_rej_mean=jm.item())
        rows.append(out)
        if k % 200 == 0:
            print(f"eval {k}/{len(ev)}", flush=True)
pd.DataFrame(rows).to_parquet("data/derived/tuning_dpo_eval.parquet")
print("done")

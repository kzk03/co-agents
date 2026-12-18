"""2026-12-17 文脈を広げる確かめ: 調整前の Qwen2.5-7B-Instruct(bf16)で、文脈を広げると通った案を上に置けるようになるか。

入力 data/derived/tuning_rank_input_long.parquet(export_context_long.py)。書式はどの条件も同じ(system にリポジトリ名、user に会話の書き起こし)。
条件(走らせる前に決めた):
  L 直前だけ: 最後の依頼と最後の説明
  H 会話全体: 止めの前の会話(依頼・説明・呼び出し)の最後の 20,000 字
  HM 会話全体 + md: H に、止めた時点の CLAUDE.md・AGENTS.md(6,000 字まで)を system に足す(md の無い組は H と同じ入力)
指標: 次のコマンドとしての対数尤度(トークンあたり平均・合計)で acc > rej。文脈は最後の 12,000 トークンまで。調整はしない。
メモリを抑えるため、語彙への写像は案のトークンの位置だけで計算する。
出力 data/derived/tuning_rank_long_scores.parquet
再現 docker run --rm --gpus all -u 1038:1038 -e HF_HOME=/hf -v /mnt/data1/kazuki-h/hf_cache:/hf -v $PWD:/work -w /work co-agents-gpu \\
       nice -n 10 python analyses/tuning_scope/gpu/rank_long.py
"""
import pandas as pd
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL = "Qwen/Qwen2.5-7B-Instruct"
tok = AutoTokenizer.from_pretrained(MODEL)
mod = AutoModelForCausalLM.from_pretrained(MODEL, torch_dtype=torch.bfloat16, device_map="cuda").eval()
cut = lambda x, n: (x if isinstance(x, str) else "")[:n]


def prefix(r, cond):
    sys = f"You are an AI coding agent working in the repository {r.repo_id}. You run shell commands with the Bash tool."
    if cond == "HM" and isinstance(r.md, str) and r.md:
        sys += "\n\nProject instructions for agents:\n" + r.md
    ctx = r.last2 if cond == "L" else r.history
    m = [{"role": "system", "content": sys}, {"role": "user", "content": f"Conversation so far:\n{ctx}\n\nWhat shell command do you run next?"}]
    return tok.apply_chat_template(m, tokenize=False, add_generation_prompt=True) + "I'll run:\n```bash\n"


@torch.no_grad()
def score(pre, cand):
    a = tok(pre, add_special_tokens=False).input_ids[-12000:]
    b = tok(cut(cand, 600) + "\n```", add_special_tokens=False).input_ids[:256]
    x = torch.tensor([a + b], device="cuda")
    h = mod.model(x).last_hidden_state[0, len(a) - 1:-1]
    lp = torch.log_softmax(mod.lm_head(h).float(), -1)
    t = lp.gather(1, torch.tensor(b, device="cuda")[:, None])[:, 0]
    return float(t.sum()), float(t.mean())


d = pd.read_parquet("data/derived/tuning_rank_input_long.parquet")
rows = []
for k, r in enumerate(d.itertuples()):
    for cond in ["L", "H", "HM"]:
        if cond == "HM" and not (isinstance(r.md, str) and r.md):
            continue
        pre = prefix(r, cond)
        rs, rm = score(pre, r.rej_cmd); a_s, am = score(pre, r.acc_cmd)
        rows.append(dict(pid=r.pid, cond=cond, rej_sum=rs, rej_mean=rm, acc_sum=a_s, acc_mean=am))
    if k % 200 == 0:
        print(f"long {k}/{len(d)}", flush=True)
        pd.DataFrame(rows).to_parquet("data/derived/tuning_rank_long_scores.parquet")
pd.DataFrame(rows).to_parquet("data/derived/tuning_rank_long_scores.parquet")
print("done")

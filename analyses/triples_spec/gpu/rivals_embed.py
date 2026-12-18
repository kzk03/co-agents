"""対抗馬 3: 埋め込みの類似度(BAAI/bge-m3、多言語)。言葉と差の各要素の余弦を出して保存する(選び方と τ は rivals_gpu_eval.py で開発用だけから決める)。
入力 data/derived/triples_rivals_input.parquet、出力 data/derived/triples_rivals_embed.parquet(各対の {要素: 余弦})。
再現: docker run --rm --gpus all -u 1038:1038 -e HF_HOME=/hf -v /mnt/data1/kazuki-h/hf_cache:/hf -v $PWD:/work -w /work co-agents-gpu python analyses/triples_spec/gpu/rivals_embed.py"""
import json
import re

import pandas as pd
from sentence_transformers import SentenceTransformer

d = pd.read_parquet("data/derived/triples_rivals_input.parquet")
m = SentenceTransformer("BAAI/bge-m3", device="cuda")
m.max_seq_length = 512


def el(v):
    return re.sub(r"([a-z])([A-Z])", r"\1 \2", re.sub(r"[-_./=:@,{}*]+", " ", v[2:])).strip() or v[2:]


Q = m.encode(list(d.norm_reason.str.slice(0, 2000)), batch_size=16, normalize_embeddings=True, convert_to_tensor=True)
out = []
for i, r in enumerate(d.itertuples()):
    D = list(r.df)
    if not D:
        out.append("{}"); continue
    E = m.encode([el(v) for v in D], batch_size=64, normalize_embeddings=True, convert_to_tensor=True)
    out.append(json.dumps(dict(zip(D, (E @ Q[i]).float().cpu().tolist()))))
d.assign(scores=out)[["split", "sample", "pos", "scores"]].to_parquet("data/derived/triples_rivals_embed.parquet", index=False)
print("done", len(d))

"""md の行を文の埋め込み(BAAI/bge-m3)にして、文書全体の近さと、行ごとの「よそに意味の近い行があるか」を出す(2026-12-15)。

なぜ
  md_file_similarity.py の「よそと同じ行の割合」は行の完全一致で、言い換え・少しの書き足しを拾えない。
  ユーザー「ベクトル化して測ることできないの? 行の完全一致なんて滅多にないでしょ」。
  TF-IDF(単語の重なり)の文書の近さも、埋め込み(意味の近さ)で確かめ直す。

何をしたか
  入力 data/derived/md_lines_own.parquet(md_file_similarity.py SCOPE=own の (7)。写し 25 本を除いた、スキル以外の md の行)。
  (1) 違う文字列 216,820 行を bge-m3 で埋め込む(max_seq_length 128、正規化)。
  (2) 行ごとに、意味の近い上位 K=30 行(自分を除く)と余弦を出す(GPU で塊ごとに行列積)。
  (3) 文書の埋め込み = そのリポジトリの行の埋め込みから全体の平均を引いたものの平均(を正規化)。持ち主の違うリポジトリとの余弦の最大値。
  出力の解釈(しきい値・読み)は md_embed_eval.py(CPU)で行う。

出力
  data/derived/md_embed_lines.parquet(line_id, line, nn_ids[K], nn_sims[K])
  data/derived/md_embed_docs.parquet(repo_id, owner, max_other, nn_repo)

再現
  docker run --rm --gpus all -u 1038:1038 -e HF_HOME=/hf -v /mnt/data1/kazuki-h/hf_cache:/hf -v $PWD:/work -w /work \
    co-agents-gpu python analyses/mdcontent/gpu/md_embed_gpu.py
  (文書だけ出し直すときは -e DOC_ONLY=1。埋め込みは data/derived/md_embed_E.npy に置く)
"""
import numpy as np
import pandas as pd
import torch
from sentence_transformers import SentenceTransformer

K = 30
d = pd.read_parquet("data/derived/md_lines_own.parquet")
u = pd.Index(d.line.unique())
d["line_id"] = u.get_indexer(d.line)
print("行", len(d), "違う文字列", len(u), flush=True)

import os
CACHE = "data/derived/md_embed_E.npy"   # 埋め込みを置いておく(2 回目から読むだけ)
if os.path.exists(CACHE):
    E = torch.tensor(np.load(CACHE), device="cuda")
else:
    m = SentenceTransformer("BAAI/bge-m3", device="cuda")
    m.max_seq_length = 128
    m.half()
    E = m.encode(list(u), batch_size=256, normalize_embeddings=True, convert_to_tensor=True, show_progress_bar=False).half()
    np.save(CACHE, E.cpu().numpy())
print("埋め込み", tuple(E.shape), flush=True)

DOC_ONLY = os.environ.get("DOC_ONLY") == "1"
ids = np.zeros((len(u), K), dtype=np.int32)
sims = np.zeros((len(u), K), dtype=np.float16)
B = 4096
for i0 in (range(0) if DOC_ONLY else range(0, len(u), B)):
    S = E[i0:i0 + B] @ E.T
    r = torch.arange(S.shape[0], device="cuda")
    S[r, r + i0] = -2  # 自分を除く
    v, ix = S.topk(K, dim=1)
    ids[i0:i0 + B] = ix.cpu().numpy()
    sims[i0:i0 + B] = v.float().cpu().numpy()
if not DOC_ONLY:
    pd.DataFrame({"line_id": np.arange(len(u)), "line": u, "nn_ids": list(ids), "nn_sims": list(sims.astype(np.float32))}) \
        .to_parquet("data/derived/md_embed_lines.parquet", index=False)
print("近い行を出した", flush=True)

# 文書: 行の埋め込みの平均。2026-12-15、そのまま平均すると全部の文書が 0.97 前後に寄って区別がつかなかった
# (どの md も「コードの指示」という共通の成分を持つ)。そこで行の埋め込みから全体の平均を引いてから平均する(中心化)
reps = d.repo_id.unique()
rix = pd.Index(reps)
D = torch.zeros((len(reps), E.shape[1]), device="cuda", dtype=torch.float32)
Ed = E[torch.tensor(d.line_id.to_numpy(), device="cuda")].float()
Ed = Ed - Ed.mean(0, keepdim=True)
D.index_add_(0, torch.tensor(rix.get_indexer(d.repo_id), device="cuda"), Ed)
D = torch.nn.functional.normalize(D, dim=1)
S = (D @ D.T).cpu().numpy()
owner = np.array([r.split("/")[0].lower() for r in reps])
S[owner[:, None] == owner[None, :]] = -1
a = S.argmax(1)
pd.DataFrame({"repo_id": reps, "owner": owner, "max_other": S[np.arange(len(reps)), a], "nn_repo": reps[a]}) \
    .to_parquet("data/derived/md_embed_docs.parquet", index=False)
print("文書の近さを出した", len(reps), flush=True)

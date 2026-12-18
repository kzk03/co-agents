"""md_embed_gpu.py の結果を読む(2026-12-15)。

(1) 行: 各 (リポジトリ, 行) について、持ち主の違うリポジトリに、意味の近い行(余弦 ≥ TAU、上位 30 の中)か同じ文字列の行があるか。
    TAU を決めるため、近さの帯ごとに、持ち主の違う相手との対を seed 0 で書き出して読む(audit_samples/md_embed_line_pairs.txt)。
(2) リポジトリごとの「よそに意味の近い行がある割合」を、行の完全一致の割合(md_file_similarity_repo_own.csv の 共有の行の割合)と並べる。
(3) 文書: 埋め込みの平均での近さ(max_other)を、TF-IDF の近さ(word_max_other)と並べる。

再現: docker compose run --rm -T -e TAU=0.9 app python analyses/mdcontent/md_embed_eval.py
"""
import os
import random

import numpy as np
import pandas as pd

TAU = float(os.environ.get("TAU", 0.9))
d = pd.read_parquet("data/derived/md_lines_own.parquet")
L = pd.read_parquet("data/derived/md_embed_lines.parquet")
u = pd.Index(L.line)
d["line_id"] = u.get_indexer(d.line)
owners = d.groupby("line_id").owner.agg(frozenset)
own_of = owners.reindex(range(len(u))).to_numpy()
nn_ids = np.stack(L.nn_ids.to_numpy())
nn_sims = np.stack(L.nn_sims.to_numpy())

# (1) 帯ごとの対
random.seed(0)
bands = [(0.95, 1.01), (0.9, 0.95), (0.85, 0.9), (0.8, 0.85), (0.7, 0.8)]
with open("data/derived/audit_samples/md_embed_line_pairs.txt", "w") as f:
    smp = d.sample(20000, random_state=0)
    for lo, hi in bands:
        f.write(f"\n######## 余弦 {lo}〜{hi}\n")
        n = 0
        for r in smp.itertuples():
            for j, s in zip(nn_ids[r.line_id], nn_sims[r.line_id]):
                if lo <= s < hi and isinstance(own_of[j], frozenset) and (own_of[j] - {r.owner}):
                    f.write(f"[{s:.3f}] {r.line[:150]}\n     ↔ {u[j][:150]}\n")
                    n += 1
                    break
            if n >= 15:
                break


# (2) 行ごとの判定
def shared_sem(lid, ow, tau):
    if own_of[lid] - {ow}:
        return True  # 同じ文字列がよそにある
    for j, s in zip(nn_ids[lid], nn_sims[lid]):
        if s < tau:
            break
        o = own_of[j]
        if isinstance(o, frozenset) and (o - {ow}):
            return True
    return False


for tau in sorted({0.85, 0.9, 0.95, TAU}):
    d[f"sem_{tau}"] = [shared_sem(a, b, tau) for a, b in zip(d.line_id, d.owner)]
d["exact"] = [bool(own_of[a] - {b}) for a, b in zip(d.line_id, d.owner)]
rep = d.groupby("repo_id")[[c for c in d.columns if c.startswith("sem_")] + ["exact"]].mean()
print(f"リポジトリ {len(rep)}・行 {len(d):,}")
for c in rep.columns:
    x = rep[c]
    print(f"  {c}: 行の割合 {d[c].mean() * 100:.1f}%  リポジトリの中央値 {x.median() * 100:.1f}%  "
          f"0% {(x == 0).sum()}  10%未満 {((x > 0) & (x < .1)).sum()}  10〜20% {((x >= .1) & (x < .2)).sum()}  "
          f"20〜50% {((x >= .2) & (x < .5)).sum()}  50%以上 {(x >= .5).sum()}")
rep.to_csv("data/derived/md_embed_repo.csv")

# (3) 文書
D = pd.read_parquet("data/derived/md_embed_docs.parquet")
T = pd.read_csv("data/derived/md_file_similarity_repo_own.csv")[["repo_id", "word_max_other", "読んだ分類"]]
D = D.merge(T, on="repo_id", how="left")
print("文書(埋め込みの平均): 中央値", round(D.max_other.median(), 3))
for lo in [0.95, 0.9, 0.85, 0.8]:
    print(f"  ≥{lo}: {(D.max_other >= lo).sum()} 本")
print("  TF-IDF との順位の相関(Spearman)", round(D[["max_other", "word_max_other"]].corr("spearman").iloc[0, 1], 3))
print(D.sort_values("max_other", ascending=False).head(25)[["repo_id", "nn_repo", "max_other", "word_max_other", "読んだ分類"]].to_string(index=False))
D.to_csv("data/derived/md_embed_docs.csv", index=False)

"""スキル・スラッシュコマンド・サブエージェントの定義は、よそのリポジトリのものとどれだけ似ているか(2026-12-15)。

なぜ
  md_file_similarity.py(主張 234)は CLAUDE.md・AGENTS.md などの指示ファイルだけを見ていた。
  ユーザー「スキルもあるけどそっちは見てない? そっちに判断が現れている可能性は」「スキルの方も(類似度を)」。
  スキルは配布されているもの(OpenSpec・skill-creator など)をそのまま入れることが多いはずで、
  配られたものか、そのプロジェクトで書いたものかを分けておくと、後でスキルに判断が書かれているかを見るときの土台になる。

何をしたか
  (1) skills_extract.py の出力(HEAD の SKILL.md・.claude/commands/*.md・.claude/agents/*.md)から fork を除く。
      md_file_similarity.LAB["same"](同じプロジェクトの写し 25 本)も除く(写しどうしで似るだけなので)。
      本文が 200 文字未満のファイルは外す。同じリポジトリの中で中身がまったく同じファイル(.claude/skills と .agents/skills の二重など)は 1 つに畳む。
  (2) ファイル 1 本を 1 文書として TF-IDF(1〜2 語、sublinear_tf)。持ち主(repo_id の / の前)が違うリポジトリのファイルとの余弦の最大値を出す。
  (3) 帯(0.9 以上・0.7〜0.9・0.5〜0.7・0.3〜0.5・0.3 未満)ごとのファイル数を種類(skill/command/agent)ごとに。
      帯ごとに seed 0 で対を書き出して読む(audit_samples/skills_similarity_pairs.txt)。
  (4) リポジトリごとに「よそとほぼ同じファイル(余弦 ≥ TAU)の割合」。TAU は (3) を読んで決める(既定 0.7)。

使ったデータ
  data/derived/skills_head.parquet、data/swe-chat/repositories.parquet

出力
  data/derived/skills_similarity_file.csv、skills_similarity_repo.csv、audit_samples/skills_similarity_pairs.txt

再現
  docker compose run --rm -T app python analyses/mdcontent/skills_extract.py
  → docker compose run --rm -T app python analyses/mdcontent/skills_similarity.py

限界
  HEAD だけ(止めた時点ではない)。単語の重なりで、言い換えは似ていないと数える。
"""
import json
import os
import random
import sys

import duckdb
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

sys.path.insert(0, "analyses/mdcontent")
OUT = "data/derived"
TAU = float(os.environ.get("TAU", 0.7))
BANDS = [0, 0.3, 0.5, 0.7, 0.9, 1.0001]
BN = ["0.3 未満", "0.3〜0.5", "0.5〜0.7", "0.7〜0.9", "0.9 以上"]

# md_file_similarity.py の LAB["same"] を写す(読み込むと本体が走るので、ここに同じ一覧を置く)
SAME = ["KuzniAI/inception-engine", "dpiatkowski/inception-engine", "agentrhq/authsome", "manojbajaj95/authsome",
        "entireio/entire-graph", "suhaanthayyil/entire-sem", "entireio/entire-sem",
        "PanthroCorp-Limited/openclaw-skills", "panthrocorp/openclaw-skills",
        "sommelier-arena/sommelier-arena", "francoiducat/sommelier-arena",
        "marcus-sa/osabio", "osabiohq/osabio", "marcus-sa/brain",
        "serg-alexv/rhea-project", "timelabs-npo/rhea-project", "EduAI-Lab/AI-Tutor", "Whiteknight07/AiTutor",
        "athenian-programming/kotlin-lambdas", "pambrose/kotlin-lambdas",
        "scholar-zishan/-prompts.chat_prompt-library-for-AI", "anandgeorgejohny/AI-prompting-on-your-finger-tips",
        "le-dawg/AIRstack-Promptbar", "sunmh207/entire-dashboard", "xuxinlin123/entire"]

s = pd.read_parquet(f"{OUT}/skills_head.parquet")
rp = duckdb.sql("select repo_id, is_fork, repo_github_metadata m from 'data/swe-chat/repositories.parquet'").df()
rp["star"] = rp.m.map(lambda x: (json.loads(x) or {}).get("stargazers_count") if isinstance(x, str) else None)
forks = set(rp.loc[rp.is_fork.fillna(False), "repo_id"])
n0 = len(s)
s = s[~s.repo_id.isin(forks) & ~s.repo_id.isin(SAME)]
s = s[s.text.str.len() >= 200]
s = s.drop_duplicates(["repo_id", "text"]).reset_index(drop=True)
print(f"ファイル {n0} → fork・写し・200 文字未満・同じリポジトリ内の重複を除いて {len(s)}・リポジトリ {s.repo_id.nunique()}", flush=True)
print(s.groupby("kind").agg(files=("path", "size"), repos=("repo_id", "nunique")), flush=True)

owner = s.repo_id.str.split("/").str[0].str.lower().to_numpy()
X = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, token_pattern=r"(?u)\b\w+\b", min_df=1).fit_transform(s.text)
best = np.zeros(len(s))
arg = np.zeros(len(s), dtype=int)
for i0 in range(0, len(s), 1000):   # 大きいので塊に分けて
    S = (X[i0:i0 + 1000] @ X.T).toarray()
    S[owner[i0:i0 + 1000, None] == owner[None, :]] = -1
    arg[i0:i0 + 1000] = S.argmax(1)
    best[i0:i0 + 1000] = S[np.arange(S.shape[0]), arg[i0:i0 + 1000]]
s["max_other"] = best
s["nn_repo"] = s.repo_id.to_numpy()[arg]
s["nn_path"] = s.path.to_numpy()[arg]
s["band"] = pd.cut(s.max_other, BANDS, labels=BN, right=False)
s.drop(columns=["text"]).to_csv(f"{OUT}/skills_similarity_file.csv", index=False)

for k, g in s.groupby("kind"):
    vc = g.band.value_counts().reindex(BN)
    print(f"{k}: {len(g)} 本、中央値 {g.max_other.median():.3f}  " + "  ".join(f"{b} {vc[b]}" for b in BN), flush=True)

rep = s.assign(dist=s.max_other >= TAU).groupby("repo_id").agg(n=("path", "size"), n_dist=("dist", "sum"))
rep["own"] = rep.n - rep.n_dist
rep.to_csv(f"{OUT}/skills_similarity_repo.csv")
print(f"TAU={TAU}: リポジトリ {len(rep)}。よそとほぼ同じでないファイルを 1 本以上持つ {int((rep.own > 0).sum())} 本、"
      f"全部がよそとほぼ同じ {int((rep.own == 0).sum())} 本", flush=True)

random.seed(0)
with open(f"{OUT}/audit_samples/skills_similarity_pairs.txt", "w") as f:
    for b in BN[::-1]:
        g = s[s.band == b]
        for i in random.sample(list(g.index), min(6, len(g))):
            j = arg[i]
            f.write(f"\n===== [{b}] {s.max_other[i]:.3f}  {s.repo_id[i]}:{s.path[i]}  ↔  {s.repo_id[j]}:{s.path[j]}\n")
            for t in (s.text[i], s.text[j]):
                f.write("--- " + t[:600].replace("\n", " ⏎ ") + "\n")
print("書き出した", flush=True)

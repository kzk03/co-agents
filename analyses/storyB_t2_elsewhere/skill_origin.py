"""T2-2b 判断が書かれていた・逆が書かれていたスキル等のファイルは、配られたものかプロジェクトで書いたものか(2026-12-15、トラック 2)。

何をしたか: 読んで判定が付いたファイル(下の FILES)について、storyB_t2_tree_files の持ち主の違うリポジトリにある skill のファイルと
  行の集合の重なり(空行を除き前後の空白を落とした行の Jaccard)の最大を出す。0.5 以上なら配られたものとみなす目安。
  (共有の skills_similarity_file.csv はまだ作られていなかったので、取り出した 188 リポジトリの中だけで測る)
データ: data/derived/storyB_t2_tree_files・storyB_t2_blobs
再現: docker compose run --rm -T app python analyses/storyB_t2_elsewhere/skill_origin.py
"""
import pandas as pd

FILES = [("FSM1/cipher-box", ".claude/agents/gsd-code-fixer.md"), ("gabadi/crap4py", ".claude/skills/agent-retro/SKILL.md"),
         ("gabadi/crap4py", ".claude/skills/recall/SKILL.md"), ("gabadi/crap4py", ".claude/skills/replay/SKILL.md")]
T = pd.read_parquet("data/derived/storyB_t2_tree_files.parquet")
T = T[T.cat == "skill"].drop_duplicates(["repo_id", "sha"])
B = pd.read_parquet("data/derived/storyB_t2_blobs.parquet").drop_duplicates(["repo_id", "sha"]).set_index(["repo_id", "sha"]).text
T["L"] = [frozenset(x.strip() for x in B.get((r, s), "").splitlines() if x.strip()) for r, s in zip(T.repo_id, T.sha)]
T["owner"] = T.repo_id.str.split("/").str[0]
for repo, path in FILES:
    me = T[(T.repo_id == repo) & (T.path == path)]
    if me.empty:
        print(repo, path, "無い")
        continue
    L = me.L.iloc[-1]
    o = T[T.owner != repo.split("/")[0]]
    j = o.L.map(lambda M: len(L & M) / max(1, len(L | M)))
    k = j.idxmax()
    print(f"{repo} {path}: 行 {len(L)}・よその最大 Jaccard {j.max():.2f}({o.loc[k, 'repo_id']} {o.loc[k, 'path']})・0.5 以上 {int((j >= 0.5).sum())} ファイル")

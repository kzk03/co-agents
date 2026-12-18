"""RQ3 の「md」を、エージェントが実際に読み込む範囲(@ の取り込み・シンボリックリンクの行き先まで)に広げたら、
「指した名前が止めた時点の md に無い」はどれだけ動くか(2026-12-15、トラック 2)。

背景: loaded.py で、CLAUDE.md が「@AGENTS.md」「@docs/dev-guide/guidelines-internal.md」のように別のファイルを取り込む、
  またはシンボリックリンクであることが多いと分かった。定義ファイル 7 種(DEF)だけを md と呼ぶと、取り込まれる文書を落とす。
何をしたか: 729 対(止めた時点の commit がある 699)で、md = DEF のファイル + それらが @ で取り込む .md(2 段まで)+ シンボリックリンクの行き先。
  名前が語として出るかを、DEF だけの版(count.py の md_hit)と並べる。区間は人単位 bootstrap 2,000・seed 0。
データ: data/derived/storyB_t2_elsewhere.parquet・storyB_t2_tree_files・storyB_t2_blobs
再現: docker compose run --rm -T app python analyses/storyB_t2_loaded/md_with_imports.py
"""
import re

import numpy as np
import pandas as pd

OUT = "data/derived"
E = pd.read_parquet(f"{OUT}/storyB_t2_elsewhere.parquet")
T = pd.read_parquet(f"{OUT}/storyB_t2_tree_files.parquet")
B = pd.read_parquet(f"{OUT}/storyB_t2_blobs.parquet").drop_duplicates(["repo_id", "sha"])
txt = {(r.repo_id, r.sha): r.text for r in B.itertuples() if r.state == "ok"}
FILES = {k: dict(zip(g.path, g.sha)) for k, g in T.groupby(["repo_id", "commit"])}
IMP = re.compile(r"(?<![\w`])@([\w./-]+\.md)")


def md_set(repo, commit):
    F = FILES.get((repo, commit), {})
    cats = T[(T.repo_id == repo) & (T.commit == commit)].set_index("path").cat
    base = {p for p in F if cats.get(p) == "md"}
    seen, frontier = set(base), set(base)
    for _ in range(2):
        nxt = set()
        for p in frontier:
            body = txt.get((repo, F[p]), "")
            if "\n" not in body.strip() and body.strip():
                tgt = (p.rsplit("/", 1)[0] + "/" if "/" in p else "") + body.strip()
                for q in (body.strip(), tgt):
                    if q in F:
                        nxt.add(q)
            d = p.rsplit("/", 1)[0] + "/" if "/" in p else ""
            for m in IMP.finditer(body):
                q = m.group(1).lstrip("./")
                for cand in (q, d + q):
                    if cand in F:
                        nxt.add(cand)
        nxt -= seen
        seen |= nxt
        frontier = nxt
    return base, seen - base


cache = {}
rows = []
for r in E.itertuples():
    k = (r.repo_id, r.commit)
    if k not in cache:
        base, extra = md_set(*k)
        F = FILES.get(k, {})
        cache[k] = ("\n".join(txt.get((r.repo_id, F[p]), "") for p in extra).lower(), len(extra))
    t, n_extra = cache[k]
    hit = any(re.search(r"(?<![\w-])" + re.escape(n.lower()) + r"(?![\w-])", t) for n in r.names.split()) if t else False
    rows.append(dict(user_id=r.user_id, md_hit=r.md_hit, extra_hit=hit, n_extra=n_extra))
D = pd.DataFrame(rows)
D["wide"] = D.md_hit | D.extra_hit
print(f"判断 {len(D)}: 取り込み・リンク先の .md がある {(D.n_extra > 0).sum()}({(D.n_extra > 0).mean()*100:.1f}%)")
rng = np.random.default_rng(0)
us = D.user_id.unique()
G = {u: D[D.user_id == u] for u in us}
for col in ["md_hit", "wide"]:
    v = [pd.concat([G[u] for u in rng.choice(us, len(us))])[col].mean() for _ in range(2000)]
    print(f"  名前が md に出る({'DEF だけ' if col == 'md_hit' else 'DEF + 取り込み'}): {D[col].mean()*100:.1f}% [{np.percentile(v, 2.5)*100:.1f}, {np.percentile(v, 97.5)*100:.1f}]")
print(f"  取り込みで新たに出るようになった {(D.wide & ~D.md_hit).sum()}")

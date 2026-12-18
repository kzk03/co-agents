"""T2-2・T2-2b 名前が md 以外にだけ出た判断を書き出して読む(2026-12-15、トラック 2)。

何をしたか: count.py の段で「skill にだけ」は全部(44)、「README・文書にだけ」「設定にだけ」は合わせて seed 201 で 40 件
  (storyB_t1_holdout_pairs.csv のセッションを除く)。止めの言葉・指した要素・止められた案・通った案と、
  名前が出た行(置き場所ごとに、ファイルのパスと行、最大 8 行)を書き出す。判定は read.py に書く。
  別に、数え方の確かめとして 10 件(seed 0)を、ls-tree・git show・素朴な部分文字列の検索で数え直し、count.py と食い違わないかを出す。
データ: data/derived/storyB_t2_elsewhere・storyB_t2_tree_files・storyB_t2_blobs・triples_judgments_all・storyB_t1_holdout_pairs
出力: data/derived/audit_samples/storyB_t2_elsewhere_skill.tsv・storyB_t2_elsewhere_doc.tsv
再現: docker compose run --rm -T app python analyses/storyB_t2_elsewhere/dump.py
"""
import re
import subprocess
import sys

import pandas as pd

sys.path.insert(0, "analyses/storyB_t2_md_at_start")
from pairs import load_pairs  # noqa: E402

OUT = "data/derived"
E = pd.read_parquet(f"{OUT}/storyB_t2_elsewhere.parquet")
P = load_pairs().set_index("pid")
T = pd.read_parquet(f"{OUT}/storyB_t2_tree_files.parquet")
B = pd.read_parquet(f"{OUT}/storyB_t2_blobs.parquet").drop_duplicates(["repo_id", "sha"])
txt = {(r.repo_id, r.sha): r.text for r in B.itertuples() if r.state == "ok"}
SHA = {(r.repo_id, r.commit, r.path): r.sha for r in T.itertuples()}
hold = set(pd.read_csv(f"{OUT}/storyB_t1_holdout_pairs.csv").session_id)


def lines(r, cats):
    out = []
    names = r.names.split()
    pats = [re.compile(r"(?<![\w-])" + re.escape(n.lower()) + r"(?![\w-])") for n in names]
    for c in cats:
        for p in getattr(r, f"{c}_files").split():
            t = txt.get((r.repo_id, SHA.get((r.repo_id, r.commit, p))), "")
            for ln in t.splitlines():
                if any(q.search(ln.lower()) for q in pats):
                    out.append(f"[{c}] {p}: {ln.strip()[:220]}")
                    break
            if len(out) >= 8:
                return out
    return out


def dump(df, cats, fn):
    rows = []
    for r in df.itertuples():
        p = P.loc[r.pid]
        rows.append(dict(pid=r.pid, source=r.source, user_id=r.user_id, repo_id=r.repo_id, 言葉=" ".join(str(p.norm_reason).split())[:300],
                         要素=" ".join(p.an), 止めた案=str(p.rej_cmd)[:200], 通った案=str(p.acc_cmd)[:200], 名前=r.names,
                         行=" ⏎ ".join(lines(r, cats)), 判定=""))
    pd.DataFrame(rows).to_csv(f"{OUT}/audit_samples/{fn}", sep="\t", index=False)
    print(fn, len(rows))


E = E[~E.session_id.isin(hold)]
dump(E[E.level == "skill にだけ"], ["skill"], "storyB_t2_elsewhere_skill.tsv")
dump(E[E.level.isin(["README・文書にだけ", "設定にだけ"])].sample(40, random_state=201), ["readme", "doc", "config"], "storyB_t2_elsewhere_doc.tsv")

# ---- 数え方の確かめ(素朴に数え直す)
st = pd.read_csv("data/repos/_status.csv").set_index("repo_id").path.to_dict()
bad = 0
for r in pd.read_parquet(f"{OUT}/storyB_t2_elsewhere.parquet").sample(10, random_state=0).itertuples():
    path = st[r.repo_id]
    ls = subprocess.run(["git", "-C", path, "ls-tree", "-r", "--name-only", r.commit], capture_output=True, text=True).stdout.splitlines()
    readme = [f for f in ls if re.search(r"(^|/)README[^/]*$", f, re.I) and not re.search(r"(^|/)(node_modules|vendor|third_party|\.venv|site-packages)/", f)]
    hit = False
    for f in readme:
        body = subprocess.run(["git", "-C", path, "show", f"{r.commit}:{f}"], capture_output=True, text=True, errors="replace").stdout.lower()
        for n in r.names.split():
            for m in re.finditer(re.escape(n.lower()), body):
                a, b = m.start(), m.end()
                if (a == 0 or not (body[a - 1].isalnum() or body[a - 1] in "_-")) and (b == len(body) or not (body[b].isalnum() or body[b] in "_-")):
                    hit = True
    bad += hit != r.readme_hit
    print(f"  pid {r.pid}: 素朴 {hit}・count.py {r.readme_hit}")
print(f"README の数え直し 10 件で食い違い {bad}")

"""中断の対の 3 つ目の標本で、突き合わせと「作品・人の名前を外す」版(anchor_own)を確かめる(2026-12-14 深夜、A)。

なぜ
  中断の 2 標本 80 件の空振りを読み(_fp_int.py)、プロジェクト名がパスに出るだけの当たり(marin・sandcastle)を
  リポジトリ名・利用者名で外す規則(spec_lib.anchor_own)を作った。作った標本で測ると甘いので、規則を凍結してから新しい 40 件で測る。
標本と参照
  interrupt_corrections の 668 から、seed 2・seed 3 の 80 件を除き seed 5 で 40 件(anchor_eval_interrupt3_ids.tsv、人 32)。
  _int3.txt(_dump_int3.py)を読み、参照(REF_INT3)を方法の出力を見る前に書いた。基準は anchor_eval.py と同じ。
指標は anchor_eval_interrupt.py と同じ(精度 = 出力した要素のうち参照に入る割合、再現率 = 参照のある対で 1 つでも当たる割合)。
再現手順
  docker compose run --rm -T app python analyses/triples_spec/_dump_int3.py
  docker compose run --rm -T app python analyses/triples_spec/anchor_eval_interrupt3.py
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
sys.path.insert(0, "analyses/triples_spec")
from prompt_corrections_lib import GENERIC, anchor, anchor_code  # noqa: E402
from spec_lib import anchor_own  # noqa: E402

REF_INT3 = {
    0: ["T:repos/ohcnetwork/care_fe/pulls/16627"], 1: [], 2: [], 3: [], 4: [], 5: [], 6: [], 7: [],
    8: ["T:feat/harness-context-economy:skills/1natsu-document-harness-model/SKILL.md"], 9: [], 10: ["S:git commit", "F:git -m"], 11: [],
    12: ["S:git worktree"], 13: [], 14: [], 15: [], 16: [], 17: [], 18: ["T:checks"], 19: [], 20: ["T:tests/Integration", "T:tests/Unit"],
    21: ["S:gh run", "F:gh --log-failed"], 22: ["T:scripts/install.sh"], 23: ["F:rsync --delete"], 24: [], 25: ["S:git merge", "T:main"],
    26: ["S:git commit"], 27: [], 28: ["T:Release"], 29: ["S:git fetch", "T:origin"], 30: [], 31: [], 32: [], 33: ["S:git add"],
    34: ["T:docs/superpowers/references/unirep-references.md"], 35: [], 36: [], 37: [],
    38: ["F:git -f", "T:docs/plans/2026-04-23-security-review-skill-design.md"], 39: ["F:git --stat"],
}
x = pd.read_parquet("data/derived/interrupt_corrections.parquet")
x = x[x.has_C & ((x.R.map(len) + x.A.map(len)) > 0)]
old = x.sample(40, random_state=2)
s2 = x.drop(old.index).sample(40, random_state=3)
z = x.drop(old.index.union(s2.index)).sample(40, random_state=5).reset_index(drop=True)
ids = pd.read_csv("data/derived/audit_samples/anchor_eval_interrupt3_ids.tsv", sep="\t", index_col=0)
assert (ids.session_id.values == z.session_id.values).all()
for i, L in REF_INT3.items():
    assert set(L) <= set(z.R[i]) | set(z.A[i]), (i, L)
rows = []
for i, r in z.iterrows():
    acc = set(REF_INT3[i])
    R, A = set(r.R), set(r.A)
    S = {"df": {v for v in R | A if not (v.startswith("P:") and v[2:] in GENERIC)},
         "an": {a[1:] for a in anchor(str(r.norm_reason), R, A)} | {a[1:] for a in anchor_code(r.norm_reason, R, A)},
         "own": anchor_own(r.norm_reason, R, A, r.repo_id, r.user_id)}
    d = {"user_id": r.user_id, "has_ref": bool(acc)}
    for k, X in S.items():
        d.update({f"{k}_n": len(X), f"{k}_ok": len(X & acc), f"{k}_hit": bool(X & acc)})
    rows.append(d)
e = pd.DataFrame(rows)
e.to_parquet("data/derived/triples_anchor_eval_interrupt3.parquet", index=False)
rng = np.random.default_rng(0)


def boot(f):
    us = e.user_id.unique()
    IX = {u: np.flatnonzero(e.user_id.values == u) for u in us}
    v = [f(e.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])]) for _ in range(2000)]
    return f"{f(e):.0%} [{np.nanpercentile(v, 2.5):.0%}, {np.nanpercentile(v, 97.5):.0%}]"


print(f"中断の標本 3: 40・人 {e.user_id.nunique()}・言葉が差の要素を指す対 {e.has_ref.sum()}")
for k, lab in [("df", "差だけ"), ("an", "突き合わせ"), ("own", "突き合わせ − 作品・人の名前")]:
    print(f"  {lab}: 出力 {int(e[f'{k}_n'].sum())}・精度 {boot(lambda d, k=k: d[f'{k}_ok'].sum() / max(d[f'{k}_n'].sum(), 1))}・"
          f"再現率 {boot(lambda d, k=k: d[d.has_ref][f'{k}_hit'].mean())}・空振り {boot(lambda d, k=k: (d[~d.has_ref][f'{k}_n'] > 0).mean())}")

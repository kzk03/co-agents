"""突き合わせが別の種類の場面(中断)にも通じるか(2026-12-14 夜)。

なぜ
  主張 193 は却下のコマンドの対だけ。中断(人がエージェントを止めて発話した場面、interrupt_corrections.py)の対で、
  同じ方法・同じ基準の精度と再現率が出るかを見る。中断の対は突き合わせを作るときに使っていない(言葉の規則は却下で作った)。

標本と参照
  中断の対のうち同じ目的(条件あり)で差がある 668 から seed 2 で 40 件(anchor_eval_interrupt_ids.tsv)。
  Claude が読み、受け入れる要素(REF_INT)を方法の出力を見る前に書いた。基準は anchor_eval.py と同じ。
方法・指標は anchor_eval_test.py と同じ。

再現手順
  docker compose run --rm -T app python analyses/triples/interrupt_corrections.py   (前提)
  docker compose run --rm -T app python analyses/triples/anchor_eval_interrupt.py
"""
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
from prompt_corrections_lib import GENERIC, STOP, anchor, anchor2, anchor_code, name  # noqa: E402

REF_INT = {
    0: [], 1: [], 2: [], 3: ["S:git checkout", "F:git -b", "T:chore/branching-convention"], 4: [], 5: ["T:leaderboard-top", "T:leaderboard-submit"],
    6: [], 7: [], 8: [], 9: [], 10: ["T:docs/*/guide/sponsor.md"], 11: ["F:git --no-verify"], 12: [],
    13: ["S:git checkout", "F:git -b", "T:feat/bash-fs-overlay-unification"], 14: ["T:improve/add-screenshots-to-docs"], 15: ["F:git --no-verify"],
    16: ["T:tests/providers/test_matter.py", "F:git --"], 17: [], 18: [], 19: ["F:ssh -i", "T:~/.ssh/ci-deploy-key"], 20: [],
    21: ["F:git -b", "T:fix-sync-loop-user-id-status", "F:git -D"], 22: [], 23: [], 24: ["S:git stash", "T:list"], 25: [],
    26: ["T:docs", "S:git rm", "F:git --cached", "T:docs/ideation.md", "T:.gitignore"], 27: [], 28: ["S:gh auth", "T:~/.config/gh"], 29: [],
    30: [], 31: ["S:git push", "T:chore/add-todos-ipns-vault", "T:origin", "F:git -u"], 32: ["S:git commit"], 33: [],
    34: ["T:fix/dead-node-gating", "T:repos/raman325/lock_code_manager/pulls/889/comments", "S:git checkout", "S:gh api"],
    35: ["T:dev", "S:git push", "T:origin"], 36: ["S:gh release", "T:isDraft,assets", "T:raven-ai-v0.1.7"], 37: ["S:git commit"],
    38: ["S:git commit", "F:git -m"], 39: [],
}
x = pd.read_parquet("data/derived/interrupt_corrections.parquet")
x = x[x.has_C & ((x.R.map(len) + x.A.map(len)) > 0)]
z = x.sample(40, random_state=2).reset_index(drop=True)
ids = pd.read_csv("data/derived/audit_samples/anchor_eval_interrupt_ids.tsv", sep="\t", index_col=0)
assert (ids.session_id.values == z.session_id.values).all()
s = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
PROGS = {v[2:] for L in s.R.tolist() + s.A.tolist() + s.C.tolist() for v in L if v.startswith("P:")} - GENERIC


def parts(n):
    return {n} | {p for p in re.split(r"[-_./=:@,]+", n) if len(p) >= 4 and not p.isdigit() and p not in STOP}


def words_only(txt):
    t = str(txt)
    toks = set(re.findall(r"`([^`\n]{2,80})`", t))
    for w in re.findall(r"[A-Za-z0-9_./@:~-]{3,}", t):
        w = w.strip(".:,")
        if re.search(r"[_./@\d-]", w) or re.search(r"[a-z][A-Z]", w) or w.lower() in PROGS:
            toks.add(w)
    return {v.lower() for v in toks}


rows = []
for i, r in z.iterrows():
    acc = set(REF_INT[i])
    R, A = set(r.R), set(r.A)
    diff = {v for v in R | A if not (v.startswith("P:") and v[2:] in GENERIC)}
    an = {a[1:] for a in anchor(str(r.norm_reason), R, A)} | {a[1:] for a in anchor_code(r.norm_reason, R, A)}
    an2 = {a[1:] for a in anchor2(str(r.norm_reason), R, A)} | {a[1:] for a in anchor_code(r.norm_reason, R, A)}
    wo = words_only(r.norm_reason)
    acc_names = set().union(*[parts(name(v)) for v in acc]) if acc else set()
    wo_ok = {w for w in wo if w in acc_names or any(p in acc_names for p in parts(w.split()[-1].split("/")[-1].lstrip("-")))}
    d = {"user_id": r.user_id, "has_ref": bool(acc), "wo_n": len(wo), "wo_ok": len(wo_ok), "wo_hit": bool(wo_ok)}
    for k, S in [("df", diff), ("an", an), ("an2", an2)]:
        d.update({f"{k}_n": len(S), f"{k}_ok": len(S & acc), f"{k}_hit": bool(S & acc)})
    rows.append(d)
e = pd.DataFrame(rows)
e.to_parquet("data/derived/triples_anchor_eval_interrupt.parquet", index=False)
rng = np.random.default_rng(0)


def boot(f):
    us = e.user_id.unique()
    IX = {u: np.flatnonzero(e.user_id.values == u) for u in us}
    v = [f(e.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])]) for _ in range(2000)]
    return f"{f(e):.0%} [{np.nanpercentile(v, 2.5):.0%}, {np.nanpercentile(v, 97.5):.0%}]"


print(f"中断の標本 40・人 {e.user_id.nunique()}・言葉が差の要素を指す対 {e.has_ref.sum()}")
for k, lab in [("wo", "言葉だけ"), ("df", "差だけ"), ("an", "突き合わせ"), ("an2", "突き合わせ(広げた版)")]:
    print(f"  {lab}: 出力 {int(e[f'{k}_n'].sum())}・精度 {boot(lambda d, k=k: d[f'{k}_ok'].sum() / max(d[f'{k}_n'].sum(), 1))}・"
          f"再現率 {boot(lambda d, k=k: d[d.has_ref][f'{k}_hit'].mean())}・空振り {boot(lambda d, k=k: (d[~d.has_ref][f'{k}_n'] > 0).mean())}")

"""突き合わせの評価を中断の対でもう 1 標本(2026-12-14 深夜、A)。

なぜ
  主張 193 の中断の評価は 40 件(人 26)で、精度の区間が [29, 86] と広い。重ならない 40 件を足して区間を狭める。
  あわせて、主張 198 の後に作った規則(語の出やすさ・置き換え)は使わず、凍結済みの段 1・2・2b だけを当てる。
標本と参照
  interrupt_corrections.py の対のうち同じ目的(条件あり)で差がある 668 から、anchor_eval_interrupt.py の 40 件(seed 2)を除き、
  seed 3 で 40 件(anchor_eval_interrupt2_ids.tsv、人 30)。Claude が _int2.txt を読んで受け入れる要素(REF_INT2)を、
  方法の出力を見る前に書いた。基準は anchor_eval.py と同じ(言葉が名前または意味で指している差の要素)。
方法・指標は anchor_eval_interrupt.py と同じ。2 標本を合わせた値も出す。
再現手順
  docker compose run --rm -T app python analyses/triples/interrupt_corrections.py   (前提)
  docker compose run --rm -T app python analyses/triples_spec/_dump_int2.py          (標本と読む用の文)
  docker compose run --rm -T app python analyses/triples_spec/anchor_eval_interrupt2.py
"""
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
from prompt_corrections_lib import GENERIC, STOP, anchor, anchor2, anchor_code, name  # noqa: E402

REF_INT2 = {
    0: [], 1: [], 2: ["T:checks"], 3: ["T:repos/ravencloak-org/Raven/pulls/207/comments"], 4: ["S:git remote"], 5: [], 6: [], 7: [],
    8: ["S:git remote"], 9: ["S:git commit"], 10: [], 11: [], 12: ["S:git push"], 13: ["S:git commit"], 14: [], 15: ["T:docs/plans"],
    16: ["T:package.json", "T:extension/package.json"], 17: ["T:LOCAL_CI_PARITY_INVARIANTS.md"], 18: ["S:security dump-keychain"], 19: [],
    20: [], 21: [], 22: [], 23: [], 24: ["T:public", "F:gh --visibility"], 25: [], 26: ["T:.github/workflows/release-gate.yml"],
    27: ["T:add", "T:remove"], 28: [], 29: ["T:v0.16.0", "T:v0.16.0...v0.15.0"], 30: ["T:rspec"],
    31: [], 32: ["F:gh --title", "T:title", "T:edit", "F:gh --body-file"], 33: ["T:master"], 34: ["T:install"], 35: [], 36: [], 37: [],
    38: ["S:git checkout", "F:git -b"], 39: [],
}
x = pd.read_parquet("data/derived/interrupt_corrections.parquet")
x = x[x.has_C & ((x.R.map(len) + x.A.map(len)) > 0)]
old = x.sample(40, random_state=2)
z = x.drop(old.index).sample(40, random_state=3).reset_index(drop=True)
ids = pd.read_csv("data/derived/audit_samples/anchor_eval_interrupt2_ids.tsv", sep="\t", index_col=0)
assert (ids.session_id.values == z.session_id.values).all()
for i, L in REF_INT2.items():
    assert set(L) <= set(z.R[i]) | set(z.A[i]), (i, L)
s = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
PROGS = {v[2:] for L in s.R.tolist() + s.A.tolist() + s.C.tolist() for v in L if v.startswith("P:")} - GENERIC
REF_INT = REF_INT2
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
e.to_parquet("data/derived/triples_anchor_eval_interrupt2.parquet", index=False)
rng = np.random.default_rng(0)


def boot(f):
    us = e.user_id.unique()
    IX = {u: np.flatnonzero(e.user_id.values == u) for u in us}
    v = [f(e.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])]) for _ in range(2000)]
    return f"{f(e):.0%} [{np.nanpercentile(v, 2.5):.0%}, {np.nanpercentile(v, 97.5):.0%}]"


print(f"中断の標本 2: 40・人 {e.user_id.nunique()}・言葉が差の要素を指す対 {e.has_ref.sum()}")
both = pd.concat([pd.read_parquet("data/derived/triples_anchor_eval_interrupt.parquet"), e], ignore_index=True)
for nm, d in [("標本 2", e), ("2 標本を合わせて 80", both)]:
    e = d
    print(f"[{nm}] 人 {e.user_id.nunique()}・指す対 {e.has_ref.sum()}")
    for k, lab in [("wo", "言葉だけ"), ("df", "差だけ"), ("an", "突き合わせ"), ("an2", "突き合わせ(広げた版)")]:
        print(f"  {lab}: 出力 {int(e[f'{k}_n'].sum())}・精度 {boot(lambda d, k=k: d[f'{k}_ok'].sum() / max(d[f'{k}_n'].sum(), 1))}・"
              f"再現率 {boot(lambda d, k=k: d[d.has_ref][f'{k}_hit'].mean())}・空振り {boot(lambda d, k=k: (d[~d.has_ref][f'{k}_n'] > 0).mean())}")

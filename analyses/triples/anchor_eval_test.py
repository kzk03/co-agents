"""A1 の確かめ(2026-12-14 夜): 開発用の 60 件(anchor_eval.py)と重ならない別の 60 件で、取り出し方を比べ直す。

なぜ
  段 2b(名前の切り方を広げる、prompt_corrections_lib.name_parts)は開発用の 60 件の取りこぼしを見て作ったので、
  同じ 60 件での改善(再現率 35% → 47%)は甘く出ている。別の 60 件で、参照を先に書いてから全方法を当てる。

標本と参照
  485 件から開発用の 60 件を除き、seed 1 で 60 件(anchor_eval_test_ids.tsv)。Claude が読み、受け入れる要素(REF_TEST)を
  方法の出力を見る前に書いた。基準は anchor_eval.py と同じ(人の言葉が名前か意味で指している差の要素。指していなければ空)。
方法・指標は anchor_eval.py と同じ。段 2b を含む「突き合わせ(広げた版)」を足す。

再現手順
  docker compose run --rm -T app python analyses/triples/anchor_eval_test.py
"""
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
from prompt_corrections_lib import GENERIC, STOP, anchor, anchor2, anchor_code, name  # noqa: E402

REF_TEST = {
    0: [], 1: [], 2: [], 3: [], 4: [], 5: ["T:condition", "T:custom_components/lock_code_manager/domain/services.py"], 6: [], 7: [],
    8: ["S:prek install", "F:prek --overwrite", "T:.git/hooks/pre-commit", "T:.git/hooks/pre-commit.legacy", "F:rm -f"],
    9: ["S:git stash", "T:push", "F:git -m"], 10: [], 11: ["S:git checkout", "S:git stash", "T:list"], 12: ["T:TestIndex", "F:go -run"],
    13: [], 14: ["T:repos/hashicorp/terraform/releases"], 15: ["P:setup-smoke-test.sh", "T:/tmp/dirigent-smoke-test"], 16: [], 17: [],
    18: [], 19: ["T:start", "F:agentstation --agent"],
    20: ["T:job-logs", "T:scripts/ray/cluster.py", "T:us-east5-a", "F:uv --cluster", "T:REDACTED"], 21: ["P:cmd.exe", "T:/c"],
    22: ["S:ssh sandman"], 23: [], 24: ["T:checkpoints/grpo_cat_a/gemma-4-26B-A4B-it/checkpoint-*"], 25: ["F:git --no-verify"],
    26: ["S:dvc repro", "T:task_a_sft_remediate", "F:dvc -s", "S:dvc push"], 27: ["P:python", "S:python pytest", "F:python -m"],
    28: ["S:git branch", "F:git --show-current"], 29: ["T:TODO.md"], 30: [], 31: [], 32: [], 33: ["F:docker --tail"],
    34: ["T:ios/cmux/Assets.xcassets"], 35: ["P:make", "S:make lint-rust-fix", "T:FEATURES=Q", "T:PACKAGES=Q", "P:cargo", "S:cargo check"],
    36: ["P:ssh", "T:git@github.com"], 37: [], 38: [], 39: ["T:stop", "S:entire hooks"], 40: [], 41: ["T:scripts/run_pr_preflight.py"],
    42: ["S:gh release", "T:isDraft,assets"], 43: [], 44: [], 45: [], 46: ["T:flutter-java-version-derivation", "P:openspec", "S:openspec status"],
    47: [], 48: ["T:examples/example.ts", "T:tsx", "T:packages/core/tests/unit/rerender-missing-shadows.test.ts", "T:esbuild"],
    49: ["T:integ/agent-feedback-stack", "S:git checkout", "F:git -b"], 50: ["T:main", "T:fix/ci-deploys-can-approve"], 51: [], 52: [],
    53: [], 54: ["T:.venv/bin/activate", "P:uv", "S:uv run", "P:python"], 55: [], 56: ["F:uv --submit"], 57: ["T:v1.0.0"],
    58: [], 59: ["P:make", "S:make build-distributed-dev", "P:cargo", "S:cargo build"],
}
s = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
z = s.drop(s.sample(60, random_state=0).index).sample(60, random_state=1).reset_index(drop=True)
ids = pd.read_csv("data/derived/audit_samples/anchor_eval_test_ids.tsv", sep="\t", index_col=0)
assert (ids.session_id.values == z.session_id.values).all() and (ids.tool_call_id.values == z.tool_call_id.values).all()
PROGS = {x[2:] for L in s.R.tolist() + s.A.tolist() + s.C.tolist() for x in L if x.startswith("P:")} - GENERIC


def parts(n):
    return {n} | {p for p in re.split(r"[-_./=:@,]+", n) if len(p) >= 4 and not p.isdigit() and p not in STOP}


def words_only(txt):
    t = str(txt)
    toks = set(re.findall(r"`([^`\n]{2,80})`", t))
    for w in re.findall(r"[A-Za-z0-9_./@:~-]{3,}", t):
        w = w.strip(".:,")
        if re.search(r"[_./@\d-]", w) or re.search(r"[a-z][A-Z]", w) or w.lower() in PROGS:
            toks.add(w)
    return {x.lower() for x in toks}


rows = []
for i, r in z.iterrows():
    acc = set(REF_TEST[i])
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
e.to_parquet("data/derived/triples_anchor_eval_test.parquet", index=False)
rng = np.random.default_rng(0)


def boot(f):
    us = e.user_id.unique()
    IX = {u: np.flatnonzero(e.user_id.values == u) for u in us}
    v = [f(e.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])]) for _ in range(2000)]
    return f"{f(e):.0%} [{np.nanpercentile(v, 2.5):.0%}, {np.nanpercentile(v, 97.5):.0%}]"


print(f"確かめ用の標本 60・人 {e.user_id.nunique()}・言葉が差の要素を指す対 {e.has_ref.sum()}")
for k, lab in [("wo", "言葉だけ"), ("df", "差だけ"), ("an", "突き合わせ(段 1・2・3)"), ("an2", "突き合わせ(広げた版、段 2b を足す)")]:
    print(f"  {lab}: 出力 {int(e[f'{k}_n'].sum())}・精度 {boot(lambda d, k=k: d[f'{k}_ok'].sum() / max(d[f'{k}_n'].sum(), 1))}・"
          f"再現率 {boot(lambda d, k=k: d[d.has_ref][f'{k}_hit'].mean())}・空振り {boot(lambda d, k=k: (d[~d.has_ref][f'{k}_n'] > 0).mean())}")

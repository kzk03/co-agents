"""却下のコマンドの対で、2 つ目の確かめ用標本(2026-12-14 深夜、A)。

なぜ
  主張 193 の確かめ用 60 件(人 43、指す対 32)は再現率の区間が [27, 60] と広い。開発用・確かめ用のどちらとも重ならない 60 件を足す。
標本と参照
  triples_judgment_sort.parquet の 485 から、開発用(seed 0)と確かめ用(seed 1)を除き seed 4 で 60 件(anchor_eval_test2_ids.tsv、人 42)。
  Claude が _rej3.txt(_dump_rej3.py)を読み、受け入れる要素(REF_TEST2)を方法の出力を見る前に書いた。基準は anchor_eval.py と同じ。
方法・指標は anchor_eval_test.py と同じ(凍結済みの段 1・2・3・2b)。確かめ用 2 標本を合わせた値も出す。
再現手順
  docker compose run --rm -T app python analyses/triples/judgment_sort.py   (前提)
  docker compose run --rm -T app python analyses/triples_spec/_dump_rej3.py
  docker compose run --rm -T app python analyses/triples_spec/anchor_eval_test2.py
"""
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
from prompt_corrections_lib import GENERIC, STOP, anchor, anchor2, anchor_code, name  # noqa: E402

REF_TEST2 = {
    0: [], 1: ["P:xcodebuild", "S:xcodebuild test", "T:TuistUnitTests", "F:xcodebuild -scheme", "P:swift", "S:swift build"], 2: [],
    3: ["T:us-east5", "F:uv --region"], 4: [], 5: [], 6: [], 7: ["T:docs/contributing/architecture.md"], 8: [], 9: [], 10: [],
    11: ["T:repos/moven0831/awesome-list-radar/pulls/24/comments", "S:gh pr"], 12: [], 13: [], 14: [], 15: [], 16: [], 17: [],
    18: ["T:$WT/docs/evidence", "T:$WT/docs/evidence/issue-28-headless-camera-frame.png"], 19: [],
    20: ["T:docs/reference/checks.md"], 21: [], 22: ["P:Obsidian.AppImage", "P:snap", "S:snap list"], 23: ["T:extract"], 24: [],
    25: ["S:curl admin:admin"], 26: ["T:/Users/marlin/agent-command-center/packages/ui/release/Merry-0.1.1-arm64.dmg"], 27: [],
    28: ["T:.claude/skills/agentstation/SKILL.md", "T:skills"], 29: [], 30: [], 31: [],
    32: ["T:src/abilities/MugiAbility.ts", "T:src/config/abilityParams.ts"], 33: [], 34: ["P:imi-memory", "S:imi-memory compress-patterns"],
    35: [], 36: ["T:compressed-token-test", "T:mint", "F:cargo --test"], 37: ["T:~/.claude/projects"], 38: [], 39: ["P:python3", "F:python3 -c"],
    40: [], 41: [], 42: ["T:/usr/local/bin", "T:~/go/bin"], 43: ["T:scripts/run_pr_preflight.py"], 44: [], 45: [], 46: [],
    47: ["T:.sc4sap/specs/ZMMR00140-20260606-ko.xlsx", "T:scripts/spec/build-spec.mjs"], 48: [], 49: [], 50: ["T:.gitignore"], 51: [],
    52: [], 53: ["T:.venv/bin/activate", "T:google-genai", "T:openai", "T:anthropic"], 54: [], 55: [], 56: [], 57: [], 58: [],
    59: ["T:graphbench-b", "T:graphbench-c"],
}
s = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
dev = s.sample(60, random_state=0)
rest = s.drop(dev.index)
test = rest.sample(60, random_state=1)
z = rest.drop(test.index).sample(60, random_state=4).reset_index(drop=True)
ids = pd.read_csv("data/derived/audit_samples/anchor_eval_test2_ids.tsv", sep="\t", index_col=0)
assert (ids.session_id.values == z.session_id.values).all()
for i, L in REF_TEST2.items():
    assert set(L) <= set(z.R[i]) | set(z.A[i]), (i, L)
REF_TEST = REF_TEST2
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
e.to_parquet("data/derived/triples_anchor_eval_test2.parquet", index=False)
rng = np.random.default_rng(0)


def boot(f):
    us = e.user_id.unique()
    IX = {u: np.flatnonzero(e.user_id.values == u) for u in us}
    v = [f(e.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])]) for _ in range(2000)]
    return f"{f(e):.0%} [{np.nanpercentile(v, 2.5):.0%}, {np.nanpercentile(v, 97.5):.0%}]"


both = pd.concat([pd.read_parquet("data/derived/triples_anchor_eval_test.parquet"), e], ignore_index=True)
for nm, d in [("確かめ用 2(60)", e), ("確かめ用 1 + 2(120)", both)]:
    e = d
    print(f"[{nm}] 人 {e.user_id.nunique()}・言葉が差の要素を指す対 {e.has_ref.sum()}")
    for k, lab in [("wo", "言葉だけ"), ("df", "差だけ"), ("an", "突き合わせ"), ("an2", "突き合わせ(広げた版)")]:
        print(f"  {lab}: 出力 {int(e[f'{k}_n'].sum())}・精度 {boot(lambda d, k=k: d[f'{k}_ok'].sum() / max(d[f'{k}_n'].sum(), 1))}・"
              f"再現率 {boot(lambda d, k=k: d[d.has_ref][f'{k}_hit'].mean())}・空振り {boot(lambda d, k=k: (d[~d.has_ref][f'{k}_n'] > 0).mean())}")

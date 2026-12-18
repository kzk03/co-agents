"""主張 193 の弱いところ(2): 参照は Claude 1 人が 1 回だけ付けた。同じ基準で付け直すと参照と結論はどれだけ動くか(2026-12-14、A)。

何をしたか
  確かめ用 340 対から 却下 30・中断 30 を seed 0 で選び(relabel60_ids.tsv、_dump_relabel.py)、前の参照と方法の出力を見ずに付け直した(下の NEW)。
  2 人目の注釈者ではなく、同じ注釈者の付け直し(時間をおいた再評定)。記憶は会話の要約で切れているが、同じモデルなので独立ではない。
比べたもの
  対の単位: 指す対か否かの一致・κ。要素の単位: 両方が指す対での Jaccard、前の参照の要素のうち付け直しにもある割合(とその逆)。
  結論: 前の参照・付け直しの参照・両方にある要素だけ(厳しい)・どちらかにある要素(甘い)で、突き合わせと差だけの精度・再現率。
再現: docker compose run --rm -T app python analyses/triples_spec/relabel_check.py"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples_spec")
from heldout import table  # noqa: E402

NEW = {
    0: ["S:git stash"], 2: ["T:$commit:packages/falcon/README.md", "T:/home/felt/PycharmProjects/s2morrow/profiles/26-02-11-20:59_falcon_verify-e2e_steps_4158622.pb.gz"],
    5: ["T:repos/moven0831/awesome-list-radar/pulls/24/comments"], 6: ["F:uv --submit"], 11: ["S:gh workflow"],
    12: ["T:app/src/main/graphql/pub/hackers/android/operations.graphql"], 13: ["T:custom_components/lock_code_manager/domain/services.py"],
    15: ["T:src/abilities/MugiAbility.ts", "T:src/config/abilityParams.ts"], 16: ["S:systemctl restart"], 17: ["T:~/Downloads"],
    22: ["T:us-east5"], 23: ["S:gh api"], 24: ["T:repos/garrytan/gstack/git/trees/main?recursive=1"],
    26: ["T:.venv/bin/activate", "T:google-genai", "T:anthropic", "T:openai"],
    29: ["P:xcodebuild", "S:xcodebuild test", "F:xcodebuild -scheme", "T:TuistUnitTests"],
    34: ["S:git remote"], 35: ["S:gh run", "F:gh --log-failed"], 37: ["T:.github/workflows/release-gate.yml", "T:fix/release-gate-workflow-patterns"],
    40: ["T:README.md"], 41: ["S:git worktree"], 42: ["T:docs", "T:.gitignore", "T:docs/ideation.md"], 44: ["F:git --stat"],
    49: ["F:git -m"], 50: ["T:stop"], 51: ["T:package.json"], 54: ["S:git commit"], 58: ["T:checks"],
}
t, s, x = table()
z = pd.concat([t[t.kind == "却下"].sample(30, random_state=0), t[t.kind == "中断"].sample(30, random_state=0)]).reset_index(drop=True)
ids = pd.read_csv("data/derived/audit_samples/relabel60_ids.tsv", sep="\t", index_col=0)
assert (ids.session_id.values == z.session_id.values).all()
for i, L in NEW.items():
    assert set(L) <= set(z.R[i]) | set(z.A[i]), (i, L)
z["new"] = [set(NEW.get(i, [])) for i in range(len(z))]
z["old"] = z.ref
a, b = z.old.map(bool), z.new.map(bool)
po = (a == b).mean(); pe = a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean())
print(f"60 対・人 {z.user_id.nunique()}。指す対: 前 {a.sum()}・付け直し {b.sum()}・両方 {(a & b).sum()}・前だけ {(a & ~b).sum()}・付け直しだけ {(~a & b).sum()}")
print(f"  対の一致 {po:.0%}・κ {(po - pe) / (1 - pe):.2f}")
both = z[a & b]
print(f"  両方が指す {len(both)} 対: Jaccard 平均 {np.mean([len(p & q) / len(p | q) for p, q in zip(both.old, both.new)]):.2f}・"
      f"重なる要素が 1 つ以上 {np.mean([bool(p & q) for p, q in zip(both.old, both.new)]):.0%}")
O, N = sum(map(len, z.old)), sum(map(len, z.new)); I = sum(len(p & q) for p, q in zip(z.old, z.new))
print(f"  要素: 前 {O}・付け直し {N}・共通 {I}(前のうち {I / O:.0%}、付け直しのうち {I / N:.0%})")
for i, r in z[(z.old != z.new)].iterrows():
    print(f"   {i} [{r.kind}] 前 {sorted(r.old)} / 付け直し {sorted(r.new)}")
z["and_"] = [p & q for p, q in zip(z.old, z.new)]; z["or_"] = [p | q for p, q in zip(z.old, z.new)]
us = z.user_id.unique(); IX = {u: np.flatnonzero(z.user_id.values == u) for u in us}
rng = np.random.default_rng(0); B = [z.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])] for _ in range(2000)]


def m(d, k, ref):
    p = sum(len(o & r) for o, r in zip(d[k], d[ref])) / max(sum(map(len, d[k])), 1)
    h = d[d[ref].map(bool)]
    return p, np.mean([bool(o & r) for o, r in zip(h[k], h[ref])]) if len(h) else np.nan


for ref, lab in [("old", "前の参照"), ("new", "付け直し"), ("and_", "両方にある要素"), ("or_", "どちらかにある要素")]:
    out = []
    for k, kl in [("an", "突き合わせ"), ("df", "差だけ")]:
        P, Rr = m(z, k, ref); v = np.array([m(bb, k, ref) for bb in B])
        out.append(f"{kl} {P:.0%} [{np.nanpercentile(v[:, 0], 2.5):.0%}, {np.nanpercentile(v[:, 0], 97.5):.0%}]・{Rr:.0%}")
    print(f"[{lab}] " + " / ".join(out))

"""段 4(種類の語 → 要素の種類、spec_lib.CAT / anchor4)を、凍結してから新しく読んだ標本で確かめる(2026-12-14 深夜、A)。

なぜ
  確かめ用 240 対で突き合わせの再現率は 46%。取りこぼしの多くは名前でなく種類で指す場面(document・CI・コミット)。
  6 つの既存標本で段 4 を足すと 再現 63/145 → 78/145、精度 74% → 70% だったが、語の表はその取りこぼしを見て作ったので甘い。
標本と参照
  却下 485 から既存 3 標本(seed 0・1・4)を除いて seed 6 で 60(anchor_eval_rej4_ids.tsv、人 46)、
  中断 668 から既存 3 標本(seed 2・3・5)を除いて seed 7 で 40(anchor_eval_int4_ids.tsv、人 28)。
  _fresh4.txt(_dump_fresh4.py)を読み、参照を方法の出力を見る前に書いた(spec_lib.py の md5 4c7064cc… の時点で凍結)。
指標: 精度(出力要素のうち参照に入る割合)・再現率(参照のある対で 1 つでも当たる割合)・空振り。人単位 bootstrap 2,000・seed 0。
再現手順
  docker compose run --rm -T app python analyses/triples_spec/_dump_fresh4.py
  docker compose run --rm -T app python analyses/triples_spec/anchor_eval_stage4.py
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
sys.path.insert(0, "analyses/triples_spec")
from prompt_corrections_lib import GENERIC, anchor, anchor_code  # noqa: E402
from spec_lib import anchor4  # noqa: E402

REF_R4 = {
    1: ["T:feat/home-featured-banner", "T:feat/home-improvements"], 2: ["T:repos/garrytan/gstack/git/trees/main?recursive=1"],
    3: ["T:test-integration", "T:test-integration-77"], 5: ["T:$commit:packages/falcon/README.md", "T:/home/felt/PycharmProjects/s2morrow/profiles/26-02-11-20:59_falcon_verify-e2e_steps_4158622.pb.gz"],
    6: ["T:repos/DrivetrainAi/meltano_taps"], 10: ["F:gh --repo", "T:hackers-pub/hackerspub"], 12: ["T:flake.nix", "S:git commit"],
    18: ["T:react-doctor@0.4.0", "T:react-doctor@latest"], 19: ["S:adb install"], 22: ["S:az account"], 23: ["T:~/Downloads"], 25: ["S:git tag"],
    32: ["T:HEAD..origin/chore/py-test-anys", "T:origin/chore/py-test-anys..HEAD"], 33: ["S:gh workflow"], 34: ["F:pkill -f"],
    38: ["T:app/src/main/graphql/pub/hackers/android/operations.graphql"], 43: ["T:/tmp/create-unirep.exp", "P:expect"],
    44: ["S:systemctl restart"], 47: ["T:.claude/skills/model-training-eval.skill"], 49: ["T:scripts/run_repo_hook.py"],
    55: ["P:gitnexus", "S:gitnexus serve"], 57: ["S:winget install", "S:scoop install"], 59: ["T:commit.gpgsign"],
}
REF_I4 = {
    0: ["F:git --since"], 3: ["T:src/knowledge/qmd-registry.md"], 4: ["S:bd create"], 5: ["T:.github/workflows/release.yml"],
    7: ["T:CLAUDE.md", "T:GEMINI.md"], 9: ["T:conductor.json"], 13: ["T:README.md"], 15: ["T:https://github.com/pingdotgg/t3code.git"],
    17: ["F:rm -rf", "T:.omc"], 25: ["T:fix/e2e-reload-zustand-guard", "T:main"], 31: ["S:git push"],
    36: ["T:custom_components/lock_code_manager/blueprints"], 37: ["S:cargo install"], 38: ["T:nix/pylon/services/readaloud.nix"],
}
s = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
dev = s.sample(60, random_state=0); rest = s.drop(dev.index); test = rest.sample(60, random_state=1); rest = rest.drop(test.index)
t2 = rest.sample(60, random_state=4); rest = rest.drop(t2.index)
zr = rest.sample(60, random_state=6).reset_index(drop=True)
x = pd.read_parquet("data/derived/interrupt_corrections.parquet"); x = x[x.has_C & ((x.R.map(len) + x.A.map(len)) > 0)]
o = x.sample(40, random_state=2); s2 = x.drop(o.index).sample(40, random_state=3); s3 = x.drop(o.index.union(s2.index)).sample(40, random_state=5)
zi = x.drop(o.index.union(s2.index).union(s3.index)).sample(40, random_state=7).reset_index(drop=True)
for z, f, REF in ((zr, "rej4", REF_R4), (zi, "int4", REF_I4)):
    ids = pd.read_csv(f"data/derived/audit_samples/anchor_eval_{f}_ids.tsv", sep="\t", index_col=0)
    assert (ids.session_id.values == z.session_id.values).all()
    for i, L in REF.items():
        assert set(L) <= set(z.R[i]) | set(z.A[i]), (f, i, L)
rows = []
for kind, z, REF in (("却下", zr, REF_R4), ("中断", zi, REF_I4)):
    for i, r in z.iterrows():
        acc = set(REF.get(i, []))
        R, A = set(r.R), set(r.A)
        an = {a[1:] for a in anchor(str(r.norm_reason), R, A)} | {a[1:] for a in anchor_code(r.norm_reason, R, A)}
        S = {"df": {v for v in R | A if not (v.startswith("P:") and v[2:] in GENERIC)}, "an": an, "a4": an | anchor4(r.norm_reason, R, A)}
        d = {"kind": kind, "user_id": r.user_id, "has_ref": bool(acc)}
        for k, X in S.items():
            d.update({f"{k}_n": len(X), f"{k}_ok": len(X & acc), f"{k}_hit": bool(X & acc)})
        rows.append(d)
E = pd.DataFrame(rows)
E.to_parquet("data/derived/triples_anchor_eval_stage4.parquet", index=False)
for nm, e in [("却下 60", E[E.kind == "却下"]), ("中断 40", E[E.kind == "中断"]), ("合わせて 100", E)]:
    rng = np.random.default_rng(0)
    us = e.user_id.unique()
    IX = {u: np.flatnonzero(e.user_id.values == u) for u in us}
    B = [e.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])] for _ in range(2000)]

    def ci(f):
        v = [f(b) for b in B]
        return f"{f(e):.0%} [{np.nanpercentile(v, 2.5):.0%}, {np.nanpercentile(v, 97.5):.0%}]"
    print(f"[{nm}] 人 {len(us)}・指す対 {int(e.has_ref.sum())}")
    for k, lab in [("df", "差だけ"), ("an", "突き合わせ(段 1〜3)"), ("a4", "+ 段 4")]:
        print(f"  {lab}: 出力 {int(e[f'{k}_n'].sum())}・精度 {ci(lambda d, k=k: d[f'{k}_ok'].sum() / max(d[f'{k}_n'].sum(), 1))}・"
              f"再現率 {ci(lambda d, k=k: d[d.has_ref][f'{k}_hit'].mean())}・空振り {ci(lambda d, k=k: (d[~d.has_ref][f'{k}_n'] > 0).mean())}")
    print(f"  段 4 の再現率の上乗せ {ci(lambda d: d[d.has_ref].a4_hit.mean() - d[d.has_ref].an_hit.mean())}・精度の差 "
          f"{ci(lambda d: d.a4_ok.sum() / max(d.a4_n.sum(), 1) - d.an_ok.sum() / max(d.an_n.sum(), 1))}")

"""主張 193 の弱いところ(3)の続き: 中断で条件 C(却下案と通った案に共通の要素)が無い対にも、突き合わせはそのまま使えるか(2026-12-14、A)。

なぜ
  中断の母数は C あり・差ありの 668(人 180)に絞っているが、C なしで差のある対が 1,432(人 268)ある(funnel.py)。
  C なしは「同じ目的で違うやり方」ではなく、話題が変わった対を多く含むはずで、そこで突き合わせが空振りを増やすなら母数を広げられない。
標本と参照
  C なし・差ありから seed 8 で 40 対(anchor_eval_noc_ids.tsv、_dump_noc.py)。参照は方法の出力を見る前に書いた(下の REF_NOC)。
  基準は確かめ用 340 対と同じ(言葉が名前か意味で指す差の要素)。
方法は凍結した段 1〜3(heldout.an_of)。指標・区間は主張 193 と同じ。
再現: docker compose run --rm -T app python analyses/triples_spec/_dump_noc.py → anchor_eval_noc.py"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
sys.path.insert(0, "analyses/triples_spec")
from heldout import an_of  # noqa: E402
from prompt_corrections_lib import GENERIC  # noqa: E402

REF_NOC = {
    1: ["S:git rebase"], 8: ["T:/Users/ta93abe/Developer/github.com/ta93abe/dbt-jobs/action.yml",
                             "T:/Users/ta93abe/Developer/github.com/ta93abe/dbt-jobs/actions/setup/action.yml"],
    10: ["T:pull/1227/head:pr-1227"], 12: ["T:src/routes/admin/pages/{new,Q}"], 18: ["T:~/Desktop"], 22: ["T:tasks/todo.md"],
    23: ["S:uvx crap4py", "P:uvx", "S:git push"], 24: ["T:workflows/discuss-phase.md", "T:workflows/execute-phase.md", "T:workflows/verify-work.md"],
    26: ["T:/home/davide/ws_plotjuggler/src/pj_ros_bridge/pj_bridge_ros2-humble-x86_64.AppImage"], 27: ["F:uv --timeout"],
    28: ["T:http://192.168.133.114:5001/api/v0/version", "T:http://192.168.133.114:5432"], 29: ["P:ios-team-id.sh"], 32: ["T:root@pylon"],
    34: ["T:/Users/blittle/dev/pressy/packages/@pressy/paypal", "T:/Users/blittle/dev/pressy/packages/@pressy/stripe", "F:rm -rf"],
    37: ["S:git commit"], 38: ["T:/Users/moonshot/dev/working/kimi/kimi-cli/.github", "S:git push"],
}
x = pd.read_parquet("data/derived/interrupt_corrections.parquet")
z = x[~x.has_C & ((x.R.map(len) + x.A.map(len)) > 0)].sample(40, random_state=8).reset_index(drop=True)
ids = pd.read_csv("data/derived/audit_samples/anchor_eval_noc_ids.tsv", sep="\t", index_col=0)
assert (ids.session_id.values == z.session_id.values).all()
for i, L in REF_NOC.items():
    assert set(L) <= set(z.R[i]) | set(z.A[i]), (i, L)
rows = []
for i, r in z.iterrows():
    R, A, acc = set(r.R), set(r.A), set(REF_NOC.get(i, []))
    S = {"df": {v for v in R | A if not (v.startswith("P:") and v[2:] in GENERIC)}, "an": an_of(r.norm_reason, R, A)}
    d = {"user_id": r.user_id, "has_ref": bool(acc)}
    for k, X in S.items():
        d.update({f"{k}_n": len(X), f"{k}_ok": len(X & acc), f"{k}_hit": bool(X & acc)})
    if S["an"]:
        print(f"  {i}: 出力 {sorted(S['an'])} / 参照 {sorted(acc)}")
    rows.append(d)
E = pd.DataFrame(rows)
E.to_parquet("data/derived/triples_anchor_eval_noc.parquet", index=False)
us = E.user_id.unique(); IX = {u: np.flatnonzero(E.user_id.values == u) for u in us}
rng = np.random.default_rng(0); B = [E.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])] for _ in range(2000)]


def ci(f):
    v = [f(b) for b in B]
    return f"{f(E):.0%} [{np.nanpercentile(v, 2.5):.0%}, {np.nanpercentile(v, 97.5):.0%}]"


print(f"[中断・C なし 40] 人 {len(us)}・指す対 {int(E.has_ref.sum())}")
for k, lab in [("df", "差だけ"), ("an", "突き合わせ")]:
    print(f"  {lab}: 出力 {int(E[k + '_n'].sum())}・精度 {ci(lambda d, k=k: d[k + '_ok'].sum() / max(d[k + '_n'].sum(), 1))}・"
          f"再現率 {ci(lambda d, k=k: d[d.has_ref][k + '_hit'].mean())}・空振り {ci(lambda d, k=k: (d[~d.has_ref][k + '_n'] > 0).mean())}")

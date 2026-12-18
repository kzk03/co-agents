"""通った案が無い却下の対に、旧の側だけで突き合わせを当てて使えるか(2026-12-14 朝、A)。

なぜ
  却下(編集以外)で理由文がある 1,517 のうち、通った案があるのは 697 で、主張 193 の母数 485 はそこからさらに差のある対。
  通った案が無い対(人がやめさせた・確認してから通した)にも理由文はあり、却下案の要素(旧)と言葉を突き合わせれば判断の対象が取れるかもしれない。
  ただし差が無いので、旧の要素が全部候補になり、言葉が却下案の別の部分を言うだけの空振りが増えるおそれがある。
母数
  triples.parquet の kind = command・重複除く・理由文あり・has_acc なし、セッションのコピーを 1 つに。
  却下案のコマンドが空(Bash 以外の道具)を除き 494(人 155)。R = 却下案の要素(汎用のプログラムを除く、els)、A は空。
標本と参照
  seed 9 で 60 を引いたが、22 は却下案が空だったので除き(母数を作り直す前)、有効な 38 に、残りから seed 10 で 20 を足した 58。
  _dump_noacc.py・_dump_noacc2.py で書き出し、参照(下の REF9・REFE)は方法の出力を見る前に書いた。基準は主張 193 と同じ。
方法は凍結した段 1〜3(heldout.an_of、A = 空)。比べる相手は「旧の要素を全部」(差だけに当たる)。
再現: docker compose run --rm -T app python analyses/triples_spec/_dump_noacc.py → _dump_noacc2.py → anchor_eval_noacc.py"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples_spec")
from heldout import an_of  # noqa: E402

REF9 = {10: ["S:docker compose", "T:down"], 12: ["S:python pytest"], 17: ["S:git stash", "S:nx lint"], 24: ["F:gh --web"],
        26: ["S:git restore", "S:git checkout", "T:.gitignore"], 31: ["F:claude -p"], 34: ["S:git push"], 36: ["S:git commit"],
        37: ["T:lib.agent"], 42: ["T:./e2e/...", "F:REDACTED -tags"], 50: ["F:git -A", "S:git commit"],
        54: ["T:.specify/memory/constitution.md", "S:git commit"], 56: ["S:bunx skills"]}
REFE = {4: ["T:runs/preflight"], 6: ["S:npm create"], 14: ["S:supabase db", "T:query"], 15: ["S:apt-get install"],
        16: ["S:gh auth", "T:login"], 18: ["S:gtimeout pnpm", "T:start"]}
p = pd.read_parquet("data/derived/triples_noacc_pool.parquet")
z9 = p.sample(60, random_state=9).reset_index(drop=True)
q = p[p.rej_cmd.notna()]
ex = q[~q.tool_call_id.isin(z9.tool_call_id)].sample(20, random_state=10).reset_index(drop=True)
z = pd.concat([z9[z9.rej_cmd.notna()].assign(ref=lambda d: [set(REF9.get(i, [])) for i in d.index]),
               ex.assign(ref=[set(REFE.get(i, [])) for i in ex.index])], ignore_index=True)
assert len(z) == 58
for r in z.itertuples():
    assert r.ref <= set(r.R), (r.ref, r.R)
z[["session_id", "tool_call_id", "user_id", "label_k3"]].to_csv("data/derived/audit_samples/anchor_eval_noacc_ids.tsv", sep="\t")
rows = []
for i, r in z.iterrows():
    df, an = set(r.R) - {"P:nan"}, an_of(r.norm_reason, set(r.R), set())
    d = {"user_id": r.user_id, "label": r.label_k3, "has_ref": bool(r.ref)}
    for k, X in (("df", df), ("an", an)):
        d.update({f"{k}_n": len(X), f"{k}_ok": len(X & r.ref), f"{k}_hit": bool(X & r.ref)})
    if an:
        print(f"  {i}: 出力 {sorted(an)} / 参照 {sorted(r.ref)}")
    rows.append(d)
E = pd.DataFrame(rows)
E.to_parquet("data/derived/triples_anchor_eval_noacc.parquet", index=False)
us = E.user_id.unique(); IX = {u: np.flatnonzero(E.user_id.values == u) for u in us}
rng = np.random.default_rng(0); B = [E.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])] for _ in range(2000)]


def ci(f):
    v = [f(b) for b in B]
    return f"{f(E):.0%} [{np.nanpercentile(v, 2.5):.0%}, {np.nanpercentile(v, 97.5):.0%}]"


print(f"[却下・通った案なし 58] 人 {len(us)}・指す対 {int(E.has_ref.sum())}・ラベル {E.label.value_counts().to_dict()}")
for k, lab in [("df", "旧を全部"), ("an", "突き合わせ")]:
    print(f"  {lab}: 出力 {int(E[k + '_n'].sum())}・精度 {ci(lambda d, k=k: d[k + '_ok'].sum() / max(d[k + '_n'].sum(), 1))}・"
          f"再現率 {ci(lambda d, k=k: d[d.has_ref][k + '_hit'].mean())}・空振り {ci(lambda d, k=k: (d[~d.has_ref][k + '_n'] > 0).mean())}")
full = q.copy(); full["an"] = [an_of(r.norm_reason, set(r.R), set()) for r in full.itertuples()]
print(f"  母数 494 に当てると出した対 {full.an.map(bool).sum()}(人 {full[full.an.map(bool)].user_id.nunique()})・要素 {full.an.map(len).sum()}")

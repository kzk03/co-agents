"""言語ごとの、言葉が差を指す割合と突き合わせの再現率(2026-12-14 深夜、A)。

なぜ
  anchor_final.py で、理由文が CJK(日中韓)の対は当たる割合が 16.7%(英語ほか 28.4%)だった。原因が
  「CJK の言葉はそもそも差の要素を指さない」のか「指しているのに名前の照合で取りこぼす」のかを、参照のある標本で分ける。
データ
  参照を書いた 8 標本(開発用 60 を含む 400 対): 却下 開発用・確かめ用 1・2・4、中断 1〜4。言語は理由文に CJK の文字があれば CJK。
指標
  指す割合 = 参照が 1 つ以上ある対の割合。再現率 = 参照のある対で突き合わせ(段 1〜3)が 1 つでも当たる割合。人単位 bootstrap 2,000・seed 0。
再現
  docker compose run --rm -T app python analyses/triples_spec/lang_recall.py
"""
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
sys.path.insert(0, "analyses/triples_spec")
from prompt_corrections_lib import anchor, anchor_code  # noqa: E402
from spec_lib import load_ref  # noqa: E402

s = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
dev = s.sample(60, random_state=0); rest = s.drop(dev.index); test = rest.sample(60, random_state=1); rest = rest.drop(test.index)
t2 = rest.sample(60, random_state=4); rest = rest.drop(t2.index); r4 = rest.sample(60, random_state=6)
x = pd.read_parquet("data/derived/interrupt_corrections.parquet"); x = x[x.has_C & ((x.R.map(len) + x.A.map(len)) > 0)]
o = x.sample(40, random_state=2); s2 = x.drop(o.index).sample(40, random_state=3); s3 = x.drop(o.index.union(s2.index)).sample(40, random_state=5)
i4 = x.drop(o.index.union(s2.index).union(s3.index)).sample(40, random_state=7)
SS = [(dev, "analyses/triples/anchor_eval.py", "REF"), (test, "analyses/triples/anchor_eval_test.py", "REF_TEST"),
      (t2, "analyses/triples_spec/anchor_eval_test2.py", "REF_TEST2"), (r4, "analyses/triples_spec/anchor_eval_stage4.py", "REF_R4"),
      (o, "analyses/triples/anchor_eval_interrupt.py", "REF_INT"), (s2, "analyses/triples_spec/anchor_eval_interrupt2.py", "REF_INT2"),
      (s3, "analyses/triples_spec/anchor_eval_interrupt3.py", "REF_INT3"), (i4, "analyses/triples_spec/anchor_eval_stage4.py", "REF_I4")]
CJK = re.compile(r"[぀-ヿ㐀-鿿가-힯]")
rows = []
for z, f, var in SS:
    z = z.reset_index(drop=True)
    ref = load_ref(f, var)
    for i, r in z.iterrows():
        acc = set(ref.get(i, []))
        an = {a[1:] for a in anchor(str(r.norm_reason), set(r.R), set(r.A))} | {a[1:] for a in anchor_code(r.norm_reason, set(r.R), set(r.A))}
        rows.append({"user_id": r.user_id, "cjk": bool(CJK.search(str(r.norm_reason))), "has_ref": bool(acc), "hit": bool(an & acc), "any": bool(an)})
e = pd.DataFrame(rows)
rng = np.random.default_rng(0)
us = e.user_id.unique()
IX = {u: np.flatnonzero(e.user_id.values == u) for u in us}
B = [e.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])] for _ in range(2000)]


def ci(f):
    v = [f(b) for b in B]
    return f"{f(e)*100:+.0f}pt [{np.nanpercentile(v, 2.5)*100:+.0f}, {np.nanpercentile(v, 97.5)*100:+.0f}]"


for c, lab in [(True, "CJK"), (False, "英語ほか")]:
    d = e[e.cjk == c]
    print(f"{lab}: 対 {len(d)}・人 {d.user_id.nunique()}・指す {d.has_ref.mean():.0%}({d.has_ref.sum()})・"
          f"再現率 {d[d.has_ref].hit.mean():.0%}({d[d.has_ref].hit.sum()}/{d.has_ref.sum()})・何か出す {d['any'].mean():.0%}")
print("指す割合の差(CJK − 英語ほか)", ci(lambda b: b[b.cjk].has_ref.mean() - b[~b.cjk].has_ref.mean()))
print("再現率の差(CJK − 英語ほか)", ci(lambda b: b[b.cjk & b.has_ref].hit.mean() - b[~b.cjk & b.has_ref].hit.mean()))

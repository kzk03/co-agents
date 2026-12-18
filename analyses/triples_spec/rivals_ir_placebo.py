"""VSM 1 位(τ 0.02)と突き合わせに、同じ偽の対照(同じ場面の別の人の言葉、50 回・seed 0)をかける(2026-12-14、A)。
再現: docker compose run --rm -T app python analyses/triples_spec/rivals_ir_placebo.py(rivals_ir.py を読み込む)"""
import sys

import numpy as np

sys.path.insert(0, "analyses/triples_spec")
import rivals_ir as R  # noqa: E402
from rivals_lib import an_of, el_text, toks  # noqa: E402

t = R.t
rng = np.random.default_rng(0)
acc = {"vsm": [0, 0, 0], "an": [0, 0, 0]}  # 出力・当たり・出す対
NS = 50
for _ in range(NS):
    for kind in ("却下", "中断"):
        idx = np.flatnonzero(t.kind.values == kind)
        for i in idx:
            j = i
            while t.user_id.values[j] == t.user_id.values[i]:
                j = rng.choice(idx)
            txt, D, ref = t.norm_reason.values[j], sorted(t.df.values[i]), t.ref.values[i]
            o = an_of(txt, t.R.values[i], t.A.values[i])
            acc["an"][0] += len(o); acc["an"][1] += len(o & ref); acc["an"][2] += bool(o)
            if D:
                sc = (R.vec.transform([el_text(v) for v in D]) @ R.vec.transform([" ".join(toks(txt))]).T).toarray().ravel()
                if sc.max() >= 0.02:
                    v = D[int(sc.argmax())]
                    acc["vsm"][0] += 1; acc["vsm"][1] += v in ref; acc["vsm"][2] += 1
real = {"an": (124, 92), "vsm": (125, sum(len(o & r) for o, r in zip(R.sel_top(R.St, 0.02), t.ref)))}
for k, (n, ok, m) in acc.items():
    print(f"{k}: 偽 出力 {n / NS:.1f}・当たり {ok / NS:.1f}・出す対 {m / NS / len(t):.0%} / 本物 出力 {real[k][0]}・当たり {real[k][1]}")

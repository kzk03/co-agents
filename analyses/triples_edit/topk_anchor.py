"""1 対あたりの当たりを上位 K 個に絞ると精度が上がるか(2026-12-14 深夜、B)。

なぜ
  主張 196 の評価で、差の大きい対(eval の 54 番)では部分一致で当たる要素が多く、精度を下げていた。
  1 対あたりの当たりを決まった順で上位 K 個に絞る規則を、評価を見る前に決めて(凍結)、参照つきの 2 標本で比べる。
規則(凍結、ここから変えない)
  順: 段 1(名前そのもの)を先、段 2 を後。同じ段の中では名前の長い順(長いほど偶然に出にくい)。K = 1・2・3。
  「却下の編集 60」は 54 番を見てこの案を思いついた標本なので参考。「中断の編集 40」を主に見る。
  精度 = 当たった要素のうち参照に入る割合、再現率 = 参照のある対のうち参照に入る要素が 1 つでも当たった割合。
再現手順
  docker compose run --rm -T app python analyses/triples_edit/topk_anchor.py
"""
import sys

import pandas as pd

sys.path.insert(0, "analyses/triples_edit")
from edit_anchor import match  # noqa: E402


def load(modpath):
    ns = {}
    exec(open(modpath).read().split("rows = []")[0], ns)
    return ns["REF"], ns["z"]


for lab, path in [("中断の編集 40(主)", "analyses/triples_edit/interrupt_edits_eval.py"), ("却下の編集 60(参考)", "analyses/triples_edit/edit_anchor_eval.py")]:
    REF, z = load(path)
    out = []
    for i, r in z.iterrows():
        m = match(r.reason, list(r.removed), list(r.added))
        cand = []
        for k in (1, 2):
            for _, v in m.get(k, []):
                if v not in [c for _, c in cand]:
                    cand.append((k, v))
        cand.sort(key=lambda kv: (kv[0], -len(kv[1])))
        acc = set(REF[i])
        row = {"has_ref": bool(acc)}
        for K in (1, 2, 3, 99):
            s = {v for _, v in cand[:K]}
            row[f"n{K}"], row[f"ok{K}"], row[f"hit{K}"] = len(s), len(s & acc), bool(s & acc)
        out.append(row)
    e = pd.DataFrame(out)
    print(lab)
    for K in (99, 3, 2, 1):
        p = e[f"ok{K}"].sum() / max(e[f"n{K}"].sum(), 1)
        print(f"  K={'全部' if K == 99 else K}: 当たった要素 {e[f'n{K}'].sum()}・精度 {p:.0%}・再現率 {e[e.has_ref][f'hit{K}'].mean():.0%}・空振り(参照なしの対で当たり) {((e[f'n{K}'] > 0) & ~e.has_ref).sum()}")

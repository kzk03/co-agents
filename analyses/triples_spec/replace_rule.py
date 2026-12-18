"""置き換えから旧の「避けたい」を推す規則(2026-12-14 深夜、A)。

規則(凍結: 2026-12-14 03:40 頃、polarity_check.py の標本を読む前)
  対の中で、新の側の要素 a が言葉に当たる(anchor2 + コード片)とき、旧の側で a と同じ種類(P/S/F/T の頭文字)の要素はすべて X(避けたい)。
  それ以外の旧要素は N。新の側の当たった要素は W、当たらない新要素は N。
  比べる相手: 側だけ(旧はすべて X)・突き合わせの当たりだけ(旧の当たりを X)。
再現
  docker compose run --rm -T app python analyses/triples_spec/replace_rule.py   (開発用の 3 標本での値)
"""
import sys

sys.path.insert(0, "analyses/triples_spec")
from spec_lib import anchor_code, matched  # noqa: E402


def anchored(txt, R, A):
    out = {v for v in set(R) | set(A) if matched(txt, v)}
    return out | {a[1:] for a in anchor_code(txt, R, A)}


def old_direction(txt, R, A):
    """旧要素ごとに X / N を返す。"""
    an = anchored(txt, R, A)
    kinds = {a[0] for a in an if a in set(A)}
    return {v: ("X" if v[0] in kinds else "N") for v in R}


if __name__ == "__main__":
    import pandas as pd

    from polarity_ref import lab
    from spec_lib import samples
    it = pd.read_csv("analyses/triples_spec/_pol_items.tsv", sep="\t", header=None, names=["s", "i", "side", "v", "txt"], quoting=3)
    S = samples()
    it["ref"] = [lab(k) for k in range(len(it))]
    o = it[it.side == "旧"].copy()
    o["rule"] = [old_direction(S[s][0].loc[i, "norm_reason"], S[s][0].loc[i, "R"], S[s][0].loc[i, "A"])[v] for s, i, v in zip(o.s, o.i, o.v)]
    o["hit"] = [bool(matched(S[s][0].loc[i, "norm_reason"], v)) for s, i, v in zip(o.s, o.i, o.v)]
    o["refX"] = o.ref == "X"
    for nm, pred in [("側だけ", pd.Series(True, index=o.index)), ("当たりだけ", o.hit), ("置き換え", o.rule == "X"), ("当たり or 置き換え", o.hit | (o.rule == "X"))]:
        tp = (pred & o.refX).sum()
        print(f"{nm}: X と言う {int(pred.sum())}・精度 {tp/max(pred.sum(),1):.0%}・再現 {tp/o.refX.sum():.0%}")
    print(o.refX.sum(), len(o))

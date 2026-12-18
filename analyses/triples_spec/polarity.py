"""突き合わせで取れた要素に「向き」(避けたい X / 求める W / どちらでもない N)を付ける段(2026-12-14 深夜、A)。

なぜ
  主張 197: 突き合わせで旧の側に当たった要素の多くは、人が避けたいものでなく話題にしているだけだった。
  「旧 = 避けたい・新 = 求める」とみなす(側だけ)では判断の向きを誤る。
規則(言葉の中で要素の名前が当たった節だけを見る。節 = . ! ? ; 改行 。 ! ? で区切る)
  1. 当たった語より前に否定の手がかり(no・not・don't・never・stop・avoid・without・instead of・rather than・ignore・
     不用・やめ・ではなく・じゃなく・아니 …)があれば X。ただし手がかりが要素の名前の一部(no-verify の no)なら数えない
  2. 節に求める手がかり(use・run・please・should・need・let's・add・create・try・instead(語の後)・just・activate …)があれば W
  3. どちらも無ければ N。名前が当たらない要素は N
  比べる相手: 側だけ(旧 → X・新 → W)
評価
  参照は polarity_ref.py(3 標本の参照要素 210、規則を書く前に付けた)。規則はこの 210 を読んだ後に書いたので、
  ここでの数は開発用の値。確かめは polarity_check.py(規則を凍結してから新しく読む要素)で行う。
再現
  docker compose run --rm -T app python analyses/triples_spec/polarity.py
"""
import re
import sys

sys.path.insert(0, "analyses/triples_spec")
from spec_lib import matched  # noqa: E402

NEG = re.compile(r"(?<![\w-])(no|not|don'?t|do not|never|stop|avoid|without|instead of|rather than|ignore|shouldn'?t|"
                 r"不用|不要|やめ|ではなく|じゃなく|しないで|아니)(?![\w-])|(不用|不要|やめ|ではなく|じゃなく|しないで|아니)")
POS = re.compile(r"(?<![\w-])(use|run|please|should|need|let'?s|lets|add|create|try|just|activate|archive|check|push|"
                 r"go|make|always|first)(?![\w-])|(使って|して|하자|用)")
SPLIT = re.compile(r"[.!?;\n。!?]+(?:\s|$)|[。!?\n]")


def polarity(txt, v):
    t = str(txt).lower()
    ws = matched(txt, v)
    if not ws:
        return "N"
    vname = v[2:].lower()
    best = "N"
    for cl in SPLIT.split(t):
        if not cl:
            continue
        for w in ws:
            m = re.search(r"(?<![\w.-])" + re.escape(w) + r"(?![\w-])", cl)
            if not m:
                continue
            before = cl[:m.start()]
            negs = [g for g in NEG.finditer(before) if g.group(0).strip() not in vname]
            if negs:
                return "X"
            if POS.search(cl) or re.search(r"(?<![\w-])instead(?![\w-])", cl[m.end():]):
                best = "W"
    return best


def side_only(side):
    return "X" if side == "旧" else "W"


if __name__ == "__main__":
    import pandas as pd

    from polarity_ref import lab
    it = pd.read_csv("analyses/triples_spec/_pol_items.tsv", sep="\t", header=None, names=["s", "i", "side", "v", "txt"], quoting=3)
    from spec_lib import samples
    S = samples()
    it["full"] = [S[s][0].loc[i, "norm_reason"] for s, i in zip(it.s, it.i)]
    it["ref"] = [lab(k) for k in range(len(it))]
    it["hit"] = [bool(matched(t, v)) for t, v in zip(it.full, it.v)]
    it["rule"] = [polarity(t, v) for t, v in zip(it.full, it.v)]
    it["side_only"] = it.side.map(side_only)
    for nm, d in [("全 210", it), ("名前が当たった要素", it[it.hit])]:
        print(f"[{nm}] n={len(d)} 参照 X {int((d.ref=='X').sum())}・W {int((d.ref=='W').sum())}・N {int((d.ref=='N').sum())}")
        for m in ["side_only", "rule"]:
            acc = (d[m] == d.ref).mean()
            px = ((d[m] == "X") & (d.ref == "X")).sum() / max((d[m] == "X").sum(), 1)
            rx = ((d[m] == "X") & (d.ref == "X")).sum() / max((d.ref == "X").sum(), 1)
            pw = ((d[m] == "W") & (d.ref == "W")).sum() / max((d[m] == "W").sum(), 1)
            rw = ((d[m] == "W") & (d.ref == "W")).sum() / max((d.ref == "W").sum(), 1)
            print(f"   {m}: 一致 {acc:.0%}・X 精度 {px:.0%} 再現 {rx:.0%}・W 精度 {pw:.0%} 再現 {rw:.0%}")
    print(pd.crosstab(it[it.hit].ref, it[it.hit].rule))
    bad = it[it.hit & (it.rule != it.ref)]
    for r in bad.itertuples():
        print(f"  {r.Index} {r.side} {r.v[:40]} ref={r.ref} rule={r.rule} | {' '.join(str(r.full).split())[:120]}")

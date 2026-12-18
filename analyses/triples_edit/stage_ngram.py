"""段 2e: _ でつないだ識別子の一部(連続する部分)を言う形を拾う(2026-12-14 夜、B)。

なぜ
  主張 199 の取りこぼしを読んで、「tick_size不是0.1c吗」→ I:tick_size_float・self._get_tick_size のように、
  人が識別子の連続する一部を _ でつないだまま言う形を見つけた。段 2 は _ でも切るので tick と size にしかならず、tick_size という形が作られない。
定義
  識別子を . / : @ = で切った各部分を、さらに _ と - で切り、連続する 2 語以上をつないだ形(_ でつなぐ・- でつなぐ・空白でつなぐ)を作る。
  各語は 2 文字以上、全体で 6 文字以上、よくある語(edit_anchor.STOP)だけからなる形は除く。その形が言葉に語として出れば当たり。
  段 1・2 で当たらなかった要素にだけ当てる。
確かめ
  参照を先に書いた 2 標本(edit_anchor_eval の却下の編集 60、interrupt_edits_eval の中断の編集 40)で、段 1・2 と 段 1・2 + 2e を比べる。
  この段は主張 199 の取りこぼし 20 件(この 2 標本とは別のセッション)を読んで作ったので、2 標本は作った標本の外。
再現手順
  docker compose run --rm -T app python analyses/triples_edit/stage_ngram.py
"""
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples_edit")
from edit_anchor import STOP, match  # noqa: E402


def ngrams(v):
    raw = v[2:].strip().rstrip("/").lower()
    out = set()
    for seg in re.split(r"[./=:@]+", raw):
        ws = [w for w in re.split(r"[_-]+", seg) if w]
        for i in range(len(ws)):
            for j in range(i + 2, len(ws) + 1):
                part = ws[i:j]
                if all(w in STOP for w in part) or any(len(w) < 2 for w in part):
                    continue
                for sep in ("_", "-", " "):
                    g = sep.join(part)
                    if len(g) >= 6 and g != raw:
                        out.add(g)
    return out


def stage2e(txt, R, A, already):
    t = str(txt or "").lower()
    hit = set()
    for v in list(R) + list(A):
        if v in already:
            continue
        if any(re.search(r"(?<![\w.-])" + re.escape(g) + r"(?![\w-])", t) for g in ngrams(v)):
            hit.add(v)
    return hit


assert "tick_size" in ngrams("I:self._get_tick_size")


def load(modpath):
    src = open(modpath).read()
    ns = {}
    exec(src.split("rows = []")[0], ns)   # REF と z(標本)だけを読む。方法は流さない
    return ns["REF"], ns["z"]


res = []
for lab, path in [("却下の編集 60", "analyses/triples_edit/edit_anchor_eval.py"), ("中断の編集 40", "analyses/triples_edit/interrupt_edits_eval.py")]:
    REF, z = load(path)
    for i, r in z.iterrows():
        R, A = list(r.removed), list(r.added)
        an = {v for k, L in match(r.reason, R, A).items() if k <= 2 for _, v in L}
        e2 = stage2e(r.reason, R, A, an)
        acc = set(REF[i])
        res.append({"標本": lab, "user_id": r.user_id, "has_ref": bool(acc), "an_n": len(an), "an_ok": len(an & acc), "an_hit": bool(an & acc),
                    "ae_n": len(an | e2), "ae_ok": len((an | e2) & acc), "ae_hit": bool((an | e2) & acc), "new": sorted(e2), "new_ok": sorted(e2 & acc)})
e = pd.DataFrame(res)
for lab, g in e.groupby("標本"):
    print(f"{lab}: 段 2e で足された要素 {sum(len(x) for x in g.new)}(参照に入る {sum(len(x) for x in g.new_ok)})")
    for k, nm in [("an", "段 1・2"), ("ae", "段 1・2 + 2e")]:
        p = g[f"{k}_ok"].sum() / max(g[f"{k}_n"].sum(), 1)
        rc = g[g.has_ref][f"{k}_hit"].mean()
        print(f"  {nm}: 精度 {p:.0%}・再現率 {rc:.0%}")
    for x in g[g.new.map(len) > 0].itertuples():
        print("   足された:", x.new[:4], "参照に入る:", x.new_ok[:4])

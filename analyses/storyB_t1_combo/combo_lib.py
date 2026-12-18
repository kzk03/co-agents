"""T1-2 の組み合わせ方(2026-12-15、トラック 1)。T1-1 の取りこぼしの型から作った。
  段 F(名前の形のゆれ): 突き合わせ(an_of)が拾わなかった要素について、要素の名前の部分(name_parts)と言葉の語を、
    語尾をそろえて(-ing・-ed・-es・-s を外す)比べる / 5 文字以上なら 1 文字違いまで許す / 4 文字以上の前方一致を許す。どれを入れるかは開発用 60 対で決める。
  組み合わせ: C1 = 突き合わせ ∪ 段 F。C2 = C1 が何も出さない対だけ LLM。C3 = 突き合わせが何も出さない対だけ LLM。"""
import re
import sys
sys.path.insert(0, "analyses/triples")
sys.path.insert(0, "analyses/triples_spec")
from prompt_corrections_lib import GENERIC, STOP, name, name_parts  # noqa: E402


def stem(w):
    for suf in ("ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            return w[: -len(suf)]
    return w


def ed1(a, b):
    if abs(len(a) - len(b)) > 1 or a == b:
        return a == b
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    if len(a) > len(b):
        a, b = b, a
    return any(a == b[:i] + b[i + 1:] for i in range(len(b)))


def words_of(txt):
    return {w for w in re.findall(r"[a-z0-9][a-z0-9_.-]*", str(txt).lower()) for w in re.split(r"[_.-]+", w) if len(w) >= 3} - STOP


def fuzzy(txt, D, already, opt):
    W = words_of(txt); Ws = {stem(w) for w in W}
    out = set()
    for v in D:
        if v in already or (v.startswith("P:") and v[2:] in GENERIC):
            continue
        P = {p for p in name_parts(v) | {name(v)} if len(p) >= 3} - STOP
        hit = False
        if "stem" in opt and {stem(p) for p in P} & Ws:
            hit = True
        if not hit and "ed1" in opt and any(ed1(p, w) for p in P if len(p) >= 5 for w in W if len(w) >= 5):
            hit = True
        if not hit and "prefix" in opt and any((p.startswith(w) or w.startswith(p)) for p in P if len(p) >= 4 for w in W if len(w) >= 4):
            hit = True
        if hit:
            out.add(v)
    return out

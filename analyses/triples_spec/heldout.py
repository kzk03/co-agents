"""確かめ用 6 標本 340 対(主張 193 の評価、開発用 60 は除く)を 1 つの表にまとめる(2026-12-14、A)。
列: kind(却下/中断)・sample・pos(標本内の位置 = 参照の鍵)・user_id・session_id・norm_reason・R・A・ref(参照の要素の集合)・
    df(差だけ = 一般的な道具を除く R∪A)・an(突き合わせ 段 1〜3)。参照は各 anchor_eval*.py の REF 辞書を ast で読む。"""
import sys

import pandas as pd

sys.path.insert(0, "analyses/triples")
sys.path.insert(0, "analyses/triples_spec")
from prompt_corrections_lib import GENERIC, anchor, anchor_code  # noqa: E402
from spec_lib import load_ref  # noqa: E402


def frames():
    s = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
    dev = s.sample(60, random_state=0); rest = s.drop(dev.index)
    t1 = rest.sample(60, random_state=1); rest = rest.drop(t1.index)
    t2 = rest.sample(60, random_state=4); rest = rest.drop(t2.index)
    t4 = rest.sample(60, random_state=6)
    x = pd.read_parquet("data/derived/interrupt_corrections.parquet")
    x = x[x.has_C & ((x.R.map(len) + x.A.map(len)) > 0)]
    i1 = x.sample(40, random_state=2); r = x.drop(i1.index)
    i2 = r.sample(40, random_state=3); r = r.drop(i2.index)
    i3 = r.sample(40, random_state=5); r = r.drop(i3.index)
    i4 = r.sample(40, random_state=7)
    T, S = "analyses/triples/", "analyses/triples_spec/"
    return [("却下", "rej1", t1, load_ref(T + "anchor_eval_test.py", "REF_TEST")),
            ("却下", "rej2", t2, load_ref(S + "anchor_eval_test2.py", "REF_TEST2")),
            ("却下", "rej4", t4, load_ref(S + "anchor_eval_stage4.py", "REF_R4")),
            ("中断", "int1", i1, load_ref(T + "anchor_eval_interrupt.py", "REF_INT")),
            ("中断", "int2", i2, load_ref(S + "anchor_eval_interrupt2.py", "REF_INT2")),
            ("中断", "int3", i3, load_ref(S + "anchor_eval_interrupt3.py", "REF_INT3")),
            ("中断", "int4", i4, load_ref(S + "anchor_eval_stage4.py", "REF_I4"))], s, x


def an_of(txt, R, A):
    return {a[1:] for a in anchor(str(txt), set(R), set(A))} | {a[1:] for a in anchor_code(txt, set(R), set(A))}


def table():
    F, s, x = frames()
    rows = []
    for kind, nm, z, REF in F:
        z = z.reset_index(drop=True)
        for i, r in z.iterrows():
            R, A = set(r.R), set(r.A)
            rows.append(dict(kind=kind, sample=nm, pos=i, user_id=r.user_id, session_id=r.session_id, norm_reason=str(r.norm_reason),
                             R=sorted(R), A=sorted(A), ref=set(REF.get(i, [])),
                             df={v for v in R | A if not (v.startswith("P:") and v[2:] in GENERIC)}, an=an_of(r.norm_reason, R, A)))
    return pd.DataFrame(rows), s, x


if __name__ == "__main__":
    t, s, x = table()
    print(len(t), t.user_id.nunique(), int(t.ref.map(bool).sum()), t.groupby("sample").size().to_dict())
    print("an 精度", sum(len(a & b) for a, b in zip(t.an, t.ref)) / sum(map(len, t.an)))

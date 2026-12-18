"""対抗馬の比べ(2026-12-14、A)の共通部分: 開発用 60 対の表、評価(主張 193 と同じ指標・人単位 bootstrap)、要素と言葉の語の切り方。"""
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
sys.path.insert(0, "analyses/triples_spec")
from heldout import an_of, table  # noqa: E402,F401
from prompt_corrections_lib import GENERIC  # noqa: E402
from spec_lib import load_ref  # noqa: E402


def dev_table():
    s = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
    z = s.sample(60, random_state=0).reset_index(drop=True)
    REF = load_ref("analyses/triples/anchor_eval.py", "REF")
    rows = []
    for i, r in z.iterrows():
        R, A = set(r.R), set(r.A)
        rows.append(dict(kind="却下", sample="dev", pos=i, user_id=r.user_id, session_id=r.session_id, norm_reason=str(r.norm_reason),
                         R=sorted(R), A=sorted(A), ref=set(REF.get(i, [])),
                         df={v for v in R | A if not (v.startswith("P:") and v[2:] in GENERIC)}, an=an_of(r.norm_reason, R, A)))
    return pd.DataFrame(rows)


def toks(s):
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(s))
    return [w for w in re.split(r"[^0-9a-zA-Z぀-ヿ㐀-鿿가-힯]+", s.lower()) if len(w) >= 2]


def el_text(v):
    return " ".join(toks(v[2:]))


def metrics(t, out):
    """out: 各対の出力集合(t と同じ順)。精度・再現率・空振り・F(精度と再現率の調和平均)。"""
    n = sum(map(len, out)); ok = sum(len(o & r) for o, r in zip(out, t.ref))
    hr = t.ref.map(bool).values
    rec = np.mean([bool(o & r) for o, r, h in zip(out, t.ref, hr) if h])
    fa = np.mean([bool(o) for o, h in zip(out, hr) if not h])
    p = ok / n if n else 0.0
    return dict(n=n, prec=p, rec=rec, fa=fa, F=2 * p * rec / (p + rec) if p + rec else 0.0)


def boot(t, outs, B=2000):
    """outs: {名前: 出力集合のリスト}。各方法の精度・再現率・空振りの区間と、突き合わせ(an)との差の区間。"""
    us = t.user_id.unique(); IX = {u: np.flatnonzero(t.user_id.values == u) for u in us}
    rng = np.random.default_rng(0)
    S = [np.concatenate([IX[u] for u in rng.choice(us, len(us))]) for _ in range(B)]
    res = {}
    for k, o in outs.items():
        o = list(o)
        pt = metrics(t, o)
        bs = [metrics(t.iloc[ix], [o[i] for i in ix]) for ix in S]
        res[k] = (pt, bs)
    rows = []
    for k, (pt, bs) in res.items():
        d = {"方法": k, "出力": pt["n"]}
        for m in ("prec", "rec", "fa", "F"):
            v = np.array([b[m] for b in bs])
            d[m] = f"{pt[m]:.0%} [{np.nanpercentile(v, 2.5):.0%}, {np.nanpercentile(v, 97.5):.0%}]"
        if "an" in res and k != "an":
            for m in ("prec", "rec", "F"):
                v = np.array([b[m] for b in res["an"][1]]) - np.array([b[m] for b in bs])
                d[f"an−{m}"] = f"{res['an'][0][m] - pt[m]:+.0%} [{np.nanpercentile(v, 2.5):+.0%}, {np.nanpercentile(v, 97.5):+.0%}]"
        rows.append(d)
    return pd.DataFrame(rows)

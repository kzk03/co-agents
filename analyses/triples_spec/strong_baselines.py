"""主張 193 の弱いところ(1): 比べる相手が「差を全部出す」だけで弱い。言葉を使わない強めの相手と、言葉を入れ替えた偽の対照で比べる(2026-12-14、A)。

なぜ
  差だけ(精度 13%)は要素を全部出すので、突き合わせの精度が高いのは「出す数が少ないから」だけかもしれない。
  また、突き合わせの当たりのうちどれだけが偶然(言葉がどの差にも当たりうる)かを測っていない。
何をしたか(確かめ用 340 対、heldout.py)
  同じ数そろえ: 突き合わせが k 個出した対で、言葉を使わない規則でも k 個選ぶ
    - 無作為(期待値を解析で)、旧の側を先(R → A、同じ側では無作為)、珍しい順(却下 485・中断 668 の対の R∪A に出る対の数が少ない順)、
      旧を先 + 珍しい順
  全対で 1 個: 珍しい順・旧を先 + 珍しい順の 1 位を全対で出したとき(突き合わせは出さない対がある)
  偽の対照: 同じ場面(却下/中断)の別の人の言葉で突き合わせる(200 回、seed 0)。精度・再現率・空振り
指標は主張 193 と同じ。人単位 bootstrap 2,000・seed 0。
再現: docker compose run --rm -T app python analyses/triples_spec/strong_baselines.py(約 2 分)"""
import sys
from collections import Counter

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples_spec")
from heldout import an_of, table  # noqa: E402

t, s, x = table()
FREQ = Counter(v for L in list(s.R) + list(s.A) + list(x.R) + list(x.A) for v in set(L))
rng0 = np.random.default_rng(0)
TB = {i: rng0.random() for i in range(1)}  # 予約


def rank(r, how):
    D = sorted(r.df)
    key = {"rare": lambda v: (FREQ[v], v), "old_rare": lambda v: (v not in r.R, FREQ[v], v)}[how]
    return sorted(D, key=key)


Rset = t.R.map(set)
rows = []
for i, r in t.iterrows():
    k = len(r.an)
    D, ref = r.df, r.ref
    d = dict(user_id=r.user_id, kind=r.kind, has_ref=bool(ref), k=k, an_ok=len(r.an & ref), an_hit=bool(r.an & ref))
    # 無作為 k 個の期待値
    d["rnd_ok"] = k * len(D & ref) / len(D) if D else 0.0
    d["rnd_hit"] = (1 - np.prod([(len(D - ref) - j) / (len(D) - j) for j in range(k)]) if D and k else 0.0) if k <= len(D) else float(bool(D & ref))
    # 旧を先(同じ側の中は無作為の期待値)
    Ro, Ao = [v for v in D if v in Rset[i]], [v for v in D if v not in Rset[i]]
    ok = 0.0; miss = 1.0; left = k
    for side in (Ro, Ao):
        m = min(left, len(side))
        if m and side:
            ok += m * len(set(side) & ref) / len(side)
            miss *= np.prod([(len(set(side) - ref) - j) / (len(side) - j) for j in range(m)]) if m <= len(side) else 0
        left -= m
    d["old_ok"], d["old_hit"] = ok, (1 - miss) if k else 0.0
    for how in ("rare", "old_rare"):
        top = rank(r, how)
        d[f"{how}_ok"] = len(set(top[:k]) & ref); d[f"{how}_hit"] = bool(set(top[:k]) & ref) if k else False
        d[f"{how}1_n"] = int(bool(top)); d[f"{how}1_ok"] = len(set(top[:1]) & ref); d[f"{how}1_hit"] = bool(set(top[:1]) & ref)
    rows.append(d)
E = pd.DataFrame(rows)

# 偽の対照: 同じ場面の別の人の言葉
rng = np.random.default_rng(0)
P = {k: np.zeros(len(t)) for k in ("n", "ok", "hit", "any")}
NS = 200
for _ in range(NS):
    for kind in ("却下", "中断"):
        idx = np.flatnonzero(t.kind.values == kind)
        for i in idx:
            j = i
            while t.user_id.values[j] == t.user_id.values[i]:
                j = rng.choice(idx)
            o = an_of(t.norm_reason.values[j], t.R.values[i], t.A.values[i])
            P["n"][i] += len(o); P["ok"][i] += len(o & t.ref.values[i]); P["hit"][i] += bool(o & t.ref.values[i]); P["any"][i] += bool(o)
for k in P:
    E[f"pl_{k}"] = P[k] / NS

us = E.user_id.unique()
IX = {u: np.flatnonzero(E.user_id.values == u) for u in us}
rng = np.random.default_rng(0)
B = [E.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])] for _ in range(2000)]


def ci(f, pct=True):
    v = [f(b) for b in B]
    fm = (lambda z: f"{z:.0%}") if pct else (lambda z: f"{z:+.0%}")
    return f"{fm(f(E))} [{fm(np.nanpercentile(v, 2.5))}, {fm(np.nanpercentile(v, 97.5))}]"


def prec(c, n="k"):
    return lambda d: d[c].sum() / max(d[n].sum(), 1)


def rec(c):
    return lambda d: d[d.has_ref][c].mean()


print(f"340 対・人 {len(us)}・指す対 {int(E.has_ref.sum())}・突き合わせが出した対 {(E.k > 0).sum()}・要素 {E.k.sum()}")
print("[同じ数そろえ(突き合わせが出した対で k 個)]")
for c, lab in [("an", "突き合わせ"), ("rnd", "無作為"), ("old", "旧を先"), ("rare", "珍しい順"), ("old_rare", "旧を先+珍しい順")]:
    print(f"  {lab}: 精度 {ci(prec(c + '_ok'))}・再現率 {ci(rec(c + '_hit'))}")
for c, lab in [("rare", "珍しい順"), ("old_rare", "旧を先+珍しい順")]:
    print(f"  突き合わせ − {lab} 精度の差 {ci(lambda d, c=c: (d.an_ok.sum() - d[c + '_ok'].sum()) / max(d.k.sum(), 1), False)}")
print("[全対で 1 個]")
for c, lab in [("rare1", "珍しい順"), ("old_rare1", "旧を先+珍しい順")]:
    print(f"  {lab}: 出力 {int(E[c + '_n'].sum())}・精度 {ci(prec(c + '_ok', c + '_n'))}・再現率 {ci(rec(c + '_hit'))}・"
          f"空振り {ci(lambda d, c=c: (d[~d.has_ref][c + '_n'] > 0).mean())}")
print("[偽の対照: 別の人の言葉で突き合わせ、200 回の平均]")
print(f"  出力 {E.pl_n.sum():.1f}(本物 {E.k.sum()})・精度 {ci(prec('pl_ok', 'pl_n'))}・再現率 {ci(rec('pl_hit'))}・"
      f"出す対の割合 {ci(lambda d: d.pl_any.mean())}(本物 {ci(lambda d: (d.k > 0).mean())})")
for kind in ("却下", "中断"):
    e = E[E.kind == kind]
    print(f"  {kind}: 本物 出力 {e.k.sum()}・当たり {e.an_ok.sum()} / 偽 出力 {e.pl_n.sum():.1f}・当たり {e.pl_ok.sum():.1f}")
E.to_parquet("data/derived/triples_strong_baselines.parquet", index=False)

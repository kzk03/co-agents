"""対抗馬 1・2: 規則の形で拾う(この研究の前のやり方)と、TF-IDF のベクトル空間モデル(トレーサビリティ回復の古典)(2026-12-14、A)。

なぜ
  主張 193 の比べる相手は「言葉だけ」「差だけ」で、言葉と差を結ぶ既存の方法と比べていない。言葉(要求・コメント)とコード片を結ぶ課題は
  ソフトウェア工学のトレーサビリティ回復で、古典は情報検索(Antoniol et al. 2002 TSE、Marcus & Maletic 2003 ICSE の VSM・LSI)。
何をしたか
  規則の形: 理由文が RULE(don't・never・always・should・must・instead of・rather than・使わ・ではなく …、build_triples.py と同じ)に当たれば
            差の要素を全部出す / 当たれば TF-IDF の 1 位を出す。
  VSM: 要素の名前を語に切り(camelCase・記号で切る)、却下 485・中断 668 の対の要素と理由文で TF-IDF を作り、理由文と各要素の余弦。
       (a) 余弦 ≥ τ の要素を全部 (b) 1 位が ≥ τ なら 1 位だけ。τ は開発用 60 対で F(精度と再現率の調和平均)が最大になる値を選んだ。
  評価は確かめ用 340 対(heldout.py)、主張 193 と同じ指標、人単位 bootstrap 2,000・seed 0、突き合わせとの差も。
再現: docker compose run --rm -T app python analyses/triples_spec/rivals_ir.py"""
import re
import sys

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

sys.path.insert(0, "analyses/triples_spec")
from rivals_lib import boot, dev_table, el_text, metrics, table, toks  # noqa: E402

RULE = re.compile(r"(?i)\b(?:don'?t|do not|never|always|should|must|instead of|rather than)\b|使わ|使って|してから|ではなく|必ず|いつも|やめ")
t, s, x = table()
dv = dev_table()
corpus = [el_text(v) for L in list(s.R) + list(s.A) + list(x.R) + list(x.A) for v in L] + [" ".join(toks(r)) for r in list(s.norm_reason) + list(x.norm_reason)]
vec = TfidfVectorizer(analyzer=str.split, sublinear_tf=True).fit(corpus)


def scores(d):
    out = []
    for r in d.itertuples():
        D = sorted(r.df)
        if not D:
            out.append({}); continue
        q = vec.transform([" ".join(toks(r.norm_reason))]); E = vec.transform([el_text(v) for v in D])
        out.append(dict(zip(D, (E @ q.T).toarray().ravel())))
    return out


Sd, St = scores(dv), scores(t)


def sel_all(S, tau):
    return [{v for v, c in sc.items() if c >= tau} for sc in S]


def sel_top(S, tau):
    return [({max(sc, key=sc.get)} if sc and max(sc.values()) >= tau else set()) for sc in S]


grid = np.round(np.arange(0.02, 0.9, 0.02), 2)
best = {}
for nm, f in (("all", sel_all), ("top", sel_top)):
    F = [metrics(dv, f(Sd, g))["F"] for g in grid]
    best[nm] = grid[int(np.argmax(F))]
    print(f"VSM-{nm}: 開発 60 で τ = {best[nm]}(F {max(F):.2f})")
rule_t = [bool(RULE.search(r)) for r in t.norm_reason]
outs = {"an": list(t.an), "差だけ": list(t.df),
        "規則の形 → 差を全部": [d if g else set() for d, g in zip(t.df, rule_t)],
        "規則の形 → VSM 1 位": [({max(sc, key=sc.get)} if g and sc else set()) for sc, g in zip(St, rule_t)],
        f"VSM 余弦 ≥ {best['all']}": sel_all(St, best["all"]), f"VSM 1 位(≥ {best['top']})": sel_top(St, best["top"]),
        "VSM 1 位(常に)": sel_top(St, -1)}
print(f"確かめ用 340 対(人 {t.user_id.nunique()}・指す対 {int(t.ref.map(bool).sum())})・規則の形に当たる理由文 {sum(rule_t)}")
R = boot(t, outs)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 20)
print(R.to_string(index=False))
R.to_csv("data/derived/triples_rivals_ir.tsv", sep="\t", index=False)

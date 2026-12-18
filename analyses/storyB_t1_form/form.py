"""A2 言葉の形で、判断を言った止めと判断なしの止めを見分けられるか(2026-12-15、トラック 1)。

背景: 後の動きとの結びつきでは判断かどうかを区別できなかった(主張 242)。判断かどうかは言葉の側で決める必要がある。
何をしたか: 2 つの形の印を、走らせる前に決めて当てる(調整しない)。
  RULE  : rivals_ir.py の規則の形(don't・never・always・should・must・instead of・rather than・使わ・ではなく…)をそのまま使う
  IMPER : RULE に、言葉の頭(最初の 3 語以内)の命令・否定の語を足す:
          use・skip・stop・don't・dont・do not・no・not・never・just・only・keep・remove・add・make sure・please・try・run・let's・lets・
          wait・revert・undo・instead・rather・avoid・ignore・leave・put・move・rename・commit・push・merge・switch・create・delete・fix
          および日本語「して/しないで/やめ/ではなく/使って」、韓国語「해줘/하지 마」、中国語「不要/用」
  正: 判断を言った言葉 = 確かめ用 340 対で参照のある 148 対 + 差の外の判断 12(T1-3)+ 新しい標本の参照のある 47 対 + 差の外の判断 11
  負: 判断なし = T1-3 の判断なし 26
  (新しい標本で参照が空の「それ以外」57 は読みが粗いので別に出す)
  指標: 正のうち印が付く割合(再現率)、負のうち印が付く割合(偽陽性率)。人単位 bootstrap。
データ: heldout.table()、storyB_t1_negatives_read.csv、storyB_t1_holdout.parquet、storyB_t1_combo/ref.py
再現: docker compose run --rm -T app python analyses/storyB_t1_form/form.py
"""
import contextlib, io, re, sys
import numpy as np
import pandas as pd
sys.path.insert(0, "analyses/triples_spec"); sys.path.insert(0, "analyses/storyB_t1_combo")
with contextlib.redirect_stdout(io.StringIO()):
    from heldout import table  # noqa: E402
    import rivals_ir as RI  # noqa: E402
from ref import REF  # noqa: E402

RULE = RI.RULE
HEAD = re.compile(r"(?i)^\W*(?:\S+\s+){0,2}?(use|skip|stop|don'?t|dont|do not|no|not|never|just|only|keep|remove|add|make sure|please|try|run|let'?s|lets|wait|revert|undo|instead|rather|avoid|ignore|leave|put|move|rename|commit|push|merge|switch|create|delete|fix)\b")
JA = re.compile(r"して|しないで|やめ|ではなく|使って|해줘|하지 ?마|不要|用")


def imper(m):
    m = str(m)
    return bool(RULE.search(m) or HEAD.search(m) or JA.search(m))


t, _, _ = table()
neg = pd.read_csv("data/derived/storyB_t1_negatives_read.csv")
h = pd.read_parquet("data/derived/storyB_t1_holdout.parquet")
OUT_NEW = {("却下", 3), ("却下", 12), ("却下", 16), ("却下", 17), ("却下", 48), ("却下", 55), ("中断", 42), ("中断", 47), ("中断", 56), ("中断", 4), ("中断", 12)}
rows = [dict(lab="判断(差に対象)", user_id=r.user_id, m=r.norm_reason) for r in t[t.ref.map(bool)].itertuples()]
rows += [dict(lab="判断(差に対象)", user_id=r.user_id, m=r.norm_reason) for r in h.itertuples() if (r.kind, r.pos) in REF]
rows += [dict(lab="判断(差の外)", user_id=r.user_id, m=r.norm_reason) for r in neg[neg.読み == "差の外の判断"].itertuples()]
rows += [dict(lab="判断(差の外)", user_id=r.user_id, m=r.norm_reason) for r in h.itertuples() if (r.kind, r.pos) in OUT_NEW]
rows += [dict(lab="判断なし", user_id=r.user_id, m=r.norm_reason) for r in neg[neg.読み == "判断なし"].itertuples()]
rows += [dict(lab="それ以外(粗い読み)", user_id=r.user_id, m=r.norm_reason) for r in h.itertuples() if (r.kind, r.pos) not in REF and (r.kind, r.pos) not in OUT_NEW]
D = pd.DataFrame(rows)
D["RULE"] = D.m.map(lambda m: bool(RULE.search(str(m)))); D["IMPER"] = D.m.map(imper)
rng = np.random.default_rng(0)
for lab, g in D.groupby("lab"):
    us = g.user_id.unique(); IX = {u: np.flatnonzero(g.user_id.values == u) for u in us}
    BS = [np.concatenate([IX[u] for u in rng.choice(us, len(us))]) for _ in range(2000)]
    out = []
    for c in ("RULE", "IMPER"):
        v = g[c].astype(float).values
        lo, hi = np.percentile([v[i].mean() for i in BS], [2.5, 97.5])
        out.append(f"{c} {100*v.mean():.0f}% [{100*lo:.0f}, {100*hi:.0f}]")
    print(f"{lab}(n={len(g)}, 人 {g.user_id.nunique()}): " + "  ".join(out))
print("判断なしで IMPER が付いた言葉:", D[(D.lab == "判断なし") & D.IMPER].m.str[:70].tolist())

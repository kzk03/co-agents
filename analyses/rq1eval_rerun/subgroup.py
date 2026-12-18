"""主張 263 の次の問い: 人の言葉が文脈に頼る対で、取り出した判断の上乗せ(判断 − 言葉)は大きくなるか。

背景
  言葉をそのまま渡しても人がやり直させた向きに動くが、取り出した判断の方が少し効く(+13.3pt、主張 263)。
  取り出しの価値が「文脈なしで読めるメモにする」ことなら、言葉が文脈に頼る(this・here・it、短い)対ほど差は大きいはず。

定義
  文脈に頼る言葉: 理由文に this・that・these・those・here・there・it・them を単語として含む、または 6 語以下。
  指標は judge.py の「人の向き」。対ごとの 判断 − 言葉 を群ごとに平均し、群の差(頼る − 頼らない)を人単位 bootstrap 2,000 回・seed 0。
  群ごとの点だけでなく、群の差の区間と MDE を出す。

使ったデータ
  data/derived/rq1eval_rerun/judged_<model>.parquet・manifest.parquet

出力
  標準出力のみ(数は台帳に写す)

再現手順
  docker compose run --rm -T app python analyses/rq1eval_rerun/subgroup.py [モデル]
"""
import re
import sys

import numpy as np
import pandas as pd

MODEL = sys.argv[1] if len(sys.argv) > 1 else "sonnet"
D = "data/derived/rq1eval_rerun"
j = pd.read_parquet(f"{D}/judged_{MODEL}.parquet")
m = pd.read_parquet(f"{D}/manifest.parquet")
DEIX = re.compile(r"\b(this|that|these|those|here|there|it|them)\b", re.I)
m["deictic"] = m.norm_reason.fillna("").map(lambda s: bool(DEIX.search(s)) or len(s.split()) <= 6)
for scope, keep in [("補っていない人", lambda w: ~w["補ったuser"]), ("全員", lambda w: w["補ったuser"] | True)]:
    w = j.pivot_table(index=["pid", "user_id", "補ったuser"], columns="cond", values="human", aggfunc="first").reset_index()
    w = w.merge(m[["pid", "deictic"]], on="pid")
    w = w[keep(w)].dropna(subset=["a", "d"])
    w["diff"] = w.a.astype(float) - w.d.astype(float)
    print(f"== {scope}: 対 {len(w)}・人 {w.user_id.nunique()}")
    for g, x in w.groupby("deictic"):
        print(f"  文脈に頼る={g}: 対 {len(x)}・人 {x.user_id.nunique()}  判断 {x.a.mean():.3f}・言葉 {x.d.mean():.3f}・差 {x['diff'].mean():+.3f}")
    rng = np.random.default_rng(0)
    users = w.user_id.unique()
    idx = {u: np.where(w.user_id.values == u)[0] for u in users}
    bs = []
    for _ in range(2000):
        ii = np.concatenate([idx[u] for u in rng.choice(users, len(users))])
        b = w.iloc[ii]
        bs.append(b[b.deictic]["diff"].mean() - b[~b.deictic]["diff"].mean())
    est = w[w.deictic]["diff"].mean() - w[~w.deictic]["diff"].mean()
    lo, hi = np.nanpercentile(bs, [2.5, 97.5])
    print(f"  群の差(頼る − 頼らない){est:+.3f} [{lo:+.3f}, {hi:+.3f}]・MDE {2.8 * np.nanstd(bs):.3f}")

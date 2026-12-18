"""背く戻りは後のセッションに偏るか(主張 268・269 の数に区間を付ける)。

背景: 主張 268 で、戻った 83 呼び出しのうち背く 17 は後のセッションが 12/17、正当 54 は 17/54 だった。
  主張 269 の「セッションをまたぐと気づかれない」の土台なので、人を単位の区間を付ける。
何をしたか: read_labels.py の札(背く・正当、分からないは除く)と manifest の same_session をつなぎ、
  後のセッションの割合の差(背く − 正当)を、人単位 bootstrap 2,000 回・seed 0(呼び出しを人ごとに束ねて抜く)。
  あわせて、人ごとに 1 票(人の中の割合の平均)でも出す。札は Claude 1 人(暫定)。
使ったデータ: data/derived/rq1eval_later/manifest.parquet・data/derived/audit_samples/rq1eval_later_labels.tsv
出力: 標準出力
再現: docker compose run --rm -T app python analyses/rq1eval_later/read_labels.py → session_gap.py
"""
import numpy as np
import pandas as pd

m = pd.read_parquet("data/derived/rq1eval_later/manifest.parquet")
t = pd.read_csv("data/derived/audit_samples/rq1eval_later_labels.tsv", sep="\t")
assert m.lid.is_unique and t.lid.is_unique
d = t[["lid", "札"]].merge(m[["lid", "user_id", "same_session"]], on="lid", validate="1:1")
assert len(d) == len(t) == 83
d = d[d.札.isin(["背く", "正当"])].copy()
d["later"] = (~d.same_session.astype(bool)).astype(float)
d["v"] = d.札 == "背く"
print(d.groupby("札").agg(呼び出し=("lid", "size"), 人=("user_id", "nunique"), 後のセッション=("later", "mean")).round(3).to_string())

users = d.user_id.unique()
idx = {u: np.flatnonzero(d.user_id.values == u) for u in users}


def stat(x):
    a, b = x[x.v].later, x[~x.v].later
    return a.mean() - b.mean() if len(a) and len(b) else np.nan


est = stat(d)
rng = np.random.default_rng(0)
bs = np.array([stat(d.iloc[np.concatenate([idx[u] for u in rng.choice(users, len(users))])]) for _ in range(2000)])
bs = bs[~np.isnan(bs)]
lo, hi = np.percentile(bs, [2.5, 97.5])
print(f"後のセッションの割合 背く − 正当 {est*100:+.1f}pt [{lo*100:+.1f}, {hi*100:+.1f}]・MDE {2.8*bs.std()*100:.1f}(人 {len(users)})")
# 両方の札がある人の中での比べ
both = d.groupby("user_id").v.agg(["any", "all"])
both = both[both["any"] & ~both["all"]].index
w = d[d.user_id.isin(both)].groupby(["user_id", "v"]).later.mean().unstack()
print(f"背く・正当の両方がある人 {len(both)}:人の中の差の平均 {(w[True] - w[False]).mean()*100:+.1f}pt(人ごと {((w[True] - w[False])*100).round(0).tolist()})")

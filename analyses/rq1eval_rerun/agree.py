"""同じモデル(sonnet)の 1 回目と 2 回目の出力のぶれ(主張 262 の安定性)。

背景: 主張 262・263・265 は再実行を 1 回ずつしか流しておらず、同じモデル・同じプロンプトでの出力のぶれが分からない。
何をしたか: judged_sonnet(1 回目)と judged_sonnet2(2 回目)を pid・cond でつなぎ、
  - 対ごとの「人の向き(human)」の一致率と Cohen の κ(条件ごと)
  - 2 回目だけで 判断 − 対照 の差(judge.py の表に出る)と、2 回の平均での差を人単位 bootstrap(2,000 回・seed 0)
  を出す。壊れた出力(broken)はどちらかが壊れていたら除く。
使ったデータ: data/derived/rq1eval_rerun/judged_sonnet.parquet・judged_sonnet2.parquet
出力: data/derived/rq1eval_rerun_agree.csv
再現:
  sh analyses/rq1eval_rerun/run.sh sonnet 2
  docker compose run --rm -T app python analyses/rq1eval_rerun/judge.py sonnet2
  docker compose run --rm -T app python analyses/rq1eval_rerun/agree.py
"""
import numpy as np
import pandas as pd

D = "data/derived/rq1eval_rerun"
a = pd.read_parquet(f"{D}/judged_sonnet.parquet")
a = a[a.cond.isin(list("abcd"))]   # 2026-12-18 に f を足したので、2 回目と同じ条件だけ
b = pd.read_parquet(f"{D}/judged_sonnet2.parquet")
k = ["pid", "cond"]
assert not a.duplicated(k).any() and not b.duplicated(k).any()
m = a.merge(b[k + ["broken", "human", "same", "out_cmd"]], on=k, suffixes=("", "_2"))
assert len(m) == len(a) == len(b), (len(m), len(a), len(b))
m = m[~m.broken & ~m.broken_2].copy()
for col in ["human", "human_2"]:
    m[col] = pd.to_numeric(m[col], errors="coerce").astype(float)  # bool のままだと + が論理和になる
m = m[m.human.notna() & m.human_2.notna()]


def kappa(x, y):
    x = x.astype(bool); y = y.astype(bool)
    po = (x == y).mean()
    pe = x.mean() * y.mean() + (1 - x.mean()) * (1 - y.mean())
    return (po - pe) / (1 - pe) if pe < 1 else np.nan


rows = []
for c, g in m.groupby("cond"):
    rows.append(dict(cond=c, n=len(g), human1=g.human.mean(), human2=g.human_2.mean(),
                     agree=(g.human.astype(bool) == g.human_2.astype(bool)).mean(),
                     kappa=kappa(g.human, g.human_2),
                     same_cmd=(g.out_cmd.str.strip() == g.out_cmd_2.str.strip()).mean()))
t = pd.DataFrame(rows)
print(t.round(3).to_string(index=False))

# 2 回の平均での 判断 − 対照(補っていない人と全員)
m["h_avg"] = (m.human + m.human_2) / 2
rng = np.random.default_rng(0)
out = []
for lab, sub in [("補っていない人", m[~m["補ったuser"]]), ("全員", m)]:
    for c1, c2 in [("a", "b"), ("a", "c"), ("a", "d")]:
        w = sub[sub.cond.isin([c1, c2])].pivot_table(index=["pid", "user_id"], columns="cond", values="h_avg").dropna()
        w = w.reset_index()
        d = (w[c1] - w[c2]).groupby(w.user_id).agg(["sum", "count"])
        users = d.index.to_numpy()
        est = d["sum"].sum() / d["count"].sum()
        bs = []
        for _ in range(2000):
            s = d.loc[rng.choice(users, len(users))]
            bs.append(s["sum"].sum() / s["count"].sum())
        lo, hi = np.percentile(bs, [2.5, 97.5])
        se = np.std(bs)
        out.append(dict(group=lab, diff=f"{c1}−{c2}", n_pair=len(w), n_user=len(users),
                        est=est, lo=lo, hi=hi, mde=2.8 * se))
o = pd.DataFrame(out)
print(o.round(3).to_string(index=False))
t.assign(kind="agree").to_csv("data/derived/rq1eval_rerun_agree.csv", index=False)
o.to_csv("data/derived/rq1eval_rerun_agree.csv", mode="a", index=False)

"""主張 193 の評価標本をまとめた値(2026-12-14 深夜、A)。開発用 60 は入れない。
却下: 確かめ用 1(seed 1)・2(seed 4)・4(seed 6)= 180、中断: 1(seed 2)・2(seed 3)・3(seed 5)・4(seed 7)= 160。
再現: 各 anchor_eval*.py の後に docker compose run --rm -T app python analyses/triples_spec/anchor_eval_pooled.py"""
import numpy as np
import pandas as pd

D = "data/derived/"
C = ["user_id", "has_ref", "df_n", "df_ok", "df_hit", "an_n", "an_ok", "an_hit"]
st4 = pd.read_parquet(D + "triples_anchor_eval_stage4.parquet")
rej = pd.concat([pd.read_parquet(D + f)[C] for f in ["triples_anchor_eval_test.parquet", "triples_anchor_eval_test2.parquet"]]
                + [st4[st4.kind == "却下"][C]], ignore_index=True)
itr = pd.concat([pd.read_parquet(D + f)[C] for f in ["triples_anchor_eval_interrupt.parquet", "triples_anchor_eval_interrupt2.parquet",
                                                     "triples_anchor_eval_interrupt3.parquet"]] + [st4[st4.kind == "中断"][C]], ignore_index=True)
for nm, e in [(f"却下 {len(rej)}", rej), (f"中断 {len(itr)}", itr), (f"合わせて {len(rej) + len(itr)}", pd.concat([rej, itr], ignore_index=True))]:
    rng = np.random.default_rng(0)
    us = e.user_id.unique()
    IX = {u: np.flatnonzero(e.user_id.values == u) for u in us}
    B = [e.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])] for _ in range(2000)]

    def ci(f):
        v = [f(b) for b in B]
        return f"{f(e):.0%} [{np.nanpercentile(v, 2.5):.0%}, {np.nanpercentile(v, 97.5):.0%}]"
    print(f"[{nm}] 人 {len(us)}・指す対 {int(e.has_ref.sum())}")
    for k, lab in [("df", "差だけ"), ("an", "突き合わせ")]:
        print(f"  {lab}: 精度 {ci(lambda d, k=k: d[f'{k}_ok'].sum() / max(d[f'{k}_n'].sum(), 1))}・再現率 {ci(lambda d, k=k: d[d.has_ref][f'{k}_hit'].mean())}・"
              f"空振り {ci(lambda d, k=k: (d[~d.has_ref][f'{k}_n'] > 0).mean())}")

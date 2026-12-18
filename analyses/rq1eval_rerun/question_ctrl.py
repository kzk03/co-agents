"""止めが質問の対では判断を渡す効きが小さいか(負の対照に近い比べ、主張 272 の続き)。

背景: 主張 272 で、3 回とも動かなかった対の一部は止めが質問(「なぜ」「〜はどうだった」)で、渡す中身がそもそも無かった。
  取り出したものが判断として効いているなら、質問の止めでは効きが小さいはず。札(Claude)でなく決まった規則で分ける。
何をしたか: 止めの言葉(norm_reason)の末尾が「?」の対を質問、それ以外を中身ありとする(走らせる前に規則を決めた)。
  sonnet 1 回目・2 回目・haiku の人の向き(human)を 3 回で平均し、対ごとの 判断 − 対照(a−b)と 判断 − なし(a−c)を出す。
  質問と中身ありの差(差の差)を人単位 bootstrap 2,000 回・seed 0。MDE = 2.8×SE。補っていない人を主、全員を併記。
使ったデータ: data/derived/rq1eval_rerun/manifest.parquet・judged_{sonnet,sonnet2,haiku}.parquet
出力: data/derived/rq1eval_rerun_question_ctrl.csv
再現: docker compose run --rm -T app python analyses/rq1eval_rerun/question_ctrl.py
"""
import numpy as np
import pandas as pd

D = "data/derived/rq1eval_rerun"
man = pd.read_parquet(f"{D}/manifest.parquet").drop_duplicates("pid").set_index("pid")
man["q"] = man.norm_reason.astype(str).str.strip().str.endswith("?")
H = []
for r in ["sonnet", "sonnet2", "haiku"]:
    j = pd.read_parquet(f"{D}/judged_{r}.parquet")
    assert not j.duplicated(["pid", "cond"]).any()
    j = j[~j.broken]
    H.append(j.set_index(["pid", "cond"]).human.astype(float).rename(r))
H = pd.concat(H, axis=1).mean(axis=1).unstack("cond")   # 形が崩れた回は除いて平均
H = H.join(man[["user_id", "補ったuser", "q"]])
print(f"対 {len(H)}・質問 {int(H.q.sum())}(人 {H[H.q].user_id.nunique()})")
print(H.groupby("q")[["a", "b", "c", "d"]].mean().round(3).to_string())

rng = np.random.default_rng(0)
out = []
for scope, sub in [("補っていない人", H[~H["補ったuser"]]), ("全員", H)]:
    for x, y in [("a", "b"), ("a", "c")]:
        w = sub[[x, y, "q", "user_id"]].dropna()
        w = w.assign(d=w[x] - w[y])
        users = w.user_id.unique()
        idx = {u: np.flatnonzero(w.user_id.values == u) for u in users}

        def stat(ii):
            v = w.iloc[ii]
            return v[~v.q].d.mean(), v[v.q].d.mean()
        e1, e0 = stat(np.arange(len(w)))
        bs = []
        for _ in range(2000):
            ii = np.concatenate([idx[u] for u in rng.choice(users, len(users))])
            a1, a0 = stat(ii)
            bs.append(a1 - a0)
        bs = np.array(bs)
        bs = bs[~np.isnan(bs)]
        lo, hi = np.percentile(bs, [2.5, 97.5])
        out.append({"範囲": scope, "比べ": f"{x}−{y}", "対": len(w), "質問の対": int(w.q.sum()), "人": len(users),
                    "中身あり": round(e1, 3), "質問": round(e0, 3), "差の差": round(e1 - e0, 3),
                    "下": round(lo, 3), "上": round(hi, 3), "MDE": round(2.8 * bs.std(), 3)})
o = pd.DataFrame(out)
o.to_csv("data/derived/rq1eval_rerun_question_ctrl.csv", index=False)
print(o.to_string(index=False))

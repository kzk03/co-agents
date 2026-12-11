"""JJJ2: 関門の移動。merge(PR の取り込み)を人が持つ人は、その手前の commit・push をエージェントに任せているか。
「人は確認の場を PR の取り込みに移し、その手前を手放す」という読みを確かめる。

何をするか:
  1. 人ごとの merge の型: self_merge_prs.csv(unknown を除く、user_id あり)で PR が 5 本以上の人の、人が merge した割合 h_m。
     h_m ≥ 0.8 を「merge を持つ」、≤ 0.2 を「merge を任せる」、ほかを「分け合う」。
  2. 同じ人の commit・push を人が持つ割合(humanmd_method.load() の t の owned・self の人ごとの平均、場面 5 以上)を型ごとに比べる。
     人を単位の bootstrap(2000 回、seed 0)で、merge を持つ − 任せる の差の区間。
  3. PR をほとんど使わない人(PR の記録が 0 本で、commit の場面が 10 以上)も参考に並べる。
使ったデータ: data/derived/self_merge_prs.csv(humanmd/self_merge.py)、humanmd_method.load() の入力
出力: data/derived/gate_relocation.csv
再現: self_merge.py と humanmd_method.py の前提の後に docker compose run --rm -T app python analyses/method/gate_relocation.py
結果(2026-12-04): commit を人が持つ割合(人の平均) PR をほぼ使わない 45%(105 人)、merge を持つ 27%(25)、任せる 26%(8)。push は 60%・40%・28%。
  merge を持つ人は任せる人より自分で push する(34% 対 8%、差 +26 [10, 41])・自分で commit する(11% 対 2%)。
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/method")
from humanmd_method import load  # noqa: E402

ses, t, v = load()
pr = pd.read_csv("data/derived/self_merge_prs.csv")
pr = pr[~pr.unknown.astype(bool) & pr.user_id.notna()]
pm = pr.groupby("user_id").agg(n=("n", "size"), h=("human_merged", "mean"))
pm = pm[pm.n >= 5]
grp = pd.Series(np.where(pm.h >= 0.8, "merge を持つ", np.where(pm.h <= 0.2, "merge を任せる", "分け合う")), index=pm.index)
cnt = t.groupby(["user_id", "A"]).size().unstack(fill_value=0)
nopr = [u for u in cnt.index if u not in set(pr.user_id) and cnt.loc[u].get("commit", 0) >= 10]
grp = pd.concat([grp, pd.Series("PR をほぼ使わない", index=nopr)])
rng = np.random.default_rng(0)
rows = []
for act in ["commit", "push"]:
    d = t[t.A == act]
    pu = d.groupby("user_id").agg(n=("owned", "size"), owned=("owned", "mean"), self_=("self", "mean"))
    pu = pu[pu.n >= 5].join(grp.rename("group"), how="inner")
    for g, x in pu.groupby("group"):
        rows.append(dict(act=act, group=g, users=len(x), owned=x.owned.mean() * 100, self_=x.self_.mean() * 100))
    a, b = pu[pu.group == "merge を持つ"], pu[pu.group == "merge を任せる"]
    for col in ["owned", "self_"]:
        bs = [rng.choice(a[col].to_numpy(), len(a)).mean() - rng.choice(b[col].to_numpy(), len(b)).mean() for _ in range(2000)]
        rows.append(dict(act=act, group=f"差(持つ − 任せる)の {col}", users=len(a) + len(b), owned=(a[col].mean() - b[col].mean()) * 100,
                         self_=np.nan, lo=np.percentile(bs, 2.5) * 100, hi=np.percentile(bs, 97.5) * 100))
R = pd.DataFrame(rows)
R.to_csv("data/derived/gate_relocation.csv", index=False)
pd.set_option("display.width", 200)
print("merge の型ごとの、commit・push を人が持つ割合 owned と自分でやった割合 self_(人の平均、%):")
print(R.round(1).to_string(index=False))

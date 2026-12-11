"""HHH2: 「外に出す境目」の作業は慣れても手放されないか。push を main・master のセッションと、ほかのブランチのセッションに分けて、
慣れで手放す(主張 32)が両方で起きるかを見る。merge(主張 33)が手放されないのが「共有の枝に取り込む境目」だからなら、
main への push も手放されにくいはず。

何をするか:
  familiarity.py と同じ表(humanmd_method.load() の t、セッションのリポジトリ = tool_calls_cond の最頻・同数は名前順、
  人×リポジトリの中のセッションの順番 k)を作り、push の場面を main(t.main: セッションの枝が main・master)とそれ以外に分ける。
  始め(k ≤ 3)と慣れた後(k ≥ 10)で、人が持つ割合(owned)と自分でやった割合(self)を、人×リポジトリ 1 票で比べる。
  人を単位の bootstrap(2000 回、seed 0)。main とほかの両方の差がある組だけでの比べ(差の差)も出す。
  commit も同じように分ける(参考)。
使ったデータ: humanmd_method.load() の入力、data/derived/tool_calls_cond.parquet
出力: data/derived/boundary_familiarity.csv
再現: humanmd_method.py と同じ前提で docker compose run --rm -T app python analyses/method/boundary_familiarity.py
結果(2026-12-04): push の人が持つ割合は main でも −11.8 [−21.6, −1.8](89 組)、ほかの枝 −10.6 [−18.9, −2.8](118 組)。自分でやった push は main −5.7(区間が 0 をまたぐ)、
  ほか −8.4。差の差は 20 組で区間が広い。main への push も慣れで手放される。
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/method")
from humanmd_method import load  # noqa: E402

ses, t, v = load()
rp = duckdb.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and repo_id is not null group by 1, 2)
                   select session_id, repo_id from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
ses = ses.merge(rp, on="session_id").sort_values(["user_id", "repo_id", "st", "session_id"], kind="stable")
ses["k"] = ses.groupby(["user_id", "repo_id"]).cumcount() + 1
t = t.merge(ses[["session_id", "repo_id", "k"]], on="session_id")
t["phase"] = np.where(t.k <= 3, "始め", np.where(t.k >= 10, "慣れた後", None))
t["branch"] = np.where(t.main, "main・master", "ほかの枝")
rng = np.random.default_rng(0)


def boot(diff, users):
    uu = np.unique(users)
    idx = {u: np.flatnonzero(users == u) for u in uu}
    bs = [diff[np.concatenate([idx[u] for u in rng.choice(uu, len(uu))])].mean() for _ in range(2000)]
    return np.percentile(bs, 2.5), np.percentile(bs, 97.5)


rows = []
for act in ["push", "commit"]:
    for col in ["owned", "self"]:
        d = t[t.phase.notna() & (t.A == act)]
        g = d.groupby(["user_id", "repo_id", "branch", "phase"])[col].mean().unstack().dropna()
        for br, gg in g.groupby(level="branch"):
            diff = (gg["慣れた後"] - gg["始め"]).to_numpy()
            lo, hi = boot(diff, gg.reset_index().user_id.to_numpy())
            rows.append(dict(act=act, y=col, branch=br, pairs=len(gg), early=gg["始め"].mean() * 100, late=gg["慣れた後"].mean() * 100,
                             diff=diff.mean() * 100, lo=lo * 100, hi=hi * 100))
        # 差の差: 同じ組で main とほかの枝の両方に差があるもの
        w = (g["慣れた後"] - g["始め"]).unstack("branch").dropna()
        if len(w) >= 5:
            dd = (w["main・master"] - w["ほかの枝"]).to_numpy()
            lo, hi = boot(dd, w.reset_index().user_id.to_numpy())
            rows.append(dict(act=act, y=col, branch="差の差(main − ほか)", pairs=len(w), early=np.nan, late=np.nan, diff=dd.mean() * 100, lo=lo * 100, hi=hi * 100))
R = pd.DataFrame(rows)
R.to_csv("data/derived/boundary_familiarity.csv", index=False)
pd.set_option("display.width", 200)
print("慣れた後 − 始め(pt)、枝ごと:")
print(R.round(1).to_string(index=False))

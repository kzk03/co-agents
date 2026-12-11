"""III2: 習慣と判断を分ける基準(慣れで下がるか・時期をまたいで続くか)を、重い 6 行為すべてに当てて一覧にする。
merge(PR の取り込み)だけが判断なのか、ほかにも判断の形をとる行為があるのかを見る。

何をするか:
  humanmd_method.load() の t(セッション × 行為。owned = 自分でやった・止めた・聞かれて人が決めた)と、familiarity.py と同じ
  人×リポジトリの中のセッションの順番 k を使い、行為ごとに:
    (1) 慣れ: 始め(k ≤ 3)と慣れた後(k ≥ 10)の owned の差(人×リポジトリ 1 票、人を単位の bootstrap 2000 回、seed 0)
    (2) 持ち越し: 人ごとにセッションを時刻の真ん中で前半・後半に分け(humanmd_method.split)、両方に 3 場面以上ある人で、
        前半に人が持つ(h1 ≥ 0.8)人が後半も持つ(h2 ≥ 0.8)割合と、全体の基準(h2 ≥ 0.8 の人の割合)、順位相関
  merge(PR の取り込み)は self_merge_prs.csv から同じ (2) を人ごと(PR 6 本以上)に、(1) をリポジトリごとに出す(familiarity.py と同じ)。
  注意: 行動の表の merge はエージェントのローカルの git merge を含む。deploy・publish・削除・PR 作成は「自分でやった」が見えず、
  owned は止めと聞かれて人が決めたものだけ。
使ったデータ: humanmd_method.load() の入力、tool_calls_cond(repo_id)、data/derived/self_merge_prs.csv
出力: data/derived/action_profile.csv
再現: humanmd_method.py・self_merge.py の後に docker compose run --rm -T app python analyses/method/action_profile.py
結果(2026-12-04): 慣れ(pt)と持ち越し(前半に人が持つ人が後半も持つ割合 / 基準): commit −6.3・64% / 17%、push −11.2・63% / 30%、
  PR 作成 +0.8・50%(4 人)、merge(ローカル含む)−12.2・43%(7 人)、deploy・publish −10.1(区間が 0 をまたぐ)・80% / 45%(10 人)、
  削除 −0.6・持つ人 1 人、merge(PR)+3.4・100% / 57%(26 人)。
"""
import sys

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

sys.path.insert(0, "analyses/method")
from humanmd_method import ACT_ORDER, load, split  # noqa: E402

ses, t, v = load()
rp = duckdb.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and repo_id is not null group by 1, 2)
                   select session_id, repo_id from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
s2 = ses.merge(rp, on="session_id").sort_values(["user_id", "repo_id", "st", "session_id"], kind="stable")
s2["k"] = s2.groupby(["user_id", "repo_id"]).cumcount() + 1
t = t.merge(s2[["session_id", "repo_id", "k"]], on="session_id")
t["phase"] = np.where(t.k <= 3, "始め", np.where(t.k >= 10, "慣れた後", None))
late = split(ses)
t["late"] = t.session_id.map(late).astype(bool)
rng = np.random.default_rng(0)


def fam(d, unit):
    g = d.groupby(unit + ["phase"]).y.mean().unstack().dropna()
    if len(g) < 5:
        return dict(fam_pairs=len(g))
    diff = (g["慣れた後"] - g["始め"]).to_numpy()
    users = g.reset_index()[unit[0]].to_numpy()
    uu = np.unique(users)
    idx = {u: np.flatnonzero(users == u) for u in uu}
    bs = [diff[np.concatenate([idx[u] for u in rng.choice(uu, len(uu))])].mean() for _ in range(2000)]
    return dict(fam_pairs=len(g), fam_early=g["始め"].mean() * 100, fam_late=g["慣れた後"].mean() * 100, fam_diff=diff.mean() * 100,
                fam_lo=np.percentile(bs, 2.5) * 100, fam_hi=np.percentile(bs, 97.5) * 100)


def keep(d, unit, mn=3):
    c = d.groupby([unit, "half"]).y.agg(["mean", "size"]).unstack()
    c = c[(c[("size", 1)] >= mn) & (c[("size", 2)] >= mn)]
    h1, h2 = c[("mean", 1)], c[("mean", 2)]
    k = h1 >= 0.8
    return dict(keep_units=len(c), keep_n=int(k.sum()), keep_rate=(h2[k] >= 0.8).mean() * 100 if k.any() else np.nan,
                keep_base=(h2 >= 0.8).mean() * 100, keep_rho=spearmanr(h1, h2).correlation if len(c) > 3 else np.nan)


rows = []
for a in ACT_ORDER:
    d = t[t.A == a].copy()
    d["y"] = d.owned.astype(float)
    d["half"] = np.where(d.late, 2, 1)
    r = dict(action=a + ("(ローカルの git merge を含む)" if a == "merge" else ""), scenes=len(d))
    r.update(fam(d[d.phase.notna()], ["user_id", "repo_id"]))
    r.update(keep(d, "user_id"))
    rows.append(r)
# merge(PR の取り込み)
pr = pd.read_csv("data/derived/self_merge_prs.csv")
pr = pr[~pr.unknown.astype(bool)].copy()
pr["merged_at"] = pd.to_datetime(pr.merged_at, utc=True)
pr = pr.sort_values(["repo", "merged_at", "n"], kind="stable")
pr["k"] = pr.groupby("repo").cumcount() + 1
pr["phase"] = np.where(pr.k <= 3, "始め", np.where(pr.k >= 10, "慣れた後", None))
pr["y"] = pr.human_merged.astype(float)
r = dict(action="merge(PR の取り込み、リポジトリ・人ごと)", scenes=len(pr))
r.update(fam(pr[pr.phase.notna()], ["repo"]))
pu = pr[pr.user_id.notna()].sort_values(["user_id", "merged_at", "repo", "n"], kind="stable").copy()
pu["i"] = pu.groupby("user_id").cumcount()
pu["nr"] = pu.groupby("user_id").n.transform("size")
pu["half"] = np.where(pu.i < pu.nr / 2, 1, 2)
r.update(keep(pu, "user_id"))
rows.append(r)
R = pd.DataFrame(rows)
R.to_csv("data/derived/action_profile.csv", index=False)
pd.set_option("display.width", 250)
print("行為ごとの 慣れ(始め → 慣れた後、pt)と 持ち越し(前半に人が持つ人が後半も持つ割合、基準、順位相関):")
print(R.round(1).to_string(index=False))

# ---- merge の持ち越しの感度(2026-12-04): PR の最小本数と「人が持つ」の閾値を変える(リポジトリごと) ----
from itertools import product  # noqa: E402
rr = []
pr2 = pr.sort_values(["repo", "merged_at", "n"], kind="stable").copy()
pr2["i"] = pr2.groupby("repo").cumcount()
pr2["nr"] = pr2.groupby("repo").n.transform("size")
for mn, th in product([4, 6, 10, 20], [0.7, 0.8, 0.9]):
    q = pr2[pr2.nr >= mn].copy()
    q["h"] = np.where(q.i < q.nr / 2, "h1", "h2")
    hh = q.groupby(["repo", "h"]).human_merged.mean().unstack().dropna()
    k = hh[hh.h1 >= th]
    rr.append(dict(min_pr=mn, thr=th, repos=len(hh), keep_n=len(k), keep_rate=(k.h2 >= th).mean() * 100, base=(hh.h2 >= th).mean() * 100))
S = pd.DataFrame(rr)
S.to_csv("data/derived/action_profile_merge_sens.csv", index=False)
print("\nmerge の持ち越しの感度(リポジトリごと):")
print(S.round(1).to_string(index=False))

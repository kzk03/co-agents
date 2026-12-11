"""KKK2: 慣れは「同じプロジェクトへの慣れ」か「人の経験全体」か(familiarity_confounds.py で分けられなかった点)を、
新しいプロジェクトを始めたときに人が持つ割合が戻るかで分ける。

考え方: 人の経験全体で手放すなら、2 つ目以降のリポジトリの始めでも低いまま。プロジェクトへの慣れなら、新しいリポジトリの始めで
人が持つ割合が戻る(上がる)。
何をするか:
  familiarity.py と同じ表(humanmd_method.load() の t、セッションのリポジトリ、人×リポジトリの中の順番 k)を使う。
  人ごとに、リポジトリ A で慣れた後(k ≥ 10)の場面と、その後に始めたリポジトリ B の始め(k ≤ 3、B の最初のセッションが
  A の 10 回目より後)の場面を組にし、B の始め − A の慣れた後 の差を、行為(commit・push)ごと・owned と self で出す。
  比べ(参考): 同じ人の A の始め(k ≤ 3)− A の慣れた後 の差(慣れの大きさ)。
  人を 1 票(組が複数なら人の中で平均)、人を単位の bootstrap(2000 回、seed 0)。
使ったデータ: humanmd_method.load() の入力、tool_calls_cond(repo_id)
出力: data/derived/repo_reset.csv
再現: humanmd_method.py と同じ前提で docker compose run --rm -T app python analyses/method/repo_reset.py
結果(2026-12-04): 両方そろう人は 18〜19 人だけ。B の始め − A の慣れた後: commit owned +5.8 [−15.4, 26.3]、push owned +7.7 [−14.9, 30.0]、
  push self −7.9 [−31.2, 15.2]。どれも区間が広く、慣れか経験全体かは分けられない。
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
s2 = ses.merge(rp, on="session_id").sort_values(["user_id", "repo_id", "st", "session_id"], kind="stable")
s2["k"] = s2.groupby(["user_id", "repo_id"]).cumcount() + 1
t = t.merge(s2[["session_id", "repo_id", "k"]], on="session_id")
t10 = s2[s2.k == 10].set_index(["user_id", "repo_id"]).st          # A の 10 回目の時刻
first = s2[s2.k == 1].set_index(["user_id", "repo_id"]).st          # B の最初の時刻
rng = np.random.default_rng(0)
rows = []
for act in ["commit", "push"]:
    d = t[t.A == act]
    for col in ["owned", "self"]:
        res = []
        for (u, a), st10 in t10.items():
            late_a = d[(d.user_id == u) & (d.repo_id == a) & (d.k >= 10)][col]
            early_a = d[(d.user_id == u) & (d.repo_id == a) & (d.k <= 3)][col]
            if len(late_a) == 0:
                continue
            bs_ = [b for (uu, b), st1 in first.items() if uu == u and b != a and st1 > st10]
            early_b = d[(d.user_id == u) & d.repo_id.isin(bs_) & (d.k <= 3)][col]
            if len(early_b) == 0:
                continue
            res.append(dict(user_id=u, repo_a=a, late_a=late_a.mean(), early_b=early_b.mean(),
                            early_a=early_a.mean() if len(early_a) else np.nan))
        R = pd.DataFrame(res)
        if len(R) == 0:
            continue
        pu = R.groupby("user_id")[["late_a", "early_b", "early_a"]].mean()
        for name, x, y in [("B の始め − A の慣れた後", "early_b", "late_a"), ("A の始め − A の慣れた後(参考)", "early_a", "late_a")]:
            q = pu[[x, y]].dropna()
            dd = (q[x] - q[y]).to_numpy()
            bs = [rng.choice(dd, len(dd)).mean() for _ in range(2000)]
            rows.append(dict(act=act, y=col, contrast=name, users=len(q), a=q[x].mean() * 100, b=q[y].mean() * 100,
                             diff=dd.mean() * 100, lo=np.percentile(bs, 2.5) * 100, hi=np.percentile(bs, 97.5) * 100))
O = pd.DataFrame(rows)
O.to_csv("data/derived/repo_reset.csv", index=False)
pd.set_option("display.width", 200)
print("新しいリポジトリの始めで人が持つ割合は戻るか(%、差は pt、人の平均):")
print(O.round(1).to_string(index=False))

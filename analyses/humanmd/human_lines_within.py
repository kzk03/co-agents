"""M5: 止めたセッションで人が書いた行の割合が高いのは、人の違いやセッションの長さのせいではないか。
同じ人の中で、止めた場面のあるセッションと無いセッションの「人が書いた行の割合」を比べる(両方ある人だけ)。
セッションの長さ(呼び出し数)を 3 段に分けて、同じ段の中でも比べる。
出力: data/derived/human_lines_within.csv
実行: docker compose run --rm -T app python analyses/humanmd/human_lines_within.py
"""
import duckdb
import numpy as np
import pandas as pd

s = duckdb.sql("""select s.session_id, coalesce(s.user_id, 'repo:' || s.repo_id) user_id, s.human_added, s.human_modified, s.agent_lines
                  from 'data/swe-chat/sessions.parquet' s join 'data/swe-chat/repositories.parquet' r using (repo_id)
                  where s.agent = 'Claude Code' and r.url not like '%/entireio/cli'""").df()
n = duckdb.sql("select session_id, count(*) calls from 'data/derived/tool_calls_cond.parquet' group by 1").df()
s = s.merge(n, on="session_id")
s["human"] = s.human_added.fillna(0) + s.human_modified.fillna(0)
s["tot"] = s.human + s.agent_lines.fillna(0)
s = s[s.tot > 0].copy()
s["share"] = s.human / s.tot
v = pd.read_parquet("data/derived/veto_labels.parquet", columns=["session_id", "label_k3", "is_entireio"])
stopped = set(v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外")].session_id)
s["stopped"] = s.session_id.isin(stopped)
s["len"] = pd.qcut(s.calls, 3, labels=["短い", "中くらい", "長い"])
both = s.groupby("user_id").stopped.agg(lambda x: x.any() and (~x).any())
w = s[s.user_id.map(both)]
per = w.groupby(["user_id", "stopped"]).share.mean().unstack()
d = (per[True] - per[False])
rng = np.random.default_rng(9)
bs = [d.sample(len(d), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)]
print(f"両方のセッションがある人 {len(per)} 人: 人が書いた行の割合(人ごとの平均の平均) 止めた {per[True].mean():.3f} / 止めていない {per[False].mean():.3f}"
      f"、差 {d.mean():+.3f} [{np.percentile(bs, 2.5):+.3f}, {np.percentile(bs, 97.5):+.3f}]")
lv = w.groupby(["len", "stopped"], observed=True).share.agg(["mean", "size"]).unstack()
print("\nセッションの長さごと(両方ある人のセッション):")
print(lv.round(3).to_string())
pd.DataFrame({"止めた": per[True], "止めていない": per[False]}).to_csv("data/derived/human_lines_within.csv")

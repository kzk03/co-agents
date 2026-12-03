"""DDD2: 人ごとに、commit を自分で持つ人はどれくらいいるか(黙って持っている判断の人数)。
commit が起きたセッションが 5 以上の人について、「人が自分で commit した」セッションの割合(self_commit.py と同じ判定)で分ける:
  ほぼ自分で(80% 以上)/ 混ぜる / ほぼエージェントに任せる(20% 以下)
それぞれで、エージェントの commit を止めたことがある人の割合と、エージェントに commit させた回数あたりの止める率も出す。
出力: data/derived/self_commit_users.csv
実行: docker compose run --rm -T app python analyses/humanmd/self_commit_users.py
"""
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from self_commit import sessions  # noqa: E402

con = duckdb.connect()
s = sessions(con)  # lib/self_commit.py
u = s.groupby("user_id").agg(セッション=("self", "size"), 自分で=("self", "mean"), 呼んだ=("n", "sum"), 止めた=("v", "sum"))
u = u[u.セッション >= 5]
u["型"] = pd.cut(u.自分で, [-0.01, 0.2, 0.8, 1.0], labels=["ほぼ任せる(20%以下)", "混ぜる", "ほぼ自分で(80%以上)"])
t = u.groupby("型", observed=True).agg(人数=("自分で", "size"), 止めたことがある=("止めた", lambda x: round((x > 0).mean() * 100, 1)),
                                      エージェントのcommit=("呼んだ", "sum"), 止めた=("止めた", "sum"))
t["止める率(‰)"] = (1000 * t.止めた / t.エージェントのcommit).round(2)
t.to_csv("data/derived/self_commit_users.csv")
print(f"commit が起きたセッションが 5 以上の人 {len(u)} 人")
print(t.to_string())

"""DDD3: エージェントが働いた commit の中で、人が自分で書いた(エージェントが一度も書いていない)ファイルはどの種類か。
commits.file_attribution のファイルごとの書き手(pipeline/file_attr.py)を使う。
  対象の commit: エージェントが書いたファイル(agent_only・mixed)が 1 つ以上ある commit(エージェントが働いた commit)
  人だけ = human_only(エージェントが Write・Edit していない。エージェントのコマンドが作ったファイルも入りうるので、lock ファイル等は除く)
1. ファイルの種類(lib/fine_keys.file_key)ごとの人だけの割合
2. 人ごと: ある種類のファイルを 5 回以上 commit し、その 80% 以上が人だけ、のような (人, 種類) の数
出力: data/derived/self_files.csv, self_files_users.csv
実行: docker compose run --rm -T app python analyses/humanmd/self_files.py
"""
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from fine_keys import file_key  # noqa: E402

GEN = r"(?i)(\.lock|-lock\.json|-lock\.yaml|\.sum|\.min\.(js|css)|\.map|\.snap|\.pyc|/dist/|/build/|node_modules/|\.(png|jpe?g|gif|ico|svg|pdf|woff2?|ttf))$|/dist/|/build/|node_modules/|__pycache__"
d = duckdb.sql(f"""with a as (select * from 'data/derived/file_attr.parquet' where attr is not null and not regexp_matches(path, '{GEN}')),
                     w as (select distinct commit_sha from a where attr in ('agent_only', 'mixed'))
                   select a.* from a join w using (commit_sha)""").df()
d = d[~d.repo_id.fillna("").str.contains("entireio/cli")]
d["kind"] = d.path.map(file_key).str.replace(r"^ソース\..*", "ソース", regex=True)
d["human"] = d.attr == "human_only"
t = d.groupby("kind").agg(ファイル=("human", "size"), 人数=("user_id", "nunique"), 人だけ=("human", "mean"))
t["人だけ"] = (t.人だけ * 100).round(1)
pu = d.groupby(["kind", "user_id"]).human.mean().groupby("kind").mean() * 100
t["1 人 1 票"] = pu.round(1)
t = t[t.ファイル >= 200].sort_values("人だけ", ascending=False)
t.to_csv("data/derived/self_files.csv")
pd.set_option("display.width", 200)
print(f"エージェントが働いた commit {d.commit_sha.nunique()} 件のファイル {len(d)} 行(生成物を除く)")
print("ファイルの種類ごとの、人だけで書かれた割合(%)")
print(t.to_string())
u = d.groupby(["user_id", "kind"]).agg(n=("human", "size"), h=("human", "mean")).reset_index()
u = u[u.n >= 5]
u["持つ"] = u.h >= 0.8
uu = u.groupby("kind").agg(人数=("n", "size"), 自分で持つ人=("持つ", "sum")).query("人数 >= 10")
uu["割合"] = (100 * uu.自分で持つ人 / uu.人数).round(1)
uu = uu.sort_values("割合", ascending=False)
uu.to_csv("data/derived/self_files_users.csv")
print("\n(人, 種類) で 5 回以上 commit した組のうち、80% 以上を人だけで書いている組")
print(uu.to_string())
print(f"\n少なくとも 1 つの種類を自分で持つ人: {u[u.持つ].user_id.nunique()} / {u.user_id.nunique()} 人")

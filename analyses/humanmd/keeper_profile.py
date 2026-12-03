"""DDD4: commit を自分で持つ人は、ほかの行為でも止めやすいか(人の型として「手放さない人」がいるか)。
self_commit_users.py と同じ 3 つの型(ほぼ自分で / 混ぜる / ほぼ任せる)ごとに、commit 以外の行為の止める率と中断の率を、
人ごとの率の平均(1 人 1 票、その行為を 10 回以上呼んだ人)で比べる。
出力: data/derived/keeper_profile.csv
実行: docker compose run --rm -T app python analyses/humanmd/keeper_profile.py
"""
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from self_commit import sessions  # noqa: E402

con = duckdb.connect()
s = sessions(con)
u = s.groupby("user_id").agg(n=("self", "size"), h=("self", "mean"))
u = u[u.n >= 5]
u["型"] = pd.cut(u.h, [-0.01, 0.2, 0.8, 1.0], labels=["ほぼ任せる", "混ぜる", "ほぼ自分で"]).astype(str)
c = con.sql("""select user_id, action, outcome = 'rejected' rej, outcome = 'interrupted' itr from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and action in ('git_push','gh_pr_create','delete','run','test_build','file_edit','subagent','pkg_install','network')""").df()
c = c[c.user_id.isin(u.index)]
pa = c.groupby(["user_id", "action"]).agg(n=("rej", "size"), r=("rej", "mean"), i=("itr", "mean")).reset_index()
pa = pa[pa.n >= 10]
pa["型"] = pa.user_id.map(u.型)
t = pa.groupby(["action", "型"]).agg(人数=("n", "size"), 拒否=("r", "mean"), 中断=("i", "mean"))
t[["拒否", "中断"]] = (t[["拒否", "中断"]] * 1000).round(2)
t = t.unstack("型")
allp = pa.groupby("型").agg(人数=("user_id", "nunique"), 拒否=("r", "mean"), 中断=("i", "mean"))
allp[["拒否", "中断"]] = (allp[["拒否", "中断"]] * 1000).round(2)
t.to_csv("data/derived/keeper_profile.csv")
pd.set_option("display.width", 250)
print("commit 以外の行為の、人ごとの拒否・中断の率の平均(‰、1 人 1 票、10 回以上呼んだ人)")
print(t.to_string())
print("\n行為をまとめて(人 × 行為 の平均)")
print(allp.to_string())
# 権限モードをそろえる: 型ごとの、モードが分かる呼び出しのうち default・acceptEdits(確認画面が出うる)の割合と、モードごとの拒否の率
m = con.sql("""select user_id, perm_mode, outcome = 'rejected' rej from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and perm_mode is not null and action not in ('plan_approval','question','git_commit')""").df()
m = m[m.user_id.isin(u.index)]
m["型"] = m.user_id.map(u.型)
m["確認が出うる"] = m.perm_mode.isin(["default", "acceptEdits"])
print("\n型ごとの、モードが分かる呼び出しのうち default・acceptEdits の割合(%)")
print((m.groupby("型").確認が出うる.mean() * 100).round(1).to_string())
pm = m.groupby(["型", "確認が出うる", "user_id"]).agg(n=("rej", "size"), r=("rej", "mean")).reset_index()
pm = pm[pm.n >= 20]
print("\nモードをそろえた、人ごとの拒否の率の平均(‰、20 回以上の人)")
print(pm.groupby(["確認が出うる", "型"]).agg(人数=("r", "size"), 拒否=("r", lambda x: round(x.mean() * 1000, 2))).to_string())

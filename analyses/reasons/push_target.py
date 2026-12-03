"""CCC3: push の止める率は、main への push・強制 push で違うか。ブランチの前提(「ブランチで作業して」)で止めたのは main への push か。
1 人 1 票(人ごとの率の平均)も出す。
出力: data/derived/push_target.csv
実行: docker compose run --rm -T app python analyses/reasons/push_target.py
"""
import re

import duckdb
import pandas as pd

c = duckdb.sql("""select user_id, push_main, push_force, outcome in ('rejected','interrupted') v
                  from 'data/derived/tool_calls_cond.parquet' where not is_entireio and action = 'git_push'""").df()
c["先"] = c.push_main.map({True: "main へ", False: "ほかのブランチへ"}).fillna("不明")
c.loc[c.push_force.fillna(False).astype(bool), "先"] = c["先"] + "(強制)"
t = c.groupby("先").agg(呼び出し=("v", "size"), 止めた=("v", "sum"), 人数=("user_id", "nunique"))
t["止める率(‰)"] = (1000 * t.止めた / t.呼び出し).round(2)
pu = c.groupby(["先", "user_id"]).v.mean().groupby("先").mean() * 1000
t["1 人 1 票(‰)"] = pu.round(2)
t.to_csv("data/derived/push_target.csv")
print(t.to_string())
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外") & (v.act == "git_push")]
v = v.assign(branch=v.reason_text.fillna("").str.contains(r"(?i)\bbranch|worktree|ブランチ"))
print("\nブランチの前提で止めた push の先:", v[v.branch].push_main.value_counts(dropna=False).to_dict(),
      " / ほかの理由:", v[~v.branch].push_main.value_counts(dropna=False).to_dict())

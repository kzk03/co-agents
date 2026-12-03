"""PP1: AIDev(チームのリポジトリで、エージェントが作った PR)の下調べ。エージェントごとの、PR の行方とレビューの判断。
  マージされた / マージされずに閉じた / 開いたまま、人のレビューで「変更を求める(CHANGES_REQUESTED)」が付いた割合、承認(APPROVED)の割合。
SWE-chat(作業中の判断)と違い、PR の後の判断(マージするかどうか)を見る補助のデータ。
出力: data/derived/aidev_pr_outcomes.csv
実行: docker compose run --rm -T app python analyses/aidev/pr_outcomes.py
"""
import duckdb
import pandas as pd

p = duckdb.sql("""select id, agent, state, merged_at, repo_id from 'data/aidev/pull_request.parquet'""").df()
p["行方"] = p.apply(lambda r: "マージ" if isinstance(r.merged_at, str) and r.merged_at else ("閉じた(マージなし)" if r.state == "closed" else "開いたまま"), axis=1)
rv = duckdb.sql("""select pr_id, upper(state) st, user_type from 'data/aidev/pr_reviews.parquet'""").df()
hum = rv[rv.user_type.fillna("").str.lower() != "bot"]
ch = set(hum[hum.st == "CHANGES_REQUESTED"].pr_id)
ap = set(hum[hum.st == "APPROVED"].pr_id)
anyr = set(hum.pr_id)
p["人のレビューあり"] = p.id.isin(anyr)
p["変更を求めた"] = p.id.isin(ch)
p["承認"] = p.id.isin(ap)
t = pd.crosstab(p.agent, p.行方, normalize="index").mul(100).round(1)
t["PR"] = p.agent.value_counts()
t["人のレビューあり(%)"] = (p.groupby("agent").人のレビューあり.mean() * 100).round(1)
t["変更を求めた(%)"] = (p.groupby("agent").変更を求めた.mean() * 100).round(1)
t["承認(%)"] = (p.groupby("agent").承認.mean() * 100).round(1)
t.to_csv("data/derived/aidev_pr_outcomes.csv")
pd.set_option("display.width", 220)
print(t.sort_values("PR", ascending=False).to_string())
print(f"\n全体: PR {len(p):,}、リポジトリ {p.repo_id.nunique():,}。マージ {(p.行方 == 'マージ').mean():.0%}、閉じた(マージなし){(p.行方 == '閉じた(マージなし)').mean():.0%}")

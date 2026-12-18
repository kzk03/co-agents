"""git の操作を指した判断を書き出す(読んで向きを付ける用)。出力 data/derived/audit_samples/git_direction.tsv"""
import duckdb
import pandas as pd

a = pd.read_parquet("data/derived/triples_judgments_all.parquet")
s2r = duckdb.sql("select session_id, any_value(repo_id) repo_id from 'data/derived/tool_calls_cond.parquet' group by 1").df()
a = a.merge(s2r, on="session_id", how="left")
rows = []
for i, r in enumerate(a.itertuples()):
    ops = sorted({x[1:].split()[1] for x in r.an if x[1:3] == "S:" and x[3:].startswith("git ") and len(x[1:].split()) > 1})
    if ops:
        sides = sorted({x[0] for x in r.an if x[3:].startswith("git ")})
        rows.append(dict(i=i, user_id=r.user_id, repo_id=r.repo_id, source=r.source, ops=",".join(ops), sides="".join(sides),
                         words=str(r.norm_reason)[:300].replace("\t", " ").replace("\n", " / "),
                         rej=str(r.rej_cmd)[:160].replace("\n", " "), acc=str(r.acc_cmd)[:160].replace("\n", " "), dir=""))
d = pd.DataFrame(rows)
d.to_csv("data/derived/audit_samples/git_direction.tsv", sep="\t", index=False)
print(len(d), d.user_id.nunique(), d.repo_id.nunique())
print(d.ops.str.split(",").explode().value_counts().to_string())

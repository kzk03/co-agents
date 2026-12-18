"""案 L の 4:規則に背いたと数えた場面(読み込むエージェント・規則の後・Y を使った)を 20 件読む(精度)(2026-12-15、トラック 2)。
Bash のコマンドの中で Y が出た箇所の前後 80 文字を書き出す。判定は worklog に書く。
出力: data/derived/audit_samples/storyB_t2_rule_violations20.tsv
再現: comply.py の後に docker compose run --rm -T app python analyses/storyB_t2_rules/audit.py
"""
import duckdb
import pandas as pd

U = pd.read_parquet("data/derived/storyB_t2_rule_use.parquet")
R = pd.read_parquet("data/derived/storyB_t2_rules.parquet")
v = U[(U.loads == True) & (U.after == True) & (U.ny > 0)].sample(20, random_state=0)  # noqa: E712
sids = "','".join(v.session_id)
b = duckdb.sql(f"select session_id, command from 'data/derived/tool_calls_cond.parquet' where tool_name='Bash' and session_id in ('{sids}')").df()
rows = []
for r in v.itertuples():
    snip = ""
    for c in b[b.session_id == r.session_id].command.dropna():
        t = c.replace(r.X, "\0") if r.Y in r.X else c
        i = t.find(r.Y)
        if i >= 0:
            snip = c[max(0, i - 80): i + len(r.Y) + 80].replace("\n", " ")
            break
    rows.append(dict(repo=r.repo_id, file=r.file, X=r.X, Y=r.Y, nx=r.nx, ny=r.ny, where="Bash" if snip else "編集", snip=snip))
pd.DataFrame(rows).to_csv("data/derived/audit_samples/storyB_t2_rule_violations20.tsv", sep="\t", index=False)
for i, r in enumerate(rows):
    print(i, r["repo"][:25], "|", r["X"][:25], "←", r["Y"][:25], f"x{r['nx']} y{r['ny']}", r["where"], "|", r["snip"][:200])

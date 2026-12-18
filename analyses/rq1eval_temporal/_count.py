"""下見:後のセッションの止め(Bash)のうち、同じ人 × repo の前のセッションに言葉つきの止めがあるもの。"""
import duckdb
c = duckdb.connect(); c.sql("set enable_progress_bar=false")
v = c.sql("""select session_id, tool_call_id, user_id, lower(repo_id) r, ts, tool_name, command, feedback from 'data/derived/veto_labels.parquet'
             where not is_entireio and ts is not null""").df().sort_values("ts")
v["fb"] = v.feedback.fillna("").str.strip().str.len() > 0
rows = []
for (u, r), g in v.groupby(["user_id", "r"]):
    for x in g[g.tool_name == "Bash"].itertuples():
        prior = g[(g.ts < x.ts) & (g.session_id != x.session_id)]
        rows.append((u, r, x.session_id, len(prior), prior.fb.sum(), prior.session_id.nunique()))
import pandas as pd
d = pd.DataFrame(rows, columns=["u", "r", "s", "n_prior", "n_prior_fb", "n_prior_sess"])
for k in [1, 3]:
    q = d[d.n_prior_fb >= k]
    print(f"前のセッションに言葉つきの止め {k} 以上: 後の Bash の止め {len(q)}・人 {q.u.nunique()}・セッション {q.s.nunique()}")
q = d[d.n_prior_fb >= 1]
print("前の言葉つきの止めの数 中央", q.n_prior_fb.median(), "90%", q.n_prior_fb.quantile(.9))

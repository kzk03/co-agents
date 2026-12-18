"""下見(主張にしない):言葉が名指しした旧の部品が、止めの後にまた使われたとき人にまた止められる率を、名指ししなかった部品と比べられるか。
件数を見るだけ。結果は worklog 2026-12-18「名指しした部品の止め直し(下見)」。
再現: docker compose run --rm -T app python analyses/rq1eval_restop/_feasibility.py
"""
import sys, duckdb, pandas as pd
sys.path.insert(0, "analyses/rq1eval_parts")
from parts import cmd_parts
p = pd.read_parquet("data/derived/rq1eval_parts_pairs.parquet")
p = p[p.stage > 0].copy(); p["repo_l"] = p.repo_id.str.lower()
c = duckdb.connect(); c.sql("set enable_progress_bar=false")
c.register("mm", p[["user_id", "repo_l"]].drop_duplicates())
tc = c.sql("""select t.session_id, t.user_id, lower(t.repo_id) as repo_l, t.timestamp as ts, t.tool_call_id, t.command
              from 'data/derived/tool_calls_cond.parquet' t join mm on t.user_id=mm.user_id and lower(t.repo_id)=mm.repo_l
              where not t.is_entireio and t.tool_name='Bash' and t.timestamp is not null""").df().drop_duplicates(["session_id","tool_call_id"])
tc["ts"] = pd.to_datetime(tc.ts, utc=True).dt.tz_localize(None)
tc["P"] = tc.command.map(cmd_parts)
rej = c.sql("select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'").df()
rs = set(zip(rej.session_id, rej.tool_call_id))
tc["stop"] = [(a, b) in rs for a, b in zip(tc.session_id, tc.tool_call_id)]
print("calls", len(tc), "stop rate", tc.stop.mean())
out = []
for r in p.itertuples():
    g = tc[(tc.user_id == r.user_id) & (tc.repo_l == r.repo_l) & (tc.tool_call_id != r.tool_call_id)]
    g = g.assign(post=g.ts > r.ts, same=g.session_id == r.session_id)
    for side, L in [("named", r.anchor), ("unnamed", r.ctrl)]:
        for x in L:
            v = x[1:]
            h = g[g.P.map(lambda P: v in P)]
            out.append(dict(pid=r.Index, user=r.user_id, side=side, role=x[0], n_pre=(~h.post).sum(), s_pre=h[~h.post].stop.sum(),
                            n_post=h.post.sum(), s_post=h[h.post].stop.sum(), n_post_other=(h.post & ~h.same).sum(), s_post_other=h[h.post & ~h.same].stop.sum()))
o = pd.DataFrame(out)
print(o.groupby(["side", "role"])[["n_pre", "s_pre", "n_post", "s_post", "n_post_other", "s_post_other"]].sum())
print(o.groupby(["side","role"]).pid.nunique())

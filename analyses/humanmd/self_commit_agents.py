"""DDD20: 「commit は人がやる」は Claude Code 以外のエージェント(Codex・OpenCode)でも見えるか(主張 20 の広げ)。
すべてのエージェントのセッションについて、エージェントの道具の呼び出し(tool_use の command・tool_input_json)に git commit が入っていれば
「エージェントが commit した」とする(結果は見ない。Claude Code の判定 lib/self_commit.py は結果が ok のものだけなので、少しずれる)。
checkpoint ごとに、結びつくどのセッションでもエージェントが commit しておらず、commit に bot・エージェントの印も無ければ人の commit。
エージェントごとに: commit が起きたセッションのうち人が自分で commit した割合、commit が起きたセッション 5 以上の人のうち 80% 以上を自分でやる人の数。
出力: data/derived/self_commit_agents.csv
実行: docker compose run --rm -T app python analyses/humanmd/self_commit_agents.py
"""
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from self_commit import BOT  # noqa: E402

con = duckdb.connect()
s = con.sql("""select session_id, any_value(agent) agent, any_value(user_id) user_id from 'data/swe-chat/sessions.parquet' group by 1""").df()
ac = con.sql("""select distinct session_id from 'data/swe-chat/conversations.parquet'
                where turn_type = 'tool_use' and (command ilike '%git commit%' or tool_input_json ilike '%git commit%')""").df().session_id
s["agent_commit"] = s.session_id.isin(ac)
cp = con.sql("""select checkpoint_pk, unnest(from_json(session_pks, '["VARCHAR"]')) session_id from 'data/swe-chat/checkpoints.parquet' where commit_count > 0""").df()
cp = cp.merge(s[["session_id", "agent_commit"]], on="session_id", how="left")
marked = set(con.sql(f"""select distinct checkpoint_pk from 'data/swe-chat/commits.parquet'
                         where regexp_matches(coalesce(author_name, '') || ' ' || coalesce(commit_message, ''), '{BOT}')""").df().checkpoint_pk)
g = cp.groupby("checkpoint_pk").agg(unknown=("agent_commit", lambda x: x.isna().any()), agent=("agent_commit", lambda x: x.fillna(False).any()))
human = g[~g.unknown & ~g.agent & ~g.index.isin(marked)].index
hs = set(cp[cp.checkpoint_pk.isin(human)].session_id)
s["human_cp"] = s.session_id.isin(hs)
s = s[s.human_cp | s.agent_commit].copy()
s["self"] = s.human_cp & ~s.agent_commit
rows = []
for a, d in s.groupby("agent"):
    u = d.groupby("user_id").agg(n=("self", "size"), h=("self", "mean"))
    u = u[u.n >= 5]
    rows.append(dict(エージェント=a, commitが起きたセッション=len(d), 人が自分で=round(d.self.mean() * 100, 1), 人数_5以上=len(u), 自分で持つ人=int((u.h >= 0.8).sum())))
r = pd.DataFrame(rows).sort_values("commitが起きたセッション", ascending=False)
r = r[r.commitが起きたセッション >= 50]
r.to_csv("data/derived/self_commit_agents.csv", index=False)
print("エージェントごとの、人が自分で commit したセッションの割合(%)と、commit を自分で持つ人")
print(r.to_string(index=False))

# 同じ人の中: Claude Code とほかのエージェントの両方で commit が起きたセッションが 3 以上ある人
w = s.groupby(["user_id", "agent"]).agg(n=("self", "size"), h=("self", "mean")).reset_index()
w = w[w.n >= 3]
cc = w[w.agent == "Claude Code"].set_index("user_id")
oth = w[w.agent != "Claude Code"]
m = oth.merge(cc[["h"]].rename(columns={"h": "h_cc"}), left_on="user_id", right_index=True)
print(f"\n同じ人の中(Claude Code とほかのエージェントの両方で 3 セッション以上、{m.user_id.nunique()} 人・{len(m)} 組)")
if len(m):
    m = m.assign(差=(m.h - m.h_cc) * 100)
    print(m.groupby("agent").agg(人数=("user_id", "size"), ほか=("h", lambda x: round(x.mean() * 100, 1)), ClaudeCode=("h_cc", lambda x: round(x.mean() * 100, 1)), 差=("差", lambda x: round(x.mean(), 1))).to_string())

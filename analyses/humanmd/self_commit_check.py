"""DDD7: 「人が自分で commit した」が、別のエージェントや自動の commit ではないかの確かめ。
1. 人の commit の checkpoint に結びつく commit の作者名・メッセージに、bot・エージェントの印(bot / github-actions / copilot / codex / cursor /
   Co-Authored-By: Claude / Generated with)がある割合
2. commit を自分で持つ人(lib/self_commit.py の型)のリポジトリに、Claude Code 以外のエージェントのセッションがある割合
出力: 標準出力のみ
実行: docker compose run --rm -T app python analyses/humanmd/self_commit_check.py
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
selfs = s[s.self].session_id
con.register("hk", pd.DataFrame({"checkpoint_pk": s.attrs["human_checkpoints"]}))
cm = con.sql("""with cp as (select checkpoint_pk, unnest(from_json(session_pks, '["VARCHAR"]')) session_id from 'data/swe-chat/checkpoints.parquet'),
                     k as (select distinct checkpoint_pk from hk)
                select c.commit_sha, c.author_name, c.commit_message from 'data/swe-chat/commits.parquet' c join k using (checkpoint_pk)""").df().drop_duplicates("commit_sha")
BOT = r"(?i)\bbot\b|\[bot\]|github-actions|copilot|codex|cursor|co-authored-by:\s*claude|generated with \[?claude|claude code"
cm["bot"] = (cm.author_name.fillna("") + " " + cm.commit_message.fillna("")).str.contains(BOT)
print(f"人の commit とした commit {len(cm)} 件のうち、bot・エージェントの印がある {cm.bot.mean() * 100:.1f}%")
print("  印の例:", cm[cm.bot].commit_message.fillna("").str.extract("(?i)(" + BOT[4:] + ")")[0].str.lower().value_counts().head(6).to_dict())
ag = con.sql("""select s.user_id, s.agent from 'data/swe-chat/sessions.parquet' s""").df()
other = ag[ag.agent != "Claude Code"].groupby("user_id").agent.agg(lambda x: sorted(set(x)))
u["ほかのエージェントも使う"] = u.index.isin(other.index)
print("\n型ごとの、Claude Code 以外のエージェントのセッションもある人の割合(%)")
print((u.groupby("型").ほかのエージェントも使う.agg(["size", "mean"]).assign(mean=lambda x: (x["mean"] * 100).round(1))).to_string())
print("  ほぼ自分での人が使うほかのエージェント:", other.reindex(u[u.型 == "ほぼ自分で"].index).dropna().explode().value_counts().to_dict())

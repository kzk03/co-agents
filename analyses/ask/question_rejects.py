"""Y1: 質問ツール(AskUserQuestion)の拒否 = エージェントの問いに、人が答えるのを断った場面。
件数、拒否の後の人の発話の型、例。
出力: data/derived/question_rejects.csv
実行: docker compose run --rm -T app python analyses/ask/question_rejects.py
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from reason_words import RX  # noqa: E402

C = "'data/swe-chat/conversations.parquet'"
q = duckdb.sql("""select session_id, turn_number t, outcome, feedback from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and action = 'question'""").df()
q["rej"] = q.outcome.isin(["rejected", "interrupted"])
print(f"質問ツール {len(q):,} 件、拒否 {int(q.rej.sum())} 件({q.rej.mean():.1%})、理由の文を添えた {int((q.rej & q.feedback.notna()).sum())}")
up = duckdb.sql(f"""select session_id, turn_number t, left(content, 1000) content from {C}
                    where agent = 'Claude Code' and turn_type = 'user_prompt'
                      and content not like '[Request interrupted%' and content not like '<%'""").df().sort_values("t")
r = pd.merge_asof(q[q.rej].sort_values("t"), up.rename(columns={"t": "t_n", "content": "next"}), left_on="t", right_on="t_n",
                  by="session_id", direction="forward", allow_exact_matches=False)
r["text"] = np.where(r.feedback.fillna("").str.strip() != "", r.feedback, r.next).astype(str)
types = {k: round(r.text.map(lambda s: bool(rx.search(s))).mean() * 100, 1) for k, rx in RX.items()}
print("理由の文の型(%):", dict(sorted(types.items(), key=lambda kv: -kv[1])))
r[["session_id", "t", "text"]].to_csv("data/derived/question_rejects.csv", index=False)
for t in r[r.text.str.len().between(10, 140)].text.sample(8, random_state=3):
    print("  ", repr(re.sub(r"\s+", " ", t))[:130])

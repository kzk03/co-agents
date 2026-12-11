"""CCC5 の確かめ: 「並行」と数えた場面を 20 件読める形にする。

ねらい: 直前 5 分に同じ人の別セッションの呼び出しがある、と数えた場面が、本当に「1 人が複数のエージェントを
同時に動かしている」場面か(記録の分かれ・自動の走り・別人の取り違えでないか)を目で確かめる。

やり方: parallel_calls.parquet の conc_back_5 >= 1 の呼び出しから、tool_call_id で並べてから random_state=0 で 20 件。
各件について、その時刻の前後 5 分に動いていたセッションごとに、リポジトリ・ブランチ・直前の人の発話・そのとき呼んでいた道具を出す。
出力: data/derived/audit_samples/parallel_2026-12-08.csv(読んだ判断は judge 列に手で書く)
実行: docker compose run --rm -T app python analyses/parallel/parallel_audit.py
"""
import os
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from concurrency import _ns  # noqa: E402

OUT_DIR = os.environ.get("CCC5_OUT", "data/derived")
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
calls = pd.read_parquet(f"{OUT_DIR}/parallel_calls.parquet")
sess = con.sql("""select session_id, repo_id, branch, transcript_path from 'data/swe-chat/sessions.parquet'""").df()
sess = sess.set_index("session_id")
pr = con.sql("""select session_id, timestamp ts, left(replace(content, chr(10), ' '), 110) txt
                from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' and timestamp is not null
                  and content not like '[Request interrupted%' and content not like '<%'""").df()
prb = {s: (_ns(g.ts), g.txt.to_numpy()) for s, g in pr.sort_values("ts").groupby("session_id")}

cand = calls[(calls.conc_back_5 >= 1) & (~calls.user_inferred)].sort_values("tool_call_id")
samp = cand.sample(20, random_state=0)
WN = 5 * 60 * 10 ** 9
rows = []
for _, r in samp.iterrows():
    t = int(_ns(pd.Series([r.ts]))[0])
    near = calls[(calls.user_id == r.user_id) & (_ns(calls.ts) >= t - WN) & (_ns(calls.ts) <= t + WN)]
    for sid, g in near.groupby("session_id"):
        tsx, txt = prb.get(sid, (np.array([]), np.array([])))
        i = np.searchsorted(tsx, t, "right") - 1
        rows.append(dict(件=r.tool_call_id, 人=r.user_id, 時刻=r.ts, 着目=sid == r.session_id,
                         セッション=sid, リポジトリ=sess.repo_id.get(sid), ブランチ=sess.branch.get(sid),
                         記録=sess.transcript_path.get(sid),
                         窓の中の呼び出し=len(g), 行為=",".join(g.action.value_counts().index[:3]),
                         直前の人の発話=(txt[i] if i >= 0 and len(txt) else ""), judge=""))
out = pd.DataFrame(rows).sort_values(["件", "着目"], ascending=[True, False])
os.makedirs(f"{OUT_DIR}/audit_samples", exist_ok=True)
out.to_csv(f"{OUT_DIR}/audit_samples/parallel_2026-12-08.csv", index=False)
print(f"件 {out.件.nunique()}・行 {len(out)} → {OUT_DIR}/audit_samples/parallel_2026-12-08.csv", flush=True)
print(out.groupby("件").size().describe().to_string(), flush=True)

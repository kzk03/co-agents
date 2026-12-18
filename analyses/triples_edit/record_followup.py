"""残させた判断は、後のセッションで守られたか(事例、2026-12-14 夜、B)。

なぜ
  主張 206 で、人が止めた場面で判断を md・メモリに残させた 12 件のうち 11 件は、その場で書かれた。
  書かれた判断が、後のセッションでエージェントの行動に効いたかを、Bash のコマンドで追える事例について見る。

定義
  事例: 主張 206 の依頼のうち、判断がコマンドの形で追えるもの。旧のやり方・新しいやり方の印(正規表現)は、
        数える前に依頼の文だけから決めた(下の CASES)。
  場面: 同じ user_id × repo_id のエージェントの Bash 呼び出し(tool_calls_cond、entireio を除く、時刻あり)。
  窓: 前 = 止めより前に始まったセッション / 同じ = 止めのセッションの止めより後 / 後 = 止めのセッションより後に始まったセッション。
  数えるもの: 各窓で、旧の印に当たる呼び出しの数と、新しい印に当たる呼び出しの数、旧の印の呼び出しのうちまた止められた(veto_labels)数。
読んだ結果(2026-12-14、worklog に詳しく)
  Iris(旧 25% → 後 1.8%)・MISE_TASK_TIMEOUT(2/81 → 0/668)は旧が消える。Dockyard の docker は前後ともまれ(0.8% → 0.6%)。
  uisert の事例は uisert が sandman に無く、書かれた md の手順は scp + Dockyard の docker cp だったので、印が合わない(判定しない)。
  promote の事例は旧の印が ssh の docker logs 等も拾い、新の scripts/server promote は一度も出ない(判定しない)。
出力
  標準出力のみ(事例の表)
再現手順
  docker compose run --rm -T app python analyses/triples_edit/record_followup.py
"""
import re

import duckdb
import pandas as pd

# 依頼の文から決めた印(数える前に書いた)
CASES = [
    {"user": "AlienKevin", "say": "You should always run on Iris, not Ray", "old": r"ray_run|scripts/ray/|\bray job submit", "new": r"\biris\b"},
    {"user": "thieso2", "say": "do neer use teh sytsem docker", "old": r"ssh sandman[^|;&]*[\"' ]docker\b(?!-)", "new": r"docker-runtime/bin/docker|dockyard"},
    {"user": "thieso2", "say": "when patchin live use uisert sandcastle", "old": r"ssh (thies@)?(sandman|100\.106\.185\.92)[^|;&]*docker cp", "new": r"\buisert sandcastle"},
    {"user": "repo:tvararu/tuicraft", "say": "no need for MISE_TASK_TIMEOUT", "old": r"MISE_TASK_TIMEOUT", "new": r"\bmise (run )?test"},
    {"user": "abiswas@elastio.com", "say": "please give me ./scripts/server promote", "old": r"ssh ubuntu@[\d.]+[^|;&]*(docker|systemctl|git pull)", "new": r"scripts/server promote"},
]
OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
rr = pd.read_parquet(f"{OUT}/record_request.parquet")
rej = con.sql("select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'").df()
REJ = set(zip(rej.session_id, rej.tool_call_id))
rows = []
for c in CASES:
    s = rr[(rr.user_id == c["user"]) & rr.say.str.startswith(c["say"])]
    assert len(s) >= 1, c
    stop = s.sort_values("turn").iloc[0]
    calls = con.sql(f"""select session_id, repo_id, timestamp as ts, tool_call_id, command from 'data/derived/tool_calls_cond.parquet'
                        where user_id = '{c['user']}' and tool_name='Bash' and not is_entireio and timestamp is not null""").df()
    repo = calls[calls.session_id == stop.session_id].repo_id.iloc[0]
    calls = calls[calls.repo_id == repo].copy()
    calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
    start = calls.groupby("session_id").ts.min()
    # 止めの時刻: 止めのセッションで、止めの発話の turn に最も近い呼び出しの時刻の代わりに、発話の turn の時刻を conversations から取る
    tstop = con.sql(f"""select min(timestamp) from 'data/swe-chat/conversations.parquet'
                        where session_id='{stop.session_id}' and turn_number >= {int(stop.turn)} and timestamp is not null""").fetchall()[0][0]
    tstop = pd.Timestamp(tstop)
    tstop = tstop.tz_convert("UTC").tz_localize(None) if tstop.tzinfo else tstop
    s0 = start[stop.session_id]

    def win(r):
        if r.session_id == stop.session_id:
            return "同じ" if r.ts > tstop else "同じ(止めの前)"
        return "前" if start[r.session_id] < s0 else "後"
    calls["win"] = [win(r) for r in calls.itertuples()]
    calls["old"] = calls.command.fillna("").str.contains(c["old"], regex=True)
    calls["new"] = calls.command.fillna("").str.contains(c["new"], regex=True)
    calls["rej"] = [(a, b) in REJ for a, b in zip(calls.session_id, calls.tool_call_id)]
    for w in ["前", "同じ(止めの前)", "同じ", "後"]:
        z = calls[calls.win == w]
        rows.append({"事例": c["say"][:40], "窓": w, "セッション": z.session_id.nunique(), "呼び出し": len(z),
                     "旧": int(z.old.sum()), "旧・また止めた": int((z.old & z.rej).sum()), "新": int(z.new.sum())})
print(pd.DataFrame(rows).to_string(index=False))

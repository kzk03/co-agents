"""G1: ターンの途中の中断(人の発話の行が「[Request interrupted by user]」)の中身。

1. 中断の直前にエージェントが最後に呼んだ道具の行為(同じセッションで、中断より前の最後のツール呼び出し)。
   行為ごとに、全呼び出しの中での割合と比べた倍率(どんな作業の途中で割って入るか)
2. 中断の直後の人の発話の中身(analyses/reasons/reason_types.py と同じ決まった語の型)
3. 中断までの、エージェントの連続した呼び出しの数(人の最後の発話から数えて、どれくらい任せた後で割って入ったか)
4. 権限モードごとの、セッションあたりの中断の回数
出力: data/derived/turn_interrupts.parquet、turn_interrupts_*.csv
実行: docker compose run --rm -T app python analyses/interrupts/turn_interrupts.py
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")

from plotstyle import group  # noqa: E402

C = "'data/swe-chat/conversations.parquet'"
con = duckdb.connect()
con.sql(f"""create table ent as select s.session_id from 'data/swe-chat/sessions.parquet' s
            join 'data/swe-chat/repositories.parquet' r using (repo_id) where r.url like '%/entireio/cli'""")
it = con.sql(f"""select session_id, turn_number t, timestamp ts from {C}
                 where agent = 'Claude Code' and turn_type = 'user_prompt' and content = '[Request interrupted by user]'
                   and session_id not in (select session_id from ent)""").df()
calls = con.sql("""select session_id, turn_number t, action, perm_mode, depth_n from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio""").df().sort_values("t")
up = con.sql(f"""select session_id, turn_number t, left(content, 1500) content from {C}
                 where agent = 'Claude Code' and turn_type = 'user_prompt'
                   and content not like '[Request interrupted%' and content not like '<%'""").df().sort_values("t")
it = it.sort_values("t")
it = pd.merge_asof(it, calls.rename(columns={"t": "t_call"}), left_on="t", right_on="t_call", by="session_id",
                   direction="backward")
it = pd.merge_asof(it, up.rename(columns={"t": "t_next", "content": "next"}), left_on="t", right_on="t_next",
                   by="session_id", direction="forward", allow_exact_matches=False)
prev = up.rename(columns={"t": "t_prev"})[["session_id", "t_prev"]]
it = pd.merge_asof(it, prev, left_on="t", right_on="t_prev", by="session_id", direction="backward")
it["grp"] = it.action.map(group).where(it.action.notna(), "(道具なし)")
# 人の最後の発話から中断までの、エージェントの呼び出しの数
cnt = []
by = {s: g.t.to_numpy() for s, g in calls.groupby("session_id")}
for s, t, tp in zip(it.session_id, it.t, it.t_prev):
    arr = by.get(s, np.array([]))
    lo = tp if pd.notna(tp) else -1
    cnt.append(int(((arr > lo) & (arr < t)).sum()))
it["n_calls_since_prompt"] = cnt
print(f"ターンの途中の中断: {len(it):,} 件、{it.session_id.nunique():,} セッション")

# 1. 直前の行為と倍率
base = calls.action.map(group).value_counts(normalize=True)
g = it[it.t_call.notna()].grp.value_counts(normalize=True)
lift = pd.DataFrame({"中断の直前(%)": (g * 100).round(1), "全呼び出し(%)": (base * 100).round(1)})
lift["倍率"] = (lift["中断の直前(%)"] / lift["全呼び出し(%)"]).round(2)
lift = lift.dropna().sort_values("中断の直前(%)", ascending=False).head(14)
lift.to_csv("data/derived/turn_interrupts_action.csv")
pd.set_option("display.width", 220)
print("\n== 1. 中断の直前にエージェントが呼んでいた道具の行為")
print(lift.to_string())

# 2. 直後の人の発話の中身
from reason_words import RX  # noqa: E402
it["text"] = it.next.fillna("").astype(str)
for k, rx in RX.items():
    it[k] = it.text.map(lambda s: bool(rx.search(s)))
cols = list(RX)
it["中身なし"] = ~it[cols].any(axis=1)
rt = (it[cols + ["中身なし"]].mean() * 100).round(1).sort_values(ascending=False)
rt.to_csv("data/derived/turn_interrupts_reason.csv")
print("\n== 2. 中断の直後の人の発話の中身(%、重なりあり)")
print(rt.to_string())

# 3. どれくらい任せた後か
q = it.n_calls_since_prompt
print("\n== 3. 人の最後の発話から中断までのエージェントの呼び出し数: 中央値", int(q.median()),
      " 0 回(返事を書いている途中)", f"{(q == 0).mean():.0%}", " 10 回以上", f"{(q >= 10).mean():.0%}", " 50 回以上", f"{(q >= 50).mean():.0%}")

# 4. モードごとのセッションあたりの中断
ses_mode = calls.dropna(subset=["perm_mode"]).groupby("session_id").perm_mode.agg(lambda s: s.mode().iloc[0])
ses_mode = ses_mode.map(lambda m: "default" if m == "default" else "plan" if m == "plan" else "auto 系")
ni = it.groupby("session_id").size()
d = pd.DataFrame({"mode": ses_mode}).join(ni.rename("n")).fillna({"n": 0})
print("\n== 4. 権限モードごとの、セッションあたりの中断(モードの記録があるセッション)")
print(d.groupby("mode").agg(セッション=("n", "size"), 中断の平均=("n", "mean"), 中断ありの割合=("n", lambda s: (s > 0).mean())).round(3).to_string())
it.drop(columns=["text"]).to_parquet("data/derived/turn_interrupts.parquet", index=False)
print("\n例(直後の発話):")
for r in it[it.next.notna()].sort_values(["session_id", "t"], kind="stable").sample(10, random_state=4).itertuples():
    print(f"  [{r.grp}] {str(r.next)[:110]!r}")

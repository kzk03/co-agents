"""中断を伴う直し(2026-12-14): 人がエージェントを中断し([Request interrupted)、発話して、次の呼び出しが変わった場面を対にする。
計画 v3「定義を固める」の確かめ用データ(2)の作り直し。

なぜ
  prompt_corrections.py(通った後の発話)は、言葉と差の突き合わせに当たっても大半が「次の作業の指示」(push it・merge pr)で、
  直しは 20 件中 1〜2 件だった。直しには「前のやり方が違った」という構造上の印が要る。却下のほかの印が中断。
  中断の直前の呼び出しを旧の案、中断の後の最初の人の発話を言葉、その後の最初の呼び出しを新しい案とする。

定義
  中断 = user_prompt の内容が "[Request interrupted" で始まる。
  旧の案 = 同じセッションで中断より前の最後の Bash(5 分以内)。
  言葉 = 中断より後の最初の人の発話(prompt_corrections.py と同じ除外。次の呼び出しより前にあること)。
  新しい案 = その発話より後の最初の Bash。
  C・R・A・突き合わせ(anchor)は prompt_corrections.py と同じ。突き合わせに当たるものを「直し」とする。
  却下(veto_labels)と同じ呼び出しは triples 側にあるので落とす。

出力
  data/derived/interrupt_corrections.parquet・audit_samples/interrupt_corrections.tsv

再現手順
  docker compose run --rm -T app python analyses/triples/interrupt_corrections.py
"""
import re
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "analyses/triples")
from prompt_corrections_lib import anchor, els  # noqa: E402

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
c = con.sql("""select session_id, user_id, repo_id, timestamp as ts, tool_call_id, command
               from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and timestamp is not null and tool_name='Bash' and command is not null""").df()
c["ts"] = pd.to_datetime(c.ts, utc=True).dt.tz_localize(None)
c = c.sort_values("session_id").drop_duplicates(["user_id", "ts", "command"]).sort_values("ts")
rej = con.sql("select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'").df()
c = c[~pd.Series(list(zip(c.session_id, c.tool_call_id)), index=c.index).isin(set(zip(rej.session_id, rej.tool_call_id)))]
p = con.sql("""select session_id, timestamp as ts, content from 'data/swe-chat/conversations.parquet'
               where turn_type='user_prompt' and timestamp is not null and content is not null""").df()
p["ts"] = pd.to_datetime(p.ts, utc=True).dt.tz_localize(None)
p = p[p.session_id.isin(set(c.session_id))].drop_duplicates(["session_id", "ts", "content"]).sort_values("ts")
it = p[p.content.str.startswith("[Request interrupted")].copy()
bad = re.compile(r"^\s*(<|#|/|```|\[Request interrupted|Caveat)")
hp = p[~p.content.str.match(bad) & ~p.content.str.contains("teammate-message", regex=False) & (p.content.str.len() <= 1000)]
print(f"中断 {len(it)}(セッション {it.session_id.nunique()})")
d = pd.merge_asof(it.rename(columns={"ts": "ts_int"}).drop(columns="content"), c.rename(columns={"ts": "ts_old"}),
                  left_on="ts_int", right_on="ts_old", by="session_id", direction="backward", tolerance=pd.Timedelta("5min"))
d = d.dropna(subset=["command"])
d = pd.merge_asof(d.sort_values("ts_int"), hp.rename(columns={"ts": "ts_say"}), left_on="ts_int", right_on="ts_say",
                  by="session_id", direction="forward")
d = d.dropna(subset=["content"])
d = pd.merge_asof(d.sort_values("ts_say"), c.rename(columns={"ts": "ts_new", "command": "command_new", "tool_call_id": "tcid_new"})[
    ["session_id", "ts_new", "command_new", "tcid_new"]], left_on="ts_say", right_on="ts_new", by="session_id", direction="forward",
    allow_exact_matches=False)
d = d.dropna(subset=["command_new"])
# 言葉は中断の後の「最初の」発話で、新しい案より前
nxt_int = pd.merge_asof(d[["session_id", "ts_int"]].reset_index().sort_values("ts_int"),
                        it[["session_id", "ts"]].rename(columns={"ts": "ts_int2"}), left_on="ts_int", right_on="ts_int2",
                        by="session_id", direction="forward", allow_exact_matches=False).set_index("index")
d = d[~(nxt_int.ts_int2.reindex(d.index) < d.ts_new)]
d = d.drop_duplicates(["session_id", "tool_call_id"])
print(f"旧の案・言葉・新しい案がそろう {len(d)}")
rows = []
for r in d.itertuples():
    a, b = els(r.command), els(r.command_new)
    C = {x for x in a & b if x[:2] in ("P:", "S:", "T:")}
    R, A = a - b, b - a
    rows.append({"session_id": r.session_id, "tool_call_id": r.tcid_new, "user_id": r.user_id, "repo_id": r.repo_id, "ts": r.ts_int,
                 "C": sorted(C), "R": sorted(R), "A": sorted(A), "norm_reason": r.content, "rej_cmd": r.command,
                 "acc_cmd": r.command_new, "anchor": anchor(r.content, R, A), "has_C": bool(C), "gap_min": (r.ts_new - r.ts_int).total_seconds() / 60})
x = pd.DataFrame(rows)
print(f"同じ目的(条件あり){x.has_C.sum()}・うち差あり {(x.has_C & (x.R.map(len) + x.A.map(len) > 0)).sum()}・"
      f"うち言葉と差が突き合う {(x.has_C & (x.anchor.map(len) > 0)).sum()}")
x.to_parquet(f"{OUT}/interrupt_corrections.parquet", index=False)
y = x[x.has_C & (x.anchor.map(len) > 0)]
print(f"直し {len(y)}・人 {y.user_id.nunique()}")
z = y.sample(min(20, len(y)), random_state=0)
pd.DataFrame({"発話": z.norm_reason.map(lambda s: " ".join(s.split())[:170]), "当たった": z.anchor.map(lambda L: " ".join(L)[:90]),
              "旧": z.rej_cmd.map(lambda s: " ".join(str(s).split())[:90]), "新": z.acc_cmd.map(lambda s: " ".join(str(s).split())[:90]),
              "判定": ""}).to_csv(f"{OUT}/audit_samples/interrupt_corrections.tsv", sep="\t", index=False)

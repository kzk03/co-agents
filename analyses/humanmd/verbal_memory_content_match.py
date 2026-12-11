"""2026-12-10: claim #65(発言そのものを判断の印にする)の次の問い——follow-through した定義ファイルの編集は、
人が言葉で指示した内容を実際に反映しているか(頻度だけでなく、中身が一致しているか)。

背景
  [[発言そのものを判断の印にする]](claim 65)は、「このmdに追加して」のような書き込み型の発話があった
  セッションのうち 38.7%で、その発話より後に定義ファイルへの編集があると示した(基準 17.8%の2.17倍)。
  しかしこれは「編集があったかどうか」だけを見ており、**その編集の中身が実際に発話で言われた内容を反映して
  いるか**(例えば「no logging.basicConfig() を書くな」と言われたら、実際にそう書かれた行が追加されたか)
  はまだ確かめていなかった(claim 65 のノードの次の問い)。

何をしたか
  1. verbal_memory.py と同じ「書き込み型」の正規表現・定義ファイルの判定を複製し、書き込み型の発話の後に
     定義ファイル編集がある(follow-through)セッションを再現した。
  2. 各 follow-through セッションについて、発話より後で最初の定義ファイル編集(Edit は new_string、Write は
     content)の本文を取り、発話の本文と並べた。
  3. seed 0 で 20 件を `data/derived/audit_samples/` に書き出し、人が目で読んで、編集の中身が発話の内容を
     実際に反映しているか(一致・部分的に一致・無関係)を判定した(結果は worklog・claims.md に記録)。

使ったデータ
  data/swe-chat/conversations.parquet、data/derived/tool_calls_cond.parquet

出力
  data/derived/audit_samples/verbal_memory_content_match_2026-12-10.csv(読んだ 20 件、判定列は手で追記)

再現手順
  docker compose run --rm -T app python analyses/humanmd/verbal_memory_content_match.py(数分)
"""
import re

import duckdb
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")

WRITE = re.compile(r"(?i)\badd (this|that|it) to\b.{0,30}\b(claude\.md|agents\.md|readme|memory)|update the\b.{0,20}\b(claude\.md|agents\.md|readme|memory)|\bwrite (this|that) (down|to)\b|\bdocument this\b")
DEFFILES = {"claude.md", "agents.md", "gemini.md", "readme.md", ".cursorrules", "copilot-instructions.md"}

up = con.sql("""select session_id, user_id, turn_number t, content from 'data/swe-chat/conversations.parquet'
                 where agent = 'Claude Code' and turn_type = 'user_prompt' and content not like '<%' """).df()
up = up[up.content.notna()]
up["write"] = up.content.map(lambda s: bool(WRITE.search(s)))
write_turns = up[up.write][["session_id", "user_id", "t", "content"]].rename(columns={"t": "t_say", "content": "say"})
print(f"書き込み型の発話 {len(write_turns):,} 件・セッション {write_turns.session_id.nunique()}", flush=True)

fe = con.sql("""select t.session_id, t.turn_number t_edit, t.tool_name, t.tool_call_id, t.file_path
                 from 'data/derived/tool_calls_cond.parquet' t
                 where not t.is_entireio and t.action_c = 'file_edit' and t.file_path is not null""").df()
fe["base"] = fe.file_path.str.split("/").str[-1].str.lower()
fe = fe[fe.base.isin(DEFFILES)]

m = write_turns.merge(fe, on="session_id", how="inner")
m = m[m.t_edit > m.t_say].sort_values(["session_id", "t_say", "t_edit"]).drop_duplicates(["session_id", "t_say"], keep="first")
print(f"follow-through する発話 {len(m):,} 件(最初の定義ファイル編集に結びつけた)", flush=True)

ti = con.sql("""select session_id, tool_call_id, tool_input_json
                 from 'data/swe-chat/conversations.parquet' where turn_type = 'tool_use' """).df()
m = m.merge(ti, on=["session_id", "tool_call_id"], how="left")


def extract_edit_text(tool_name, json_s):
    import json as _json
    try:
        d = _json.loads(json_s) if isinstance(json_s, str) else None
    except Exception:
        return None
    if not d:
        return None
    if tool_name == "Write":
        return d.get("content")
    if tool_name in ("Edit", "MultiEdit"):
        return d.get("new_string") or str(d.get("edits"))
    return None


m["edit_text"] = [extract_edit_text(tn, j) for tn, j in zip(m.tool_name, m.tool_input_json)]
m = m[m.edit_text.notna()]
print(f"編集の中身が取れたもの {len(m):,}", flush=True)

samp = m.sample(min(20, len(m)), random_state=0)[["session_id", "user_id", "t_say", "say", "t_edit", "tool_name", "file_path", "edit_text"]].copy()
samp["edit_text"] = samp.edit_text.str.slice(0, 2000)
samp["say"] = samp.say.str.slice(0, 1000)
samp["判定(手で追記)"] = ""
samp.to_csv("data/derived/audit_samples/verbal_memory_content_match_2026-12-10.csv", index=False)
print(f"\n{len(samp)} 件を data/derived/audit_samples/verbal_memory_content_match_2026-12-10.csv に書き出した", flush=True)
print("done", flush=True)

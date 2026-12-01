"""事前分析 ①② を Claude Code と Codex の両方で、そろえた定義で集計する。

両エージェントで取れる信号だけを使う:
  中断       Claude Code: tool_result の "Request interrupted by user" + 発話の "[Request interrupted by user]"
             Codex      : event_msg の turn_aborted(reason = interrupted)
  押し返し   発話の prompt_pushback(SWE-chat 側のラベル)。rejection / correction
  定義ファイルへの言及  発話に CLAUDE.md / AGENTS.md と、書く系の語(正規表現)
  (参考)確認の画面での拒否  Claude Code のみ
人の発話: user_prompt から、エージェントや道具が差し込んだ行を除く(先頭の文字列で判定)。
権限モード: Claude Code は permission_mode 行、Codex は thread_settings_applied の approval_policy(直前の値)。
対象: entireio/cli を除く。人の発話が 1 件以上あるセッション。
出力: data/derived/two_agents_overview.csv, two_agents_by_mode.csv
"""
import duckdb
import pandas as pd

C = "'data/swe-chat/conversations.parquet'"
con = duckdb.connect()
# 差し込まれた発話(人が書いたものではない)の先頭
INJ = (r"^\s*(<|\[Request interrupted|Caveat:|This session is being continued|# AGENTS\.md|>>>|Planned action JSON"
       r"|Assess the exact|The following is the Codex|The Codex agent has requested|Reviewed Codex session id"
       r"|\[\d+\] |\{|Warning: The maximum|# In app browser|Some conversation entries were omitted)")
DEFS = (r"(claude|agents)\.md", r"\b(add|update|write|put|note|document|remember|record|append|edit)\b|書|追記|追加|記録|メモ|更新")

con.sql(f"""create table sess as
  select s.session_id, s.agent
  from 'data/swe-chat/sessions.parquet' s left join 'data/swe-chat/repositories.parquet' r using (repo_id)
  where s.agent in ('Claude Code', 'Codex') and not coalesce(r.url like '%/entireio/cli', false)""")
con.sql(f"""create table raw_p as
  select p.session_id, p.agent, p.turn_number t, p.content, p.prompt_pushback pb
  from {C} p join sess s using (session_id) where p.turn_type = 'user_prompt' and p.agent = s.agent""")
inj = con.sql(f"select agent, count(*) filter (where regexp_matches(content, '{INJ}')) inj, count(*) n from raw_p group by 1").df()
print("差し込みとして除いた発話:\n", inj.to_string(index=False))
print(con.sql(f"select agent, left(content, 40) c, count(*) n from raw_p where regexp_matches(content, '{INJ}') group by all order by n desc limit 12").df().to_string(index=False))
con.sql(f"""create table prompts as
  select session_id, agent, t, pb,
    regexp_matches(lower(content), '{DEFS[0]}') and regexp_matches(lower(content), '{DEFS[1]}') defs
  from raw_p where not regexp_matches(content, '{INJ}')""")

# 中断
con.sql(f"""create table intr as
  select c.session_id, c.turn_number t from {C} c join sess s using (session_id)
  where c.agent = s.agent and (s.agent = 'Claude Code' and ((turn_type = 'tool_result' and content like '%Request interrupted by user%'
                                     and content not like 'The user doesn''t want to proceed%')
                                 or (turn_type = 'user_prompt' and content like '[Request interrupted by user]%')))
     or (s.agent = 'Codex' and turn_type = 'other:codex:event_msg'
         and json_extract_string(content, '$.payload.type') = 'turn_aborted'
         and json_extract_string(content, '$.payload.reason') = 'interrupted')""")
# 拒否(Claude Code のみ。計画承認・質問は除く)
con.sql("""create table rej as
  select session_id, turn_number t from 'data/derived/tool_calls_mode.parquet'
  where outcome = 'rejected' and action not in ('plan_approval', 'question')""")
# 権限モード
con.sql(f"""create table modes as
  select session_id, turn_number t, json_extract_string(content, '$.permissionMode') mode
  from {C} where agent = 'Claude Code' and turn_type = 'permission_mode'
  union all
  select session_id, turn_number t, json_extract_string(content, '$.payload.thread_settings.approval_policy') mode
  from {C} where agent = 'Codex' and turn_type = 'other:codex:event_msg'
    and json_extract_string(content, '$.payload.type') = 'thread_settings_applied'""")
for tb in ["prompts", "intr", "rej"]:
    con.sql(f"""create table {tb}_m as select x.*, m.mode from {tb} x
                asof left join modes m on x.session_id = m.session_id and x.t >= m.t""")

ps = con.sql("""
  select s.session_id, s.agent, p.n_prompts, p.pb_rej, p.pb_cor, p.defs,
         coalesce(i.n, 0) intr, coalesce(r.n, 0) rej
  from sess s
  join (select session_id, count(*) n_prompts, count(*) filter (where pb = 'rejection') pb_rej,
               count(*) filter (where pb = 'correction') pb_cor, count(*) filter (where defs) defs
        from prompts group by 1) p using (session_id)
  left join (select session_id, count(*) n from intr group by 1) i using (session_id)
  left join (select session_id, count(*) n from rej group by 1) r using (session_id)""").df()

rows = []
for ag, d in ps.groupby("agent"):
    base = {"agent": ag, "sessions": len(d), "prompts": int(d.n_prompts.sum()),
            "prompts_median": float(d.n_prompts.median())}
    for col, name in [("intr", "中断"), ("pb_rej", "押し返し rejection"), ("pb_cor", "押し返し correction"),
                      ("defs", "定義ファイルへの言及"), ("rej", "確認の画面での拒否")]:
        rows.append({**base, "signal": name, "events": int(d[col].sum()),
                     "sessions_with_any_pct": round(100 * (d[col] > 0).mean(), 1),
                     "per_100_prompts": round(100 * d[col].sum() / d.n_prompts.sum(), 2)})
    clear = (d.intr + d.pb_rej) > 0
    rows.append({**base, "signal": "はっきり止めた(中断 or 押し返し rejection)", "sessions_with_any_pct": round(100 * clear.mean(), 1)})
ov = pd.DataFrame(rows)
ov.to_csv("data/derived/two_agents_overview.csv", index=False)
pd.set_option("display.width", 220)
print(ov.to_string(index=False))

bm = con.sql("""
  with p as (select agent, coalesce(mode, '(記録なし)') mode, count(*) prompts,
                    count(*) filter (where pb = 'rejection') pb_rej, count(*) filter (where pb in ('rejection', 'correction')) pb_all
             from prompts_m group by all),
  i as (select s.agent, coalesce(mode, '(記録なし)') mode, count(*) intr from intr_m join sess s using (session_id) group by all),
  r as (select s.agent, coalesce(mode, '(記録なし)') mode, count(*) rej from rej_m join sess s using (session_id) group by all)
  select p.*, coalesce(intr, 0) intr, coalesce(rej, 0) rej from p left join i using (agent, mode) left join r using (agent, mode)
  order by agent, prompts desc""").df()
for col in ["intr", "pb_rej", "pb_all", "rej"]:
    bm[col + "_per100p"] = (100 * bm[col] / bm.prompts).round(2)
bm.to_csv("data/derived/two_agents_by_mode.csv", index=False)
print(bm.to_string(index=False))

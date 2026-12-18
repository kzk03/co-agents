"""2026-12-17 確かめ 3 の入力: 各組の、止められた呼び出しの直前の文脈を会話から取り出す。

組 data/derived/tuning_pairs_prior.parquet(repeat_specific.py の出力)。各組の tool_call_id で conversations の tool_use 行を探し、
同じセッションでそれより前の最後の user_prompt(人の依頼)と、最後の assistant_response(エージェントの説明)を付ける。
止めの言葉(words)は止めの後なので文脈には入らない。
却下の組は tool_call_id が止められた呼び出し。中断の組は tool_call_id が直した後の呼び出しなので(98.6% が acc_cmd と一致)、
同じセッションでそれより前の、command が rej_cmd と同じ最後の tool_use を止められた呼び出しとする。found・same_cmd で確かめる。
出力 data/derived/tuning_rank_input.parquet
再現 docker compose run --rm -T app python analyses/tuning_scope/export_context.py
"""
import duckdb

c = duckdb.connect()
c.sql("create table p as select row_number() over () - 1 as pid, * from 'data/derived/tuning_pairs_prior.parquet'")
c.sql("""create table tu as select session_id, tool_call_id, turn_number, command from 'data/swe-chat/conversations.parquet'
         where role='tool_use' and session_id in (select session_id from p)""")
c.sql("""create table cv as select session_id, turn_number, turn_type, content from 'data/swe-chat/conversations.parquet'
         where turn_type in ('user_prompt','assistant_response') and session_id in (select session_id from p)""")
out = c.sql("""
with a as (select p.*, (select min(turn_number) from tu where tu.session_id=p.session_id and tu.tool_call_id=p.tool_call_id) as tn0 from p),
t as (select a.*, case when src='reject' then tn0 else
        (select max(turn_number) from tu where tu.session_id=a.session_id and tu.command=a.rej_cmd and tu.turn_number<a.tn0) end as tn from a),
t2 as (select t.*, (select any_value(command) from tu where tu.session_id=t.session_id and tu.turn_number=t.tn) as call_cmd from t)
select t.*,
  (select content from cv where cv.session_id=t.session_id and cv.turn_type='user_prompt' and cv.turn_number<t.tn order by cv.turn_number desc limit 1) as last_user,
  (select content from cv where cv.session_id=t.session_id and cv.turn_type='assistant_response' and cv.turn_number<t.tn order by cv.turn_number desc limit 1) as last_asst
from t2 t""").df()
out["found"] = out.tn.notna()
out["same_cmd"] = out.call_cmd == out.rej_cmd
out.to_parquet("data/derived/tuning_rank_input.parquet")
print(len(out), out.found.mean(), out.same_cmd.mean(), out.last_user.notna().mean(), out.last_asst.notna().mean())
print(out.groupby("src")[["found", "same_cmd"]].mean())

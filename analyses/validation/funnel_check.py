"""論文のデータの節の絞り込みの件数(12,417 → 11,986 → 9,864)と呼び出しの総数を確かめる(3 回目の査読 C、2026-12-07)。

何をしたか:
  1. sessions.parquet の agent = 'Claude Code' のセッション数(全体)。
  2. そのうち tool_calls.parquet(pipeline/tool_calls.py の出力。Claude Code のツール呼び出し)に呼び出しがあるセッション数。
  3. entireio/cli(記録ツール自身のリポジトリ)のセッション数を、(a) 全 Claude Code セッションで、(b) 呼び出しのあるセッションで数える。
     論文の「2,120 セッション」がどちらの段で数えたものかを確かめる。
  4. entireio を除いた呼び出しのあるセッション数・人数・呼び出し数。
  5. 確認画面が出たはずの重い 8 行為の呼び出し(screen_infer.parquet の screen_expected、perm_mode default/acceptEdits)を数え、
     論文の 5,044(表・本文)と screen_habituation.py の 5,045 の違いを確かめる。
使ったデータ:
  data/swe-chat/sessions.parquet, data/swe-chat/repositories.parquet, data/derived/tool_calls.parquet, data/derived/screen_infer.parquet
再現手順:
  docker compose run --rm -T app python analyses/validation/funnel_check.py(数秒)
結果: 実行時に標準出力に出す(worklog 2026-12-07 に転記)。
"""
import duckdb

con = duckdb.connect()
print(con.sql("describe select * from 'data/swe-chat/sessions.parquet'").df()[["column_name"]].T.to_string())
con.sql("""create temp table s as
  select s.session_id, s.agent, s.user_id, r.url like '%/entireio/cli' ent
  from 'data/swe-chat/sessions.parquet' s left join 'data/swe-chat/repositories.parquet' r using (repo_id)
  where s.agent = 'Claude Code'""")
con.sql("""create temp table tc as select session_id, user_id, is_entireio, count(*) n
  from 'data/derived/tool_calls.parquet' group by all""")
print(con.sql("""select count(*) cc_sessions, sum(ent::int) ent_all,
  count(*) filter (where session_id in (select session_id from tc)) with_calls,
  count(*) filter (where ent and session_id in (select session_id from tc)) ent_with_calls
  from s""").df().to_string())
print(con.sql("""select is_entireio, count(distinct session_id) sess, count(distinct user_id) users, sum(n) calls
  from tc group by 1""").df().to_string())
print(con.sql("""select count(distinct session_id) sess_all_tc from tc""").df().to_string())
print(con.sql("describe select * from 'data/derived/screen_infer.parquet'").df()[["column_name"]].T.to_string())
print(con.sql("""select count(*) n, sum((outcome='rejected')::int) rej
  from 'data/derived/screen_infer.parquet'
  where screen_expected and action in ('git_commit','git_push','gh_pr_create','gh_pr_merge','deploy','publish','delete','pkg_install')""").df().to_string())

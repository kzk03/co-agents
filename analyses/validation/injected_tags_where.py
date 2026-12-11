"""2026-12-08: 説明の表に挙げていた <system-reminder>・<task-notification>・<local-command-stdout>・<bash-input> が、
SWE-chat のどこにあるかを確かめる(user_prompt の行の先頭には 0 件だった)。
何をしたか: conversations.parquet(Claude Code)の turn_type ごとに、各タグを含む行数・先頭にある行数を数え、例を 1 件ずつ(決まった順)出す。
データ: data/swe-chat/conversations.parquet。出力: data/derived/injected_tags_where.csv。
再現: docker compose run --rm -T app python analyses/validation/injected_tags_where.py
"""
import duckdb, pandas as pd
con = duckdb.connect()
tags = ["system-reminder", "task-notification", "local-command-stdout", "bash-input", "command-name", "local-command-caveat", "bash-stdout"]
rows = []
for t in tags:
    df = con.sql(f"""select turn_type, count(*) n_contains, sum(case when ltrim(content) like '<{t}>%' then 1 else 0 end) n_start
                     from 'data/swe-chat/conversations.parquet' where agent = 'Claude Code' and content like '%<{t}>%'
                     group by 1 order by 1""").df()
    df.insert(0, "tag", t); rows.append(df)
    ex = con.sql(f"""select turn_type, substr(regexp_replace(content, '\\s+', ' ', 'g'), greatest(1, strpos(content, '<{t}>') - 40), 200) ex
                     from 'data/swe-chat/conversations.parquet' where agent = 'Claude Code' and content like '%<{t}>%'
                     order by session_id, turn_number limit 1""").df()
    print(f"== <{t}>"); print(df.to_string(index=False)); print("  例:", ex.ex.iloc[0] if len(ex) else "なし")
pd.concat(rows).to_csv("data/derived/injected_tags_where.csv", index=False)
print(con.sql("select turn_type, count(*) n from 'data/swe-chat/conversations.parquet' where agent='Claude Code' group by 1 order by n desc").df().to_string(index=False))

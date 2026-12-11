"""2026-12-08: 「人の発話」欄(user_prompt)のうち人の文として扱わない差し込み・中断の印を、種類ごとに数えて例を出す。
何をしたか: SWE-chat の conversations.parquet で agent = 'Claude Code' かつ turn_type = 'user_prompt' の行を取り、
  [Request interrupted で始まる行(中断の印)と、< で始まる行(Claude Code の差し込み)を、先頭のタグで分類した。
  タグごとに件数と、決まった順(session_id, turn_number)で選んだ短い例(先頭 160 字)を 2 件出す。
データ: data/swe-chat/conversations.parquet。
出力: data/derived/injected_prompts.csv(種類・件数)、data/derived/injected_prompts_examples.csv(例)。
再現: docker compose run --rm -T app python analyses/validation/injected_prompts.py
"""
import re
import duckdb, pandas as pd

con = duckdb.connect()
up = con.sql("""select session_id, turn_number, content from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt'
                order by session_id, turn_number""").df()
print(f"user_prompt の行: {len(up):,}")

def kind(s: str) -> str:
    s = (s or "").lstrip()
    if s.startswith("[Request interrupted by user for tool use]"):
        return "中断の印(ツール使用中)"
    if s.startswith("[Request interrupted"):
        return "中断の印(ターンの途中)"
    if s.startswith("<"):
        m = re.match(r"<([A-Za-z][\w-]*)", s)
        return "<" + (m.group(1) if m else "?") + ">"
    return "人の文"

up["kind"] = up.content.map(kind)
cnt = up.kind.value_counts().rename_axis("種類").reset_index(name="件数")
cnt.to_csv("data/derived/injected_prompts.csv", index=False)
pd.set_option("display.width", 200)
print(cnt.to_string(index=False))
not_human = up[up.kind != "人の文"]
print(f"人の文でない行: {len(not_human):,}")
ex = (not_human.groupby("kind", sort=True).head(2)
      .assign(例=lambda d: d.content.str.replace(r"\s+", " ", regex=True).str[:160])[["kind", "例"]])
ex.to_csv("data/derived/injected_prompts_examples.csv", index=False)
for k, g in ex.groupby("kind"):
    print(f"== {k}")
    for e in g.例:
        print("  ", e)

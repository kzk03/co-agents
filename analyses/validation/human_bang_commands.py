"""2026-12-08: 人が ! を付けて Claude Code の中で直接打ったコマンド(<bash-input>、turn_type = system_injected)を数え、
git commit・push・merge など重い行為がどれだけあるかを見る。「人が自分でやった」の直接の証拠になるか。
データ: data/swe-chat/conversations.parquet(Claude Code)、sessions.parquet(user_id)。
出力: data/derived/human_bang_commands.csv(コマンドの種類ごとの件数・人数)。
再現: docker compose run --rm -T app python analyses/validation/human_bang_commands.py
"""
import re, duckdb, pandas as pd
con = duckdb.connect()
b = con.sql("""select c.session_id, c.turn_number, s.user_id,
                      regexp_extract(c.content, '<bash-input>(.*?)</bash-input>', 1) cmd
               from 'data/swe-chat/conversations.parquet' c left join 'data/swe-chat/sessions.parquet' s using (session_id)
               where c.agent = 'Claude Code' and c.content like '%<bash-input>%' and c.turn_type in ('system_injected', 'user_prompt')
               order by c.session_id, c.turn_number""").df()
print(f"! のコマンド: {len(b):,} 件、セッション {b.session_id.nunique():,}、人 {b.user_id.nunique():,}")
def kind(c):
    c = (c or "").strip()
    if re.search(r"\bgit\s+commit\b", c): return "git commit"
    if re.search(r"\bgit\s+push\b", c): return "git push"
    if re.search(r"\bgh\s+pr\s+merge\b|\bgit\s+merge\b", c): return "merge"
    if re.search(r"\bgh\s+pr\s+create\b", c): return "PR 作成"
    if re.search(r"\bgit\s+(status|diff|log|show|branch)\b", c): return "git を読む"
    if re.search(r"\bgit\b", c): return "git ほか"
    return "ほか"
b["kind"] = b.cmd.map(kind)
t = b.groupby("kind").agg(件数=("kind", "size"), セッション=("session_id", "nunique"), 人=("user_id", "nunique")).sort_values("件数", ascending=False)
t.to_csv("data/derived/human_bang_commands.csv"); print(t.to_string())
for k in ["git commit", "git push", "merge"]:
    print(f"== {k} の例"); print(b[b.kind == k].cmd.str[:100].head(4).to_string(index=False))

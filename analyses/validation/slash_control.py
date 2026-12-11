"""2026-12-08: スラッシュコマンドや skill でエージェントを動かしている人はどれくらいいるか(ユーザーの質問から)。
何をしたか:
  1. user_prompt 欄の <command-name>/x</command-name> を取り出し、Claude Code の組み込み(/clear・/compact・/model など)と、
     それ以外(人やプラグインが作ったコマンド・skill)に分けた。
  2. 人ごと(sessions.user_id。無いセッションは除く)に、人の発話(人の文 + スラッシュコマンド)のうち自作・プラグインのコマンドの割合を出した。
  3. skill_invocations.parquet(Claude Code)を invoker で分けた: user = 人が /skill で呼んだ、agent = エージェントが自分で呼んだ。
  4. 自作コマンドの名前の上位と、commit・push・PR・merge に関わる名前(/commit、/pr など)を数えた。
データ: data/swe-chat/conversations.parquet、sessions.parquet、skill_invocations.parquet。
出力: data/derived/slash_control_users.csv(人ごと)、slash_control_commands.csv(コマンドごと)。
再現: docker compose run --rm -T app python analyses/validation/slash_control.py
"""
import re
import duckdb, pandas as pd

BUILTIN = set("""clear compact model init resume exit help config cost login logout mcp permissions review status context add-dir agents
memory hooks ide plugin plugins doctor usage rewind export terminal-setup statusline bashes todos upgrade release-notes vim output-style
privacy-settings security-review pr-comments install-github-app fast effort quit continue sandbox feedback bug theme upgrade-plan
migrate-installer approved-tools allowed-tools listen output-styles insights skills tasks loop schedule extra-usage rename btw
""".split())
HEAVY = re.compile(r"commit|push|(^|[-_:])pr($|[-_:])|pull|merge|ship|release|deploy|publish", re.I)

con = duckdb.connect()
up = con.sql("""select c.session_id, c.turn_number, c.content, s.user_id
                from 'data/swe-chat/conversations.parquet' c join 'data/swe-chat/sessions.parquet' s using (session_id)
                where c.agent = 'Claude Code' and c.turn_type = 'user_prompt'
                order by c.session_id, c.turn_number""").df()
cmd = up.content.str.extract(r"<command-name>/?([^<\s]+)</command-name>")[0]
up["cmd"] = cmd.str.lower()
up["kind"] = "人の文"
up.loc[up.content.str.lstrip().str.startswith("[Request interrupted"), "kind"] = "中断"
up.loc[up.content.str.lstrip().str.startswith("<") & up.cmd.isna(), "kind"] = "差し込み"
base = up.cmd.str.split(":").str[-1]
up.loc[up.cmd.notna(), "kind"] = "組み込み"
up.loc[up.cmd.notna() & ~base.isin(BUILTIN), "kind"] = "自作・プラグイン"
up["heavy"] = up.kind.eq("自作・プラグイン") & up.cmd.fillna("").str.contains(HEAVY)

print(up.kind.value_counts().to_string())
u = up[up.user_id.notna() & up.kind.isin(["人の文", "組み込み", "自作・プラグイン"])]
per = u.groupby("user_id").agg(発話=("kind", "size"), 自作=("kind", lambda s: (s == "自作・プラグイン").sum()),
                               組み込み=("kind", lambda s: (s == "組み込み").sum()), 重い行為のコマンド=("heavy", "sum"),
                               セッション=("session_id", "nunique"))
per["自作の割合"] = per.自作 / per.発話
per = per.sort_values(["自作の割合", "発話"], ascending=[False, False])
per.to_csv("data/derived/slash_control_users.csv")
n = len(per)
print(f"\n人(user_id のある人): {n}")
for th in [0.0, 0.05, 0.2, 0.5]:
    k = (per.自作_割合 if False else per.自作の割合).gt(th).sum() if th > 0 else (per.自作 > 0).sum()
    print(f"  自作・プラグインのコマンドを{'1 回でも' if th == 0 else f'発話の {th:.0%} 超'}使う人: {k}({k / n:.0%})")
print(f"  重い行為(commit・push・PR・merge など)の名前のコマンドを使う人: {(per.重い行為のコマンド > 0).sum()}")
big = per[(per.発話 >= 20)]
print(f"  発話 20 以上の人 {len(big)} のうち、自作の割合 20% 超: {(big.自作の割合 > 0.2).sum()}、50% 超: {(big.自作の割合 > 0.5).sum()}")

cc = (up[up.kind == "自作・プラグイン"].groupby("cmd").agg(回数=("cmd", "size"), 人=("user_id", "nunique"))
      .sort_values(["人", "回数"], ascending=False))
cc["重い行為"] = cc.index.str.contains(HEAVY)
cc.to_csv("data/derived/slash_control_commands.csv")
print("\n自作・プラグインのコマンド 上位(使った人の数):")
print(cc.head(25).to_string())
print("\n重い行為の名前のコマンド 上位:")
print(cc[cc.重い行為].head(15).to_string())

sk = con.sql("""select invoker, count(*) n, count(distinct s.user_id) users
                from 'data/swe-chat/skill_invocations.parquet' i left join 'data/swe-chat/sessions.parquet' s using (session_id)
                where i.agent = 'Claude Code' group by 1 order by n desc""").df()
print("\nskill の呼び出し(Claude Code):")
print(sk.to_string(index=False))

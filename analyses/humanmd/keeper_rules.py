"""DDD14: push・commit を自分でやる人は、それを定義ファイルの規則として書いているか。
型(self_push.py の push の型)ごとに、セッションに読み込まれた中身に「push(commit)するな/頼まれない限り/前に聞け」の規則
(ask_rule_file.py の厳しい形)があるセッションの割合と、そういう規則が 1 度でもある人の割合を出す。
出力: data/derived/keeper_rules.csv
実行: docker compose run --rm -T app python analyses/humanmd/keeper_rules.py
"""
import contextlib
import io
import re
import runpy

import duckdb
import pandas as pd

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ns = runpy.run_path("analyses/humanmd/self_push.py", run_name="sp")
u = ns["u"]
V = r"(git )?(push(es|ing)?|commit(s|ting)?)"
SX = re.compile(r"(?i)\b(never|don'?t|do not|not|no)\b[^.;\n]{0,25}\b" + V + r"\b[^.;\n]{0,40}\b(unless (you are |i |the user |explicitly |specifically )*(asked|requested|told|instructed|approved)"
                r"|without (the user'?s? |my |explicit |prior )*(approval|permission|asking|confirmation|consent))"
                + r"|\bask\b[^.;\n]{0,30}\bbefore\b[^.;\n]{0,15}\b" + V)
con = duckdb.connect()
ctx = con.sql("""select session_id, content from 'data/swe-chat/conversations.parquet'
                 where agent = 'Claude Code' and turn_type in ('attachment', 'system_injected') and regexp_matches(content, '(?i)push|commit')""").df()
hit = set(ctx[ctx.content.map(lambda t: bool(SX.search(re.sub(r"\n(?![\n\-\*\d#])", " ", t.replace("\\n", "\n")))))].session_id)
ss = con.sql("select distinct user_id, session_id from 'data/derived/tool_calls_cond.parquet' where not is_entireio").df()
ss = ss[ss.user_id.isin(u.index)]
ss["rule"] = ss.session_id.isin(hit)
ss["型"] = ss.user_id.map(u.型).astype(str)
t = ss.groupby("型").agg(人数=("user_id", "nunique"), 規則のあるセッション=("rule", "mean"))
t["規則のあるセッション"] = (t.規則のあるセッション * 100).round(1)
t["規則が一度でもある人"] = (ss.groupby(["型", "user_id"]).rule.any().groupby("型").mean() * 100).round(1)
t.to_csv("data/derived/keeper_rules.csv")
print("push の型ごとの、「push・commit するな/頼まれない限り/前に聞け」が読み込まれた割合(%)")
print(t.to_string())
mt = ctx[ctx.content.map(lambda t: bool(SX.search(re.sub(r"\n(?![\n\-\*\d#])", " ", t.replace("\\n", "\n")))))].content.drop_duplicates()
print(f"当たった中身 {len(mt)} 件(セッション {len(hit)})")
ex = mt.sample(min(10, len(mt)), random_state=3)
for x in ex:
    x = re.sub(r"\n(?![\n\-\*\d#])", " ", x.replace("\\n", "\n")); m = SX.search(x); x = " ".join(x.split())
    m = SX.search(x) or m
    if m:
        print("  例:", x[max(0, m.start() - 30): m.end() + 20])

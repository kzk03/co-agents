"""FFF3: 定義ファイル(CLAUDE.md・メモリなど、セッションに読み込まれた中身)に共著者表記の取り決めが書いてあると、エージェントの commit は従うか。
セッションに読み込まれた中身(turn_type が attachment・system_injected)に co-author の言及があり、
  禁止(打ち消しの語が近くにある)/ 言及はあるが禁止ではない(入れろ・形式の指定など)/ 言及なし
に分け、エージェントの commit に表記が入る割合を比べる。同じ人の中で、禁止が読み込まれたセッションと読み込まれていないセッションの両方がある人でも比べる。
出力: data/derived/coauthor_rule_file.csv
実行: docker compose run --rm -T app python analyses/carry/coauthor_rule_file.py
"""
import re

import duckdb
import numpy as np
import pandas as pd
import sys
sys.path.insert(0, "lib")
from ban_detect import banned as _banned  # noqa: E402  2026-12-02 改訂の禁止の判定

TR = r"(?i)co-authored-by|generated with \[?claude"
NEG = re.compile(r"(?i)\b(don.?t|do not|dont|no|not|never|without|remove|omit|exclude|avoid)\b|いらない|不要|しない|入れない|禁止|含めない|付けない|つけない")
con = duckdb.connect()
ctx = con.sql("""select session_id, content from 'data/swe-chat/conversations.parquet'
                 where agent = 'Claude Code' and turn_type in ('attachment', 'system_injected') and content ilike '%co-author%'""").df()

def kind(t):
    return 2 if _banned(t, r"(?i)co-?author") else 1


ctx["k"] = ctx.content.map(kind)
sk = ctx.groupby("session_id").k.max()
c = con.sql(f"""select user_id, session_id, regexp_matches(command, '{TR}') tr from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio and action = 'git_commit' and command is not null and outcome = 'ok'""").df()
c["ctx"] = c.session_id.map(sk).fillna(0).map({0: "言及なし", 1: "言及あり(禁止でない)", 2: "禁止が読み込まれた"})
t = c.groupby("ctx").agg(commit=("tr", "size"), セッション=("session_id", "nunique"), 人数=("user_id", "nunique"), 表記あり=("tr", "mean"))
t["表記あり"] = (t.表記あり * 100).round(1)
pu = c.groupby(["ctx", "user_id"]).tr.mean().groupby("ctx").mean() * 100
t["1 人 1 票"] = pu.round(1)
t.to_csv("data/derived/coauthor_rule_file.csv")
print("セッションに読み込まれた中身の共著者表記の取り決めと、エージェントの commit に表記が入る割合(%)")
print(t.to_string())
w = c.assign(ban=c.ctx == "禁止が読み込まれた").groupby(["user_id", "ban"]).tr.mean().unstack().dropna()
d = (w[True] - w[False]) * 100
rng = np.random.default_rng(91)
bs = [d.sample(len(d), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)]
print(f"\n同じ人の中(両方ある {len(d)} 人): 禁止あり {w[True].mean() * 100:.1f}% 対 なし {w[False].mean() * 100:.1f}%、差 {d.mean():+.1f} [{np.percentile(bs, 2.5):+.1f}, {np.percentile(bs, 97.5):+.1f}]")
ex = ctx[ctx.k == 2].content.map(lambda t: " ".join(t[max(0, re.search(r'(?i)co-?author', t).start() - 80): re.search(r'(?i)co-?author', t).end() + 40].split()))
print("禁止の書き方の例:")
for x in ex.drop_duplicates().sample(min(5, ex.nunique()), random_state=1):
    print("  ", x[:140])
# 確かめ: 禁止が読み込まれた後の commit だけ(同じセッションで、最初に禁止が読み込まれた行より後)
bt = con.sql("""select session_id, turn_number t, content from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type in ('attachment', 'system_injected') and content ilike '%co-author%'""").df()
bt = bt[bt.content.map(kind) == 2].groupby("session_id").t.min()
ca = con.sql(f"""select session_id, turn_number t, regexp_matches(command, '{TR}') tr from 'data/derived/tool_calls_cond.parquet'
                 where not is_entireio and action = 'git_commit' and command is not null and outcome = 'ok'""").df()
ca = ca[ca.session_id.isin(bt.index)]
ca["after"] = ca.t > ca.session_id.map(bt)
print("\n禁止が読み込まれたセッションの commit を、読み込まれた前・後に分けた表記の割合(%)")
print(ca.groupby("after").tr.agg(["size", "mean"]).assign(mean=lambda x: (x["mean"] * 100).round(1)).rename(index={False: "前", True: "後"}).to_string())

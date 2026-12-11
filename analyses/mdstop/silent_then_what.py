"""2026-12-10: 黙って止めた人は、そのあと何を言うのか。

なぜ
  主張 117 で「人の割り込みの約半分(47.2%)は黙って止めた」(`[Request interrupted by user]` だけ)
  と分かった。だが**言語化が遅れているだけ**かもしれない——止めたあとの turn で理由を言っている可能性。
    次の turn で中身のあることを言っている → 判断は言語化されている(時機がずれているだけ)
    次の turn でも中身が無い・作業の指示だけ   → 判断は本当に言語化されていない
  主張 105(止めの 65.9% は前もって書けない)の「書けない」が
  「書く気が無い」なのか「言葉にならない」なのかに関わる。

やったこと
  単位は「黙って止めた」中断(`turn_interrupts` の 中身なし、1,445 件)。
  そのセッションで、**止めた turn より後の、いちばん近い人の発話**を引く
  (`[Request interrupted by user]` だけの発話は飛ばす)。
  その発話を次の 4 つに分ける(語の一致。例を読んで確かめる):
    理由を言った … なぜ止めたかの説明(違う・間違い・そうじゃない・やめて・待って など)
    別の指示     … 次にやることの指示(〜して・〜を作って など)
    短い合図     … 15 字未満(continue・ok など)
    そのほか
  あわせて、止めてから次の発話までの**間**(秒)も出す。
  比べる相手として、**言葉つきで止めた中断**の次の発話も同じように分ける(正の対照に近い)。

出力
  data/derived/silent_then_what.csv
  data/derived/audit_samples/silent_then_what.tsv(読む用 30 件)

再現手順
  docker compose run --rm -T app python analyses/mdstop/silent_then_what.py(約 2 分)
"""
import os
import re

import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)
os.makedirs("data/derived/audit_samples", exist_ok=True)

INT = re.compile(r"^\s*\[Request interrupted by user\]?\s*$")
# 2026-12-10: はじめ英語中心の印で、日本語・中国語・韓国語の否定や訂正を拾えず
# 「そのほか」48.9% に中身のある発話が落ちていた(主張 118 の限界)。**多言語**に広げた。
WHY = re.compile(r"(?i)\b(?:no|not|wrong|don'?t|do not|stop|wait|why|instead|actually|nope|revert|undo"
                 r"|that'?s not|hold on|nevermind|never mind|mistake|incorrect)\b"
                 r"|違う|間違|そうじゃ|じゃなく|ではなく|やめ|待って|なんで|戻して|やり直|いらない|不要"
                 r"|不是|不要|不對|不对|錯|错|等一下|先别|先別"
                 r"|아니|틀렸|잠깐|하지\s*마|말고")
ORD = re.compile(r"(?i)\b(?:please|can you|could you|let'?s|make|add|create|update|run|fix|write|use|change"
                 r"|implement|remove|set)\b"
                 r"|して|やって|作って|直して|変えて|ください|してほしい"
                 r"|请|請|帮我|幫我"
                 r"|해줘|하세요|해주세요")

it = con.sql("""select session_id, t, "中身なし" nn from 'data/derived/turn_interrupts.parquet'
                where t_call is not null""").df()
it["nn"] = it.nn.fillna(False).astype(bool)
p = con.sql("""select session_id, turn_number, timestamp, content
               from 'data/swe-chat/conversations.parquet'
               where turn_type='user_prompt' and content is not null""").df()
p["timestamp"] = pd.to_datetime(p.timestamp, utc=True)
p = p.sort_values(["session_id", "turn_number"])
p["本物"] = ~p.content.map(lambda x: bool(INT.match(str(x))))
print(f"中断 {len(it):,}(黙って止めた {int(it.nn.sum()):,})・人の発話 {len(p):,}")

# セッションごとに、止めた turn より後の最初の「本物の発話」を引く
nxt = {}
for sid, g in p[p.本物].groupby("session_id"):
    nxt[sid] = (g.turn_number.values, g.content.values, g.timestamp.values)
base = p.groupby(["session_id", "turn_number"]).timestamp.first()

rows = []
for _, r in it.iterrows():
    v = nxt.get(r.session_id)
    if v is None:
        continue
    k = np.searchsorted(v[0], r.t, side="right")
    if k >= len(v[0]):
        continue
    t0 = base.get((r.session_id, r.t))
    gap = (pd.Timestamp(v[2][k], tz="UTC") - t0).total_seconds() if t0 is not None and pd.notna(t0) else np.nan
    rows.append({"session_id": r.session_id, "黙って": bool(r.nn), "次の発話": str(v[1][k]),
                 "次までの秒": gap, "turn差": int(v[0][k] - r.t)})
d = pd.DataFrame(rows)
print(f"次の発話が取れた中断 {len(d):,}(黙って止めた {int(d.黙って.sum()):,})")

d["短い合図"] = d.次の発話.str.len() < 15
d["理由を言った"] = ~d.短い合図 & d.次の発話.str.contains(WHY, regex=True)
d["別の指示"] = ~d.短い合図 & ~d.理由を言った & d.次の発話.str.contains(ORD, regex=True)
d["そのほか"] = ~d.短い合図 & ~d.理由を言った & ~d.別の指示
K = ["理由を言った", "別の指示", "短い合図", "そのほか"]
t = d.groupby("黙って")[K].mean().mul(100).round(1)
t["件数"] = d.groupby("黙って").size()
t["次までの秒(中央値)"] = d.groupby("黙って").次までの秒.median().round(1)
t["turn差(中央値)"] = d.groupby("黙って").turn差.median()
t.index = t.index.map({True: "黙って止めた", False: "言葉つきで止めた"})
t.to_csv("data/derived/silent_then_what.csv")
print("\n== 止めたあと、次に何を言うか(%)==")
print(t.to_string())

s = d[d.黙って].sample(min(30, int(d.黙って.sum())), random_state=0)[["session_id", "次の発話", "次までの秒"]].copy()
s["次の発話"] = s.次の発話.map(lambda x: " ".join(str(x).split())[:200])
s["判定"] = ""
s.to_csv("data/derived/audit_samples/silent_then_what.tsv", sep="\t", index=False)
print("\n読む用 30 件を data/derived/audit_samples/silent_then_what.tsv に書いた")

"""FFF2: push でも「頼まない」ことで人に残しているか(EEE2 の push 版)。
エージェントが commit したセッションで、その後に人が push を頼む割合を、push を自分でやる人(全期間の行動の項目で push が「人がやる」)と
任せる人(「任せる」)で比べる。エージェントの push の直前の発話が push を頼んでいた割合も出す。

何をするか:
  1. 人の型: humanmd_method.load() の t から、全期間の人×行為の場面で behavior_items(X 0.8、M 5)を作り、push の型を取る。
  2. エージェントの呼び出し: conversations.parquet の Claude Code の tool_use の command に `git commit` / `git push` が出るもの。
  3. 頼む語 REQ: 300 字以下の人の発話で push を頼む形(push it / go ahead and push / commit and push / please push / then push /
     "push" 1 語 / プッシュして・pushして)。否定(don't push / no push / not push)は除く。例を出して読む(seed 0)。
  4. (a) エージェントが commit したセッション: commit の後に頼む語の発話があるか(セッション単位)。
     (b) エージェントの push: 直前の人の発話が頼む語に当たるか。人ごとの平均も出す。
使ったデータ: humanmd_method.load() の入力、data/swe-chat/conversations.parquet
出力: data/derived/push_request.csv
再現: humanmd_method.py と同じ前提で docker compose run --rm -T app python analyses/method/push_request.py
結果(2026-12-04): 頼む語の例 15 件中 14 件が正しい。commit の後に push を頼んだ割合(人の平均): 人がやる 7%(71 人)・任せる 7%(45 人)。
  エージェントの push の直前に頼んでいた割合(人の平均): 人がやる 19%・任せる 12%。
"""
import re
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "analyses/method")
from humanmd_method import behavior_items, load  # noqa: E402

ses, t, v = load()
B = behavior_items(t)
typ = B[(B.何を == "push") & (B.条件 == "—")].set_index("user_id")["どう確認するか"]
typ = typ[typ.isin(["人がやる", "任せる"])]
print("push の型:", typ.value_counts().to_dict())
con = duckdb.connect()
us = ses[ses.user_id.isin(set(typ.index))][["session_id", "user_id"]]
con.register("us", us)
E = con.sql("""select c.session_id, c.turn_number t, case when regexp_matches(c.command, 'git push') then 'push' else 'commit' end kind
               from 'data/swe-chat/conversations.parquet' c
               where c.agent = 'Claude Code' and c.turn_type = 'tool_use' and regexp_matches(coalesce(c.command, ''), 'git (commit|push)\\b')
                 and c.session_id in (select session_id from us)""").df().merge(us, on="session_id")
E["type"] = E.user_id.map(typ)
con.register("e", E[["session_id"]].drop_duplicates())
P = con.sql("""select session_id, turn_number t, content from 'data/swe-chat/conversations.parquet'
               where turn_type = 'user_prompt' and session_id in (select session_id from e)
                 and not regexp_matches(content, '^\\s*(<|Caveat:|\\[Request interrupted)')""").df()
REQ = re.compile(r"^\s*push\s*[.!]?\s*$|\b(go ahead (and )?|please |pls |ok,? |now |then |and |just |can you |you can |commit (and|&|\+) )push\b"
                 r"|\bpush (it|this|that|them|now|the (changes|branch|commit)|to (main|master|origin|remote))\b|プッシュ(して|お願い)|push ?して", re.I)
NEG = re.compile(r"\b(don'?t|do not|no|not|never|without)\s+(\w+\s+){0,2}push", re.I)
P["req"] = P.content.map(lambda s: len(str(s)) <= 300 and bool(REQ.search(str(s))) and not NEG.search(str(s)))
print("頼む語に当たった発話の例(seed 0):")
for s in P[P.req].sample(min(15, int(P.req.sum())), random_state=0).content:
    print("  -", " ".join(str(s).split())[:120])
rows = []
for (s, kind), g in E.groupby(["session_id", "kind"]):
    p = P[P.session_id == s]
    u = g.user_id.iloc[0]
    if kind == "commit":
        rows.append(dict(session_id=s, user_id=u, type=typ[u], kind="commit の後に頼んだ", req=bool(p[p.t > g.t.min()].req.any())))
    else:
        for x in g.itertuples():
            b = p[p.t < x.t]
            rows.append(dict(session_id=s, user_id=u, type=typ[u], kind="push の直前に頼んだ", req=bool(len(b) and b.sort_values("t").req.iloc[-1])))
R = pd.DataFrame(rows)
R.to_csv("data/derived/push_request.csv", index=False)
print("\nセッション・呼び出し単位 と 人ごとの平均:")
a = R.groupby(["type", "kind"]).req.agg(["size", "mean"])
b = R.groupby(["type", "kind", "user_id"]).req.mean().groupby(["type", "kind"]).agg(["size", "mean"]).rename(columns={"size": "users", "mean": "user_mean"})
print(a.join(b).round(2).to_string())

# ---- 先回りの跡(2026-12-04): エージェントが commit したセッションで、同じセッションでエージェントが push しようとした割合(人の平均)と、
# そのセッションの後に人が自分で push した(self)割合。人がやる人では、エージェントが push に行く前にセッションが終わり、人が push するか。 ----
tc = t[(t.A == "commit") & (t.attempt > 0)][["session_id", "user_id"]].drop_duplicates()
tp = t[t.A == "push"].set_index("session_id")
tc["agent_push"] = tc.session_id.map(tp.attempt).fillna(0) > 0
tc["human_push"] = tc.session_id.map(tp.self).fillna(False).astype(bool)
tc = tc[tc.user_id.isin(set(typ.index))]
tc["type"] = tc.user_id.map(typ)
pu = tc.groupby(["type", "user_id"])[["agent_push", "human_push"]].mean().groupby("type").agg(["mean", "size"])
print("\nエージェントが commit したセッションで: 同じセッションでエージェントが push しようとした / 人が自分で push した(人の平均)")
print(pu.round(2).to_string())

# ---- 前もって頼んだか(2026-12-04): エージェントの push より前の、同じセッションのどれかの人の発話が push を頼んでいたか(直前に限らない)。
# 長い作業指示の中の「commit and push」も拾うため、ここでは 300 字の制限を外す(否定は除く)。前のセッションは見ない。 ----
P["req_any"] = P.content.map(lambda s: bool(REQ.search(str(s))) and not NEG.search(str(s)))
rows2 = []
for x in E[E.kind == "push"].itertuples():
    p = P[(P.session_id == x.session_id) & (P.t < x.t)]
    rows2.append(dict(user_id=x.user_id, type=x.type, any_before=bool(p.req_any.any()), first_prompt=bool(len(p) and p.sort_values("t").req_any.iloc[0])))
R2 = pd.DataFrame(rows2)
print("\nエージェントの push の前に、同じセッションのどこかで push を頼んでいた割合 / 最初の発話で頼んでいた割合(呼び出し単位と人の平均):")
a2 = R2.groupby("type")[["any_before", "first_prompt"]].mean()
b2 = R2.groupby(["type", "user_id"])[["any_before", "first_prompt"]].mean().groupby("type").mean().add_suffix("_人")
print(a2.join(b2).round(2).to_string())

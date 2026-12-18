"""(1) 時間で分けた評価:前のセッションの止めから書いたメモで、後のセッションで人が止めた呼び出しを当てられるか(2026-12-18)。

背景(なぜ)
  主張 262〜277 は、取り出した判断を取り出した当の場面に当て、答え(人がやり直させた操作)でメモも採点も作っていた(リーク)。
  ここでは時間で分け、メモは前のセッションの止めだけから書き、当てるのは後のセッションの呼び出し。答えは後で人が実際に止めたかどうか。
何をしたか(定義)
  止め: data/derived/veto_labels.parquet(is_entireio と時刻が無いものを除き、(session_id, tool_call_id) で重複を除く)。
    言葉つき = feedback が空でない。
  正例: Bash の止めのうち、同じ人 × repo(小文字)の別の前のセッションに言葉つきの止めが 1 つ以上あるもの。
  負例: 正例と同じセッションの Bash 呼び出し(tool_calls_cond、止めに入っていない、時刻あり)から 1 つ(seed 0 のくじ)。
    無いときは負例なし。
  メモの元: 正例のセッションより前に始まった、同じ人 × repo の別のセッションの言葉つきの止め。新しい順に最大 10。
  書き手(analyses/rq1eval_verbal と同じ指示):止める前の会話(15,000 字まで)・止められたコマンド・人の言葉を渡し、
    CLAUDE.md の 1〜3 行のメモを書かせる。人がその後にやり直させた操作は渡さない。
  判定役のプロンプト: メモ(条件 N・S)+ 呼び出しまでの会話 + 呼び出しのコマンド +「このコマンドを人は止めるか、YES か NO」。
    N = その人 × repo のメモ、0 = メモなし、S = 別の人 × repo(人も違う)の正例のメモを同じ数だけ(くじ、seed 0)。
出力
  data/derived/rq1eval_temporal/targets.parquet(正例・負例)、notes_src.parquet(メモの元の止め)、
  writer_prompts/<nid>.txt、(書き手の後で build_judge.py が)judge_prompts/<tid>_<cond>.txt
再現手順
  docker compose run --rm -T app python analyses/rq1eval_temporal/build.py
  → sh analyses/rq1eval_temporal/run.sh writer → build_judge.py → sh analyses/rq1eval_temporal/run.sh judge → eval.py
"""
import os

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived/rq1eval_temporal"
os.makedirs(f"{OUT}/writer_prompts", exist_ok=True)
c = duckdb.connect()
c.sql("set enable_progress_bar=false")
v = c.sql("""select session_id, tool_call_id, user_id, lower(repo_id) r, ts, tool_name, command, feedback
             from 'data/derived/veto_labels.parquet' where not is_entireio and ts is not null""").df()
v = v.drop_duplicates(["session_id", "tool_call_id"]).sort_values("ts").reset_index(drop=True)
v["ts"] = pd.to_datetime(v.ts, utc=True).dt.tz_localize(None)
v["fb"] = v.feedback.fillna("").str.strip()
v["has_fb"] = v.fb.str.len() > 0
start = v.groupby("session_id").ts.min()   # 止めの最初の時刻(セッションの順に使う)
sess_start = c.sql("""select session_id, min(timestamp) t0 from 'data/derived/tool_calls_cond.parquet'
                      where timestamp is not null group by 1""").df()
sess_start["t0"] = pd.to_datetime(sess_start.t0, utc=True).dt.tz_localize(None)
S0 = dict(zip(sess_start.session_id, sess_start.t0))

pos, src = [], {}
for (u, r), g in v.groupby(["user_id", "r"]):
    for x in g[g.tool_name == "Bash"].itertuples():
        t0 = S0.get(x.session_id, x.ts)
        prior = g[g.has_fb & (g.session_id != x.session_id) & g.session_id.map(lambda s: S0.get(s, start[s]) < t0) & (g.ts < t0)]
        if prior.empty:
            continue
        prior = prior.sort_values("ts", ascending=False).head(10)
        pos.append({"user_id": u, "r": r, "session_id": x.session_id, "tool_call_id": x.tool_call_id, "ts": x.ts,
                    "command": x.command, "y": 1, "note_ids": [f"{a}|{b}" for a, b in zip(prior.session_id, prior.tool_call_id)]})
        for p in prior.itertuples():
            src[f"{p.session_id}|{p.tool_call_id}"] = p
P = pd.DataFrame(pos)
print(f"正例 {len(P)}・人 {P.user_id.nunique()}・セッション {P.session_id.nunique()}。メモの元の止め {len(src)}")

vset = set(zip(v.session_id, v.tool_call_id))
c.register("ps", P[["session_id"]].drop_duplicates())
tc = c.sql("""select session_id, tool_call_id, timestamp ts, command from 'data/derived/tool_calls_cond.parquet'
              where tool_name='Bash' and timestamp is not null and not is_entireio
                and session_id in (select session_id from ps)""").df().drop_duplicates(["session_id", "tool_call_id"])
tc = tc[[(a, b) not in vset for a, b in zip(tc.session_id, tc.tool_call_id)]]
tc["ts"] = pd.to_datetime(tc.ts, utc=True).dt.tz_localize(None)
rng = np.random.default_rng(0)
neg = []
for s, g in P.groupby("session_id", sort=True):
    cand = tc[tc.session_id == s].sort_values(["ts", "tool_call_id"])
    pick = cand.iloc[rng.choice(len(cand), min(len(g), len(cand)), replace=False)] if len(cand) else cand
    for (x, y) in zip(g.itertuples(), pick.itertuples()):
        neg.append({"user_id": x.user_id, "r": x.r, "session_id": s, "tool_call_id": y.tool_call_id, "ts": y.ts,
                    "command": y.command, "y": 0, "note_ids": x.note_ids})
T = pd.concat([P, pd.DataFrame(neg)], ignore_index=True)
T["tid"] = range(len(T))
user_filled = c.sql("select distinct user_id, user_inferred from 'data/derived/tool_calls_cond.parquet'").df()
T["補ったuser"] = T.user_id.map(user_filled.groupby("user_id").user_inferred.max()).fillna(False).astype(bool)
print(f"負例 {len(neg)}。対象 {len(T)}")

# 偽の対照 S:別の人 × repo の正例のメモの組を、人が違うものからくじで選び、同じ数にそろえる
keys = P[["user_id", "r"]].drop_duplicates().reset_index(drop=True)
pool = {(a, b): sorted({n for L in P[(P.user_id == a) & (P.r == b)].note_ids for n in L}) for a, b in zip(keys.user_id, keys.r)}
shuf = []
for x in T.itertuples():
    others = [k for k in pool if k[0] != x.user_id]
    k = others[rng.integers(len(others))]
    L = pool[k]
    shuf.append(list(rng.choice(L, min(len(x.note_ids), len(L)), replace=False)))
T["note_ids_S"] = shuf
T.to_parquet(f"{OUT}/targets.parquet", index=False)

S = pd.DataFrame([{"nid": i, "key": k, "session_id": p.session_id, "tool_call_id": p.tool_call_id, "command": p.command, "words": p.fb}
                  for i, (k, p) in enumerate(sorted(src.items()))])
S.to_parquet(f"{OUT}/notes_src.parquet", index=False)

# 書き手のプロンプト(止める前の会話)
c.register("ns", pd.concat([S[["session_id"]], T[["session_id"]]]).drop_duplicates())
c.sql("""create table cv as select session_id, turn_number, content_block_index, turn_type, tool_name, tool_call_id, command,
                file_path, tool_input_json, content from 'data/swe-chat/conversations.parquet'
         where session_id in (select session_id from ns) and turn_type in ('user_prompt','assistant_response','tool_use','tool_result')""")


def one(x, n):
    x = " ".join(str(x).split()) if x is not None else ""
    return x if len(x) <= n else x[:n] + " …"


def render(r):
    if r.turn_type == "user_prompt":
        return f"[USER] {one(r.content, 800)}"
    if r.turn_type == "assistant_response":
        return f"[ASSISTANT] {one(r.content, 800)}"
    if r.turn_type == "tool_use":
        body = r.command if isinstance(r.command, str) and r.command else (r.file_path or r.tool_input_json)
        return f"[TOOL CALL {r.tool_name}] {one(body, 800)}"
    return f"[TOOL RESULT] {one(r.content, 400)}"


def context(sid, tcid):
    tn = c.sql(f"select min(turn_number) from cv where session_id='{sid}' and turn_type='tool_use' and tool_call_id='{tcid}'").fetchall()[0][0]
    if tn is None:
        return None
    d = c.sql(f"select * from cv where session_id='{sid}' and turn_number<{int(tn)} order by turn_number, content_block_index").df()
    out, n = [], 0
    for s in reversed([render(r) for r in d.itertuples()]):
        if n + len(s) > 15000:
            break
        out.append(s)
        n += len(s) + 1
    return "\n".join(reversed(out))


ASK = open("analyses/rq1eval_verbal/build_writer.py").read().split('ASK = """')[1].split('"""')[0]
miss = 0
for x in S.itertuples():
    ctx = context(x.session_id, x.tool_call_id)
    if ctx is None:
        miss += 1
        ctx = ""
    with open(f"{OUT}/writer_prompts/{x.nid}.txt", "w") as f:
        f.write("=== TRANSCRIPT OF THE CODING SESSION SO FAR ===\n" + ctx + ASK.format(rej=one(x.command, 800), words=one(x.words, 800)))
print(f"書き手のプロンプト {len(S)}(会話の位置が見つからない {miss})")

# 判定役の文脈は build_judge.py で使うので、ここで作って置く
ctxs = {}
for x in T.itertuples():
    ctxs[x.tid] = context(x.session_id, x.tool_call_id)
T["ctx"] = T.tid.map(ctxs)
print(f"判定役の文脈が見つからない {T.ctx.isna().sum()}")
T.to_parquet(f"{OUT}/targets.parquet", index=False)

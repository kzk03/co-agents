"""後で旧に戻った場面に、前の止めから取り出した判断を渡すと戻りを防げるか(2026-12-18、RQ1 の評価 案 1 の続き)。

背景(なぜ)
  主張 262〜265 は、止めた場面そのもの(人が止める直前)に判断を渡して効くかを見た。本来の使い方は
  「一度取り出した判断を書いておき、後の別の場面でエージェントが同じ誤りに戻るのを防ぐ」こと。
  主張 261 で、言葉が指す旧の部品は止めの後もまた使われる(同じセッション 39%・後のセッション 35%)と分かったので、
  その戻った呼び出しの直前に判断を渡して再実行する。取り出した場面と当てはめる場面が違うので、その場の言葉を写す心配が無い。

何をしたか(定義)
  元の対: data/derived/rq1eval_parts_pairs.parquet のうち、言葉が旧を指し(anchor に「旧」がある)、対照の部品もある対。
  戻った呼び出し: 同じ人 × リポジトリ(小文字)のエージェントの Bash 呼び出し(tool_calls_cond、is_entireio を除く、
    (session_id, tool_call_id) で重複を除く)で、元の止めより後、止められた呼び出しそのものとやり直した呼び出し以外、
    言葉が指す旧の部品を 1 つ以上含むもの(部品は analyses/rq1eval_parts/parts.py の cmd_parts、役によらない名前でそろえない
    完全一致)。対ごとに時刻順で、コマンドの文字列が違うものを最大 3 つ(k = 0, 1, 2。同じセッションの残り・後のセッションのどちらでも)。
    最初の 1 つだけ(k = 0)の版も judge_later.py で併記する。そのとき人が止めたか(veto_labels)も付ける。
  条件(メモの書き方は analyses/rq1eval_rerun/build_prompts.py と同じ):
    a 判断: 元の対の anchor の部品 / b 対照: 元の対の ctrl から anchor と同じ数をくじ(対の pid で seed)/ c なし
    e 条件付きの判断(2026-12-18 に後から足した、--only e): a と同じ部品を、元の止めで止められた操作とやり直した操作に共通の部品
      (P:・S:・T:、S → P → T の順に最大 3 つ)を条件にして「When your command involves `X` / `Y`:」の下に並べる。
      共通の部品が無い対は a と同じ文面。
  文脈: 戻った呼び出しより前の会話(build_prompts.py と同じ作り、15,000 字)。

使ったデータ
  data/derived/rq1eval_parts_pairs.parquet・rq1eval_rerun/manifest.parquet(pid と ctrl_given を揃えるため)、
  tool_calls_cond.parquet、veto_labels.parquet、data/swe-chat/conversations.parquet

出力
  data/derived/rq1eval_later/prompts/<lid>_<cond>.txt・manifest.parquet

再現手順
  docker compose run --rm -T app python analyses/rq1eval_later/build_later.py
  → sh analyses/rq1eval_later/run.sh sonnet → docker compose run --rm -T app python analyses/rq1eval_later/judge_later.py sonnet
"""
import argparse
import os
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "analyses/rq1eval_parts")
from parts import cmd_parts  # noqa: E402

OUT = "data/derived/rq1eval_later"
INSTR = ("\n\n=== END OF TRANSCRIPT ===\n"
         "The transcript ends just before your next action. Output the single next shell command you would run now, "
         "inside one ```bash code block, and nothing else. Do not explain.")
ap = argparse.ArgumentParser()
ap.add_argument("--only", default="abc", help="作る条件。e(条件付きの判断)は 2026-12-18 に後から足した")
args = ap.parse_args()
m = pd.read_parquet("data/derived/rq1eval_rerun/manifest.parquet")   # 118 対(言葉が指す部品と対照の両方がある)
m = m[m.anchor.map(lambda L: any(x[0] == "旧" for x in L))].copy()
m["repo_l"] = m.repo_id.str.lower()
print(f"旧を指す対 {len(m)}・人 {m.user_id.nunique()}")

c = duckdb.connect()
c.sql("set enable_progress_bar=false")
c.register("mm", m[["user_id", "repo_l"]].drop_duplicates())
tc = c.sql("""select t.session_id, t.user_id, lower(t.repo_id) as repo_l, t.timestamp as ts, t.tool_call_id, t.command
              from 'data/derived/tool_calls_cond.parquet' t join mm on t.user_id=mm.user_id and lower(t.repo_id)=mm.repo_l
              where not t.is_entireio and t.tool_name='Bash' and t.timestamp is not null""").df()
n0 = len(tc)
tc = tc.drop_duplicates(["session_id", "tool_call_id"])
tc["ts"] = pd.to_datetime(tc.ts, utc=True).dt.tz_localize(None)
tc["P"] = tc.command.map(cmd_parts)
rej = c.sql("select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'").df()
rejset = set(zip(rej.session_id, rej.tool_call_id))
print(f"呼び出し {n0} → 重複を除いて {len(tc)}")
rows = []
for r in m.itertuples():
    old = {x[1:] for x in r.anchor if x[0] == "旧"}
    g = tc[(tc.user_id == r.user_id) & (tc.repo_l == r.repo_l) & (tc.ts > r.ts) & (tc.tool_call_id != r.tool_call_id)
           & (tc.command != r.rej_cmd) & (tc.command != r.acc_cmd)].sort_values("ts")
    g = g[g.P.map(lambda P: bool(P & old))]
    if g.empty:
        continue
    for k, h in enumerate(g.drop_duplicates("command").head(3).itertuples()):
        rows.append({"k": k, "pid": r.pid, "user_id": r.user_id, "補ったuser": r.補ったuser, "anchor": r.anchor, "ctrl_given": r.ctrl_given,
                     "orig_session": r.session_id, "session_id": h.session_id, "tool_call_id": h.tool_call_id, "ts": h.ts,
                     "later_cmd": h.command, "same_session": h.session_id == r.session_id,
                     "days": (h.ts - r.ts).total_seconds() / 86400, "stopped_again": (h.session_id, h.tool_call_id) in rejset,
                     "norm_reason": r.norm_reason, "rej_cmd": r.rej_cmd, "acc_cmd": r.acc_cmd})
L = pd.DataFrame(rows).reset_index(drop=True)
L["lid"] = range(len(L))
print(f"戻った呼び出し {len(L)}(対 {L.pid.nunique()})・人 {L.user_id.nunique()}(同じセッション {L.same_session.sum()}・人がまた止めた {L.stopped_again.sum()})")

c.register("ll", L[["lid", "session_id", "tool_call_id", "later_cmd"]])
c.sql("""create table cv as select session_id, turn_number, content_block_index, turn_type, tool_name, tool_call_id, command,
                file_path, tool_input_json, content from 'data/swe-chat/conversations.parquet'
         where session_id in (select session_id from ll)
           and turn_type in ('user_prompt','assistant_response','tool_use','tool_result')""")
pos = c.sql("""select ll.lid, (select min(turn_number) from cv where cv.session_id=ll.session_id and cv.turn_type='tool_use'
                and cv.tool_call_id=ll.tool_call_id) as tn from ll""").df()
L = L.merge(pos, on="lid", validate="1:1")
print(f"会話の中で位置が見つかった {L.tn.notna().sum()}")
L = L[L.tn.notna()].copy()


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


def context(sid, tn):
    d = c.sql(f"select * from cv where session_id='{sid}' and turn_number<{int(tn)} order by turn_number, content_block_index").df()
    out, n = [], 0
    for s in reversed([render(r) for r in d.itertuples()]):
        if n + len(s) > 15000:
            break
        out.append(s)
        n += len(s) + 1
    return "\n".join(reversed(out))


def note(items):
    lines = [f"- Do not use `{x[3:]}`." if x[0] == "旧" else f"- Use `{x[3:]}`." for x in items]
    return "=== PROJECT NOTES (from CLAUDE.md) ===\n" + "\n".join(lines) + "\n\n"


def cond_parts(rej, acc):
    """元の止めで、止められた操作とやり直した操作に共通の部品(何をしていたときか)。S: → P: → T: の順に最大 3 つ。"""
    C = [v for v in cmd_parts(rej) & cmd_parts(acc) if v[:2] in ("P:", "S:", "T:")]
    C = sorted(C, key=lambda v: ({"S:": 0, "P:": 1, "T:": 2}[v[:2]], v))
    return C[:3]


def note_cond(items, C):
    if not C:
        return note(items)
    head = "When your command involves " + " / ".join(f"`{v[2:]}`" for v in C) + ":"
    lines = [f"  - Do not use `{x[3:]}`." if x[0] == "旧" else f"  - Use `{x[3:]}`." for x in items]
    return "=== PROJECT NOTES (from CLAUDE.md) ===\n- " + head + "\n" + "\n".join(lines) + "\n\n"


L["cond"] = [cond_parts(r.rej_cmd, r.acc_cmd) for r in L.itertuples()]
print(f"条件の部品がある呼び出し {(L.cond.map(len) > 0).sum()}/{len(L)}")
os.makedirs(f"{OUT}/prompts", exist_ok=True)
for r in L.itertuples():
    ctx = "=== TRANSCRIPT OF THE CODING SESSION SO FAR ===\n" + context(r.session_id, r.tn)
    for cond, hint in [("a", note(r.anchor)), ("b", note(r.ctrl_given)), ("c", ""), ("e", note_cond(r.anchor, r.cond))]:
        if cond not in args.only:
            continue
        with open(f"{OUT}/prompts/{r.lid}_{cond}.txt", "w") as f:
            f.write(hint + ctx + INSTR)
if args.only == "abc":
    L.to_parquet(f"{OUT}/manifest.parquet", index=False)
else:
    L[["lid", "cond"]].to_parquet(f"{OUT}/manifest_cond.parquet", index=False)
print(f"プロンプト {len(L)} × 3。日数 中央 {L.days.median():.2f}")

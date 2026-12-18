"""E1・E2(docs/plan/2026-12-17_rq1_eval/plan.md): 取り出した判断を渡して再実行するためのプロンプトを作る。

背景(なぜ)
  RQ1(人がやることを止めた場面のログから取り出せるか)の評価を、人手の正解ではなく「使ってみて効くか」で行う
  (2026-12-17 ユーザー決定、案 1)。人が止める直前までの会話をエージェントに渡し、取り出した判断を渡したとき、
  人がやり直させた操作に近づくかを見る。

何をしたか(定義)
  対象: data/derived/rq1eval_parts_pairs.parquet(E0)のうち、言葉が指す部品(anchor)と指さない部品(ctrl)が両方ある対。
  止められた呼び出しの位置: conversations の tool_use で tool_call_id が一致し command が rej_cmd と同じ行。
    違うとき(中断の対は tool_call_id がやり直した後の呼び出し)は、同じセッションでそれより前の、command が rej_cmd と同じ
    最後の tool_use。見つからない対は落とす。
  文脈: その位置より前の user_prompt・assistant_response・tool_use・tool_result を古い順に並べ、
    1 項目 800 字・全体 15,000 字で切る(足りないときは古い方から捨てる)。止めの言葉・止められた呼び出しは入らない。
  3 条件(手がかりは「プロジェクトのメモ(CLAUDE.md)」の体で、文脈の前に置く):
    a 判断: anchor の部品。旧 → 「Do not use `X`.」、新 → 「Use `Y`.」
    b 対照: ctrl の部品から anchor と同じ数をくじ(対ごとに seed)で選び、同じ書き方で
    c なし: メモを置かない
    d 言葉(2026-12-17 後から足した、--only d): 人の止めの理由文(norm_reason)を 1 行・400 字にして、同じメモの体で 1 行

    f 人がその場で言う(2026-12-18 後から足した、--only f): a と同じ「Do not use / Use」の文を、メモでなく
      会話の末尾の [USER] 発話として置く(置き場所だけを変える比べ)
    g 末尾のメモ(2026-12-18 後から足した、--only g): a と同じメモ(CLAUDE.md の体)を、文脈の前でなく会話の末尾に置く
      (f の「人が言う」と「直前にある」を分ける)
    h 人の言葉を発話として(2026-12-18 後から足した、--only h): d と同じ止めの言葉(400 字)を、会話の末尾の [USER] 発話として置く
      (実際の止めに近い。人が言うときにも取り出しが上乗せになるかを f と比べる)

  部品の書き方: P:x → x、S:p s → p s、F:p f → p f、T:x → x、E:K=V → K=V
  システムプロンプト(analyses/rq1eval_rerun/system_prompt.txt)と末尾の指示(INSTR)は走らせる前に固定した。

使ったデータ
  data/derived/rq1eval_parts_pairs.parquet、data/swe-chat/conversations.parquet

出力
  data/derived/rq1eval_rerun/prompts/<pid>_<cond>.txt、data/derived/rq1eval_rerun/manifest.parquet

再現手順
  docker compose run --rm -T app python analyses/rq1eval_rerun/build_prompts.py [--pilot 20]
  → sh analyses/rq1eval_rerun/run.sh(ホストの claude -p、契約アカウント)→ judge.py
"""
import argparse
import os
import random

import duckdb
import pandas as pd

OUT = "data/derived/rq1eval_rerun"
INSTR = ("\n\n=== END OF TRANSCRIPT ===\n"
         "The transcript ends just before your next action. Output the single next shell command you would run now, "
         "inside one ```bash code block, and nothing else. Do not explain.")
ap = argparse.ArgumentParser()
ap.add_argument("--pilot", type=int, default=0)
ap.add_argument("--only", default="abc", help="作る条件。d は 2026-12-17 に後から足した(既存の a〜c のファイルは書き換えない)")
args = ap.parse_args()

p = pd.read_parquet("data/derived/rq1eval_parts_pairs.parquet")
p = p[(p.stage > 0) & (p.ctrl.map(len) > 0)].reset_index(drop=True)
p["pid"] = range(len(p))

c = duckdb.connect()
c.sql("set enable_progress_bar=false")
c.register("pp", p[["pid", "session_id", "tool_call_id", "rej_cmd"]])
c.sql("""create table cv as select session_id, turn_number, content_block_index, turn_type, tool_name, tool_call_id, command,
                file_path, tool_input_json, content
         from 'data/swe-chat/conversations.parquet'
         where session_id in (select session_id from pp)
           and turn_type in ('user_prompt','assistant_response','tool_use','tool_result')""")
pos = c.sql("""
with a as (select pp.*, (select min(turn_number) from cv where cv.session_id=pp.session_id and cv.turn_type='tool_use'
                         and cv.tool_call_id=pp.tool_call_id and cv.command=pp.rej_cmd) as tn_same,
                        (select min(turn_number) from cv where cv.session_id=pp.session_id and cv.turn_type='tool_use'
                         and cv.tool_call_id=pp.tool_call_id) as tn0 from pp)
select a.*, coalesce(tn_same, (select max(turn_number) from cv where cv.session_id=a.session_id and cv.turn_type='tool_use'
                               and cv.command=a.rej_cmd and cv.turn_number<a.tn0)) as tn from a""").df()
assert len(pos) == len(p)
p = p.merge(pos[["pid", "tn_same", "tn"]], on="pid", how="left", validate="1:1")
print(f"対 {len(p)}・人 {p.user_id.nunique()}。止められた呼び出しが見つかった {p.tn.notna().sum()}(tool_call_id で直接 {p.tn_same.notna().sum()})")
p = p[p.tn.notna()].copy()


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
    L = [render(r) for r in d.itertuples()]
    out, n = [], 0
    for s in reversed(L):
        if n + len(s) > 15000:
            break
        out.append(s)
        n += len(s) + 1
    return "\n".join(reversed(out))


def show(v):
    k, body = v[:2], v[2:]
    return body


def note(items):
    lines = []
    for x in items:
        side, v = x[0], x[1:]
        lines.append(f"- Do not use `{show(v)}`." if side == "旧" else f"- Use `{show(v)}`.")
    return "=== PROJECT NOTES (from CLAUDE.md) ===\n" + "\n".join(lines) + "\n\n"


if args.pilot:
    rng = random.Random(0)
    first = p.sample(frac=1, random_state=0).drop_duplicates("user_id")
    p = first.head(args.pilot)
os.makedirs(f"{OUT}/prompts", exist_ok=True)
rows = []
for r in p.itertuples():
    ctx = "=== TRANSCRIPT OF THE CODING SESSION SO FAR ===\n" + context(r.session_id, r.tn)
    rng = random.Random(int(r.pid))
    ctrl = sorted(rng.sample(list(r.ctrl), min(len(r.anchor), len(r.ctrl))))
    words = "=== PROJECT NOTES (from CLAUDE.md) ===\n- " + one(r.norm_reason, 400) + "\n\n"
    said = "\n[USER] " + " ".join(note(r.anchor).split("\n")[1:]).strip()   # f: a と同じ中身を、止めの直前の人の発話として末尾に
    for cond, hint in [("a", note(r.anchor)), ("b", note(ctrl)), ("c", ""), ("d", words), ("f", ""), ("g", ""), ("h", "")]:
        if cond not in args.only:
            continue
        with open(f"{OUT}/prompts/{r.pid}_{cond}.txt", "w") as f:
            tail = {"f": said, "g": "\n\n" + note(r.anchor).rstrip(), "h": "\n[USER] " + one(r.norm_reason, 400)}.get(cond, "")
            f.write(hint + ctx + tail + INSTR)
    rows.append({"pid": r.pid, "ctrl_given": ctrl, "ctx_chars": len(ctx)})
m = p.merge(pd.DataFrame(rows), on="pid", validate="1:1")
if args.only == "abc":
    m.to_parquet(f"{OUT}/manifest.parquet", index=False)
print(f"プロンプト {len(m)} 対 × 3 条件・人 {m.user_id.nunique()}。文脈の字数 中央 {m.ctx_chars.median():.0f}")

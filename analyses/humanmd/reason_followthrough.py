"""2026-12-10: worklog の保留TODO(2026-12-09時点、ユーザー「todoに入れておいて。全部やるのはやる」)に着手。
「理由の型 → 止めた後の形」という予測の枠組みをやめ、「理由の型ごとに、言われた具体的な内容が実際に
その後反映されたか」という実証的な枠組みに変える(claim18「手順の前提で止めたcommitの67%はすでにテストを
流していた」が原型)。claim90(follow-throughの内容一致)と同じ発想を、拒否・中断の理由文(veto_labels)に
広げる。見つける型の問いなので差の検定は不要、件数と具体例で報告する。

背景
  claim4・JJJ1 の「理由の型」(中身なし・質問・やり方の指定・場所・先に別の作業)は、理由文の言葉だけを
  分類していた。その先(言われた具体的な内容が、実際に次の行動で反映されたか)はまだ見ていなかった。
  veto_labels.parquet の reason_text は 90% が「次の指示」にすり替わっている(claim94)ため、ここでは
  本当に止めた理由として書かれた文(feedback 列、has_fb=True、471件・約16%)だけに絞る。

何をしたか
  1. veto_labels.parquet(has_fb=True、471件)から、止めた場面の後の最大5回の呼び出し(同じセッション、
     turn_number > t)を tool_calls_cond.parquet から取った。
  2. feedback の文を簡単な正規表現で型に分けた(手順の前提: 先に/before/first/need to ~ first、
     誤りの指摘: wrong/incorrect/bug/should not/that's not、場所・環境: worktree/branch/folder/path、
     やり方の指定: use/instead/let's/please do、その他)。
  3. 型ごとにseed0で件数を抜き(各型最大8件、計約30件)、feedbackと直後の呼び出しを
     data/derived/audit_samples/reason_followthrough_2026-12-10.csvに書き出し、目で読んで、直後の行動が
     言われた具体的な内容を実際に反映しているか(一致・部分一致・不一致・不明)を判定した。

使ったデータ
  data/derived/veto_labels.parquet、data/derived/tool_calls_cond.parquet

出力
  data/derived/audit_samples/reason_followthrough_2026-12-10.csv(読んだ例、判定列は手で追記)

再現手順
  docker compose run --rm -T app python analyses/humanmd/reason_followthrough.py(数秒、抜き取りのみ)
"""
import re

import duckdb
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")

vl = pd.read_parquet("data/derived/veto_labels.parquet")
vl = vl[vl.has_fb & vl.feedback.notna() & (vl.feedback.str.strip() != "")]
print(f"対象(has_fb=True) {len(vl):,} 件", flush=True)

PRECOND = re.compile(r"(?i)\b(before|first|need to first|after you|once you|先に|してから)\b")
MISTAKE = re.compile(r"(?i)\b(wrong|incorrect|bug|should not|shouldn'?t|that'?s not|not right|mistake|broken)\b")
PLACE = re.compile(r"(?i)\b(worktree|branch|folder|directory|path|here|there|this repo)\b")
HOWTO = re.compile(r"(?i)\b(use |instead|let'?s |please |should use|try using|rather than)\b")


def kind(s):
    if PRECOND.search(s):
        return "手順の前提"
    if MISTAKE.search(s):
        return "誤りの指摘"
    if HOWTO.search(s):
        return "やり方の指定"
    if PLACE.search(s):
        return "場所・環境"
    return "その他"


vl["kind"] = vl.feedback.map(kind)
print(vl.kind.value_counts(), flush=True)

nxt = con.sql("""select session_id, turn_number, action, tool_name, outcome, left(command, 200) command, file_path
                  from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()


def next_actions(sid, t, n=5):
    d = nxt[(nxt.session_id == sid) & (nxt.turn_number > t)].sort_values("turn_number").head(n)
    out = []
    for _, r in d.iterrows():
        desc = f"{r.action}"
        if pd.notna(r.file_path):
            desc += f" {r.file_path}"
        elif pd.notna(r.command):
            desc += f" {r.command[:80]}"
        out.append(f"{desc}({r.outcome})")
    return " | ".join(out) if out else "(次の呼び出し無し)"


rows = []
rng_seed = 0
import numpy as np
rng = np.random.default_rng(rng_seed)
for k, g in vl.groupby("kind"):
    n = min(8, len(g))
    samp = g.sample(n=n, random_state=rng_seed)
    for _, r in samp.iterrows():
        rows.append(dict(型=k, session_id=r.session_id, t=r.t, action=r.action, label_k3=r.label_k3,
                          feedback=r.feedback[:300], 直後の呼び出し=next_actions(r.session_id, r.t),
                          判定=""))

out = pd.DataFrame(rows)
out.to_csv("data/derived/audit_samples/reason_followthrough_2026-12-10.csv", index=False)
print(f"\n{len(out)} 件を data/derived/audit_samples/reason_followthrough_2026-12-10.csv に書き出した", flush=True)
print("done", flush=True)

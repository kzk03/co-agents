"""(2) 判断を言葉にした書き方:止めの場面から、答えを見せずに CLAUDE.md のメモを書かせるためのプロンプトを作る(2026-12-18)。

背景(なぜ)
  主張 262〜277 の再実行は、メモの部品を「人がやり直させた操作(=答え)」から作り、同じ部品で採点していて、リークしていた
  (2026-12-18 ユーザーの指摘)。また部品の形(Use `X` / Do not use `Y`)は判断として言葉になっておらず、いつ当てはまるか・なぜが
  抜けている(字面だけ従う・止めすぎの一因の見込み)。そこで、答えを見ない書き手に判断を言葉で書かせ、後の別の場面に当てる。
何をしたか(定義)
  対象: 後で旧に戻った呼び出しがある元の対(data/derived/rq1eval_later/manifest.parquet の pid)。
  書き手に渡すもの: 止める前の会話(analyses/rq1eval_rerun の <pid>_c.txt から末尾の指示を除いたもの、15,000 字まで)、
    エージェントが出して止められたコマンド(rej_cmd)、そのときの人の言葉(norm_reason、800 字まで)。
    人がやり直させたコマンド(acc_cmd)・後の場面・札は渡さない。
  指示: 将来のセッションのための CLAUDE.md のメモを 1〜3 行で。いつ当てはまるか・何をする/しないか・なぜ(分かる範囲)。
    その場限りの指示なら、その場限りと分かる書き方にする。
出力
  data/derived/rq1eval_verbal/writer_prompts/<pid>.txt
再現手順
  docker compose run --rm -T app python analyses/rq1eval_verbal/build_writer.py
  → sh analyses/rq1eval_verbal/run_writer.sh → build_later_v.py
"""
import os

import pandas as pd

R = "data/derived/rq1eval_rerun"
OUT = "data/derived/rq1eval_verbal/writer_prompts"
L = pd.read_parquet("data/derived/rq1eval_later/manifest.parquet")
man = pd.read_parquet(f"{R}/manifest.parquet").drop_duplicates("pid").set_index("pid")
END = "\n\n=== END OF TRANSCRIPT ==="


def one(x, n):
    x = " ".join(str(x).split())
    return x if len(x) <= n else x[:n] + " …"


ASK = """
=== WHAT HAPPENED NEXT ===
The agent proposed this command:
{rej}
The user rejected it and said:
"{words}"

=== YOUR TASK ===
Write a note for this project's CLAUDE.md so that the agent handles similar situations correctly in FUTURE sessions.
Write 1-3 lines of plain text (no code block, no heading). State when it applies, what to do or avoid, and why if the reason is known.
Do not guess details that are not supported by the transcript or the user's words.
If the user's instruction was only about that moment and should not become a lasting rule, write it so that this is clear.
Output only the note."""
os.makedirs(OUT, exist_ok=True)
pids = sorted(L.pid.unique())
for pid in pids:
    ctx = open(f"{R}/prompts/{pid}_c.txt").read()
    ctx = ctx[: ctx.index(END)] if END in ctx else ctx
    m = man.loc[pid]
    with open(f"{OUT}/{pid}.txt", "w") as f:
        f.write(ctx + ASK.format(rej=one(m.rej_cmd, 800), words=one(m.norm_reason, 800)))
print(f"書き手のプロンプト {len(pids)} 本(後で戻った呼び出し {len(L)}・人 {L.user_id.nunique()})")

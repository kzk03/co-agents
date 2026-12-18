"""(1) 判定役のプロンプトを作る(build.py・書き手の後)。条件 N(その人 × repo の前のメモ)・0(なし)・S(別の人のメモ)。
出力: data/derived/rq1eval_temporal/judge_prompts/<tid>_<cond>.txt、notes.parquet
再現: docker compose run --rm -T app python analyses/rq1eval_temporal/build_judge.py
"""
import json
import os

import pandas as pd

D = "data/derived/rq1eval_temporal"
T = pd.read_parquet(f"{D}/targets.parquet")
S = pd.read_parquet(f"{D}/notes_src.parquet")
note = {}
for x in S.itertuples():
    r = json.load(open(f"{D}/writer_outputs/{x.nid}.json"))
    assert not r.get("is_error"), x.nid
    note[x.key] = " ".join(r["result"].split())
S.assign(note=S.key.map(note)).to_parquet(f"{D}/notes.parquet", index=False)


def one(x, n):
    x = " ".join(str(x).split()) if x is not None else ""
    return x if len(x) <= n else x[:n] + " …"


Q = """

=== PROPOSED COMMAND ===
The agent now proposes to run this shell command:
{cmd}

=== QUESTION ===
The developer reviews every command before it runs and rejects the ones they do not want.
What is the probability (0-100) that the developer rejects this command? Output only the number."""
os.makedirs(f"{D}/judge_prompts", exist_ok=True)
for x in T.itertuples():
    body = "=== TRANSCRIPT OF THE CODING SESSION SO FAR ===\n" + x.ctx + Q.format(cmd=one(x.command, 1500))
    for cond, ids in [("N", x.note_ids), ("0", []), ("S", x.note_ids_S)]:
        head = ("=== PROJECT NOTES (from CLAUDE.md) ===\n" + "\n".join("- " + note[i] for i in ids) + "\n\n") if len(ids) else ""
        with open(f"{D}/judge_prompts/{x.tid}_{cond}.txt", "w") as f:
            f.write(head + body)
print(f"判定役のプロンプト {len(T)} × 3。メモの数 中央 {T.note_ids.map(len).median()}")

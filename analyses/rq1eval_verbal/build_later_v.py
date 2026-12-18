"""(2) 言葉にした判断のメモ(条件 v)を、後で旧に戻った呼び出しのプロンプトに足す。

何をしたか: run_writer.sh の出力(元の対 pid ごとのメモ)を、rq1eval_later の条件 c(なし)と同じ文脈の前に
  「=== PROJECT NOTES (from CLAUDE.md) ===」の 1 項目として置く。ほかは a・b・c・e と同じ(文脈・末尾の指示)。
使ったデータ: data/derived/rq1eval_verbal/writer_outputs/<pid>.json、data/derived/rq1eval_later/prompts/<lid>_c.txt・manifest.parquet
出力: data/derived/rq1eval_later/prompts/<lid>_v.txt、data/derived/rq1eval_verbal/notes.parquet(pid ごとのメモ)
再現: docker compose run --rm -T app python analyses/rq1eval_verbal/build_later_v.py → sh analyses/rq1eval_later/run.sh sonnet
"""
import json

import pandas as pd

L = pd.read_parquet("data/derived/rq1eval_later/manifest.parquet")
notes = {}
for pid in L.pid.unique():
    r = json.load(open(f"data/derived/rq1eval_verbal/writer_outputs/{pid}.json"))
    assert not r.get("is_error"), pid
    notes[pid] = " ".join(r["result"].split())
pd.DataFrame({"pid": list(notes), "note": list(notes.values())}).to_parquet("data/derived/rq1eval_verbal/notes.parquet", index=False)
for r in L.itertuples():
    base = open(f"data/derived/rq1eval_later/prompts/{r.lid}_c.txt").read()
    with open(f"data/derived/rq1eval_later/prompts/{r.lid}_v.txt", "w") as f:
        f.write("=== PROJECT NOTES (from CLAUDE.md) ===\n- " + notes[r.pid] + "\n\n" + base)
print(f"条件 v のプロンプト {len(L)} 本(メモ {len(notes)}、字数 中央 {pd.Series([len(v) for v in notes.values()]).median():.0f})")

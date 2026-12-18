"""主張 195・200 の再現率: 名前で「md に無い」とした判断が、md に言い換えて書かれていないか(読む、2026-12-14 朝、B)。

定義
  却下・中断の判断で md_state = 「md あり・名前なし」のものから seed 0 で 20 件(却下 10・中断 10)。
  各件について、止めた時点の md 全文を data/derived/audit_samples/md_paraphrase/<番号>.md に書き出し、
  人の言葉と当たった要素を頭に付ける。Claude が md 全文を読み、判断(人がその場で与えた中身)が前もって書かれているかを
  「書かれている / 関係する規則がある / 無い」で付ける(md_paraphrase.tsv の 判定 列)。
再現手順
  docker compose run --rm -T app python analyses/triples_edit/md_paraphrase.py
"""
import os
import re
import subprocess

import pandas as pd

OUT = "data/derived"
a = pd.read_parquet(f"{OUT}/triples_judgment_map.parquet").assign(src="却下", say=lambda z: z.norm_reason)
b = pd.read_parquet(f"{OUT}/interrupt_judgment_map.parquet").assign(src="中断", say=lambda z: z.reason)
cols = ["src", "session_id", "user_id", "repo_id", "items", "say", "md_state"]
d = pd.concat([a[cols], b[cols]], ignore_index=True)
d = d[d.md_state == "md あり・名前なし"]
print(f"md あり・名前なし {len(d)}(却下 {(d.src == '却下').sum()}・中断 {(d.src == '中断').sum()})")
s = pd.concat([d[d.src == "却下"].sample(10, random_state=0), d[d.src == "中断"].sample(10, random_state=0)]).reset_index(drop=True)
sd = pd.read_parquet(f"{OUT}/session_defs.parquet").set_index("session_id")
st = pd.read_csv("data/repos/_status.csv").set_index("repo_id").path.to_dict()
os.makedirs(f"{OUT}/audit_samples/md_paraphrase", exist_ok=True)
for i, r in s.iterrows():
    x = sd.loc[r.session_id]
    out = []
    for f in re.split(r"[,;|\n]\s*", x.def_files if isinstance(x.def_files, str) else ""):
        if f:
            out.append(f"===== {f}\n" + subprocess.run(["git", "-C", st[x.repo_id], "show", f"{x.commit}:{f}"], capture_output=True, text=True, errors="replace").stdout)
    items = r["items"] if isinstance(r["items"], str) else " ".join(r["items"])
    with open(f"{OUT}/audit_samples/md_paraphrase/{i:02d}.md", "w") as fh:
        fh.write(f"# {r.src} | {r.user_id}\n# 人: {' '.join(str(r.say).split())[:600]}\n# 要素: {items[:300]}\n\n" + "\n".join(out))
    s.loc[i, "md_lines"] = sum(len(o.splitlines()) for o in out)
s.assign(items=s["items"].map(lambda v: v if isinstance(v, str) else " ".join(v)), 判定="")[
    ["src", "session_id", "user_id", "say", "items", "md_lines", "判定"]].to_csv(f"{OUT}/audit_samples/md_paraphrase.tsv", sep="\t", index=False)
print(s[["src", "md_lines"]].to_string())

"""2026-12-17 文脈を広げる確かめの入力: 各組に、止めの前の会話全体と、止めた時点の md(CLAUDE.md・AGENTS.md)を付ける。

なぜ: 調整前の 7B は止めの前の文脈で通った案を 5 割弱しか上に置けない。答えが文脈に無いからか、渡した文脈が狭いからかを分ける。
入力 tuning_rank_input.parquet(found の組)、conversations.parquet、session_defs.parquet(共有、読むだけ)、data/repos の bare clone
  - 会話: 同じセッションで止められた呼び出しより前の user_prompt・assistant_response・tool_use(command か file_path)を順に並べ、最後の 20,000 字
  - 直前だけ: 同じ書式で、最後の user_prompt と最後の assistant_response だけ(書式の違いをなくした比べの基準)
  - md: session_defs の def_files のうち名前が CLAUDE.md・AGENTS.md のもの(どの階層でも)を commit 時点で git show、合わせて 6,000 字まで
出力 data/derived/tuning_rank_input_long.parquet
再現 docker compose run --rm -T app python analyses/tuning_scope/export_context_long.py
"""
import os
import re
import subprocess

import duckdb
import pandas as pd

c = duckdb.connect()
d = pd.read_parquet("data/derived/tuning_rank_input.parquet")
d = d[d.found & (d.rej_cmd != d.acc_cmd)].copy()
c.register("p", d[["pid", "session_id", "tn"]])
cv = c.sql("""select v.session_id, v.turn_number, v.turn_type, v.content, v.command, v.file_path, v.tool_name, p.pid, p.tn
  from 'data/swe-chat/conversations.parquet' v join p on v.session_id=p.session_id
  where v.turn_number < p.tn and v.turn_type in ('user_prompt','assistant_response','tool_use')
  order by p.pid, v.turn_number""").df()


def line(r):
    if r.turn_type == "user_prompt":
        return f"USER: {r.content or ''}"
    if r.turn_type == "assistant_response":
        return f"AGENT: {r.content or ''}"
    x = r.command if isinstance(r.command, str) else (r.file_path if isinstance(r.file_path, str) else "")
    return f"AGENT CALLS {r.tool_name}: {x[:300]}"


hist, last2 = {}, {}
for pid, g in cv.groupby("pid"):
    L = [line(r) for r in g.itertuples()]
    hist[pid] = "\n".join(L)[-20000:]
    u = g[g.turn_type == "user_prompt"].tail(1); a = g[g.turn_type == "assistant_response"].tail(1)
    last2[pid] = "\n".join([f"USER: {(u.content.iloc[0] or '')[:1500]}" if len(u) else "", f"AGENT: {(a.content.iloc[0] or '')[:600]}" if len(a) else ""]).strip()
d["history"] = d.pid.map(hist).fillna("")
d["last2"] = d.pid.map(last2).fillna("")

defs = pd.read_parquet("data/derived/session_defs.parquet")[["session_id", "repo_id", "commit", "def_files", "cloned"]]
d = d.merge(defs[["session_id", "commit", "def_files", "cloned"]], on="session_id", how="left")


def md_text(r):
    if not r.cloned or not isinstance(r.def_files, str) or not isinstance(r.commit, str):
        return ""
    paths = [x.strip() for x in re.split(r"[;,\n|]", r.def_files) if x.strip()]
    paths = [x for x in paths if os.path.basename(x) in ("CLAUDE.md", "AGENTS.md")]
    repo = f"data/repos/{r.repo_id.replace('/', '__')}.git"
    out = []
    for x in paths:
        try:
            t = subprocess.run(["git", "-C", repo, "show", f"{r.commit}:{x}"], capture_output=True, text=True, timeout=20).stdout
        except Exception:
            t = ""
        if t:
            out.append(f"--- {x} ---\n{t}")
    return "\n".join(out)[:6000]


cache = {}
mds = []
for r in d.itertuples():
    k = (r.repo_id, r.commit, r.def_files)
    if k not in cache:
        cache[k] = md_text(r)
    mds.append(cache[k])
d["md"] = mds
d.drop(columns=["commit", "def_files", "cloned"]).to_parquet("data/derived/tuning_rank_input_long.parquet")
print(len(d), "hist あり", (d.history.str.len() > 0).mean().round(3), "md あり", (d.md.str.len() > 0).mean().round(3),
      "hist 字数中央", int(d.history.str.len().median()), "md 字数中央(あるもの)", int(d.md[d.md.str.len() > 0].str.len().median()))

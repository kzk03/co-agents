"""KK1: 止めた後にエージェントが書き換えた CLAUDE.md・メモリの中身が、止められたもの(行為の語・プログラム名・ファイルの種類)に触れているか。
触れている / いない で、後の別のセッションでまた止めた割合を比べる。
出力: data/derived/write_content.csv
実行: docker compose run --rm -T app python analyses/repeat/write_content.py
"""
import contextlib
import io
import json
import re
import runpy

import duckdb
import numpy as np
import pandas as pd

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ns = runpy.run_path("analyses/repeat/write_down_actual.py", run_name="wda")
v, sk, eb, end3 = ns["v"], ns["sk"], ns["eb"], ns["end3"]
C = "'data/swe-chat/conversations.parquet'"
ed = duckdb.sql(f"""select t.session_id, t.turn_number t, c.tool_input_json j from 'data/derived/tool_calls_cond.parquet' t
                    join {C} c on c.tool_call_id = t.tool_call_id and c.turn_type = 'tool_use'
                    where t.action = 'file_edit' and t.outcome = 'ok'
                      and (lower(t.file_path) like '%claude.md' or lower(t.file_path) like '%agents.md'
                           or lower(t.file_path) like '%/memory/%' or (lower(t.file_path) like '%/.claude/%md' and lower(t.file_path) not like '%/plans/%'))""").df()


def new_text(j):
    try:
        d = json.loads(j)
        return str(d.get("new_string", d.get("content", "")))
    except Exception:
        return ""


ed["txt"] = ed.j.map(new_text)
eds = {s: g for s, g in ed.groupby("session_id")}
W = {"git_commit": r"commit", "git_push": r"push", "gh_pr_create": r"\bPR\b|pull request", "gh_pr_merge": r"merge", "deploy": r"deploy",
     "delete": r"delet|remov|\brm\b", "pkg_install": r"install|dependenc"}


def touches(r):
    g = eds.get(r.session_id)
    if g is None:
        return False
    w = g[(g.t > r.t) & (g.t <= end3(r.session_id, r.t))]
    if w.empty:
        return False
    txt = " ".join(w.txt).lower()
    k = r.key.split(":")[-1].lower()
    pat = W.get(r.act)
    return bool((pat and re.search(pat, txt, re.I)) or (k and len(k) >= 3 and k in txt))


v["edit_touch"] = [touches(r) if e else False for r, e in zip(v.itertuples(), v.edited)]
v["kind"] = np.where(~v.edited, "書き換えていない", np.where(v.edit_touch, "止められたものに触れて書いた", "別のことを書いた"))
print(v.kind.value_counts().to_dict())
first = v.sort_values("ts").groupby(["user_id", "key"]).agg(st0=("start", "first"),
                                                            kind=("kind", lambda s: "止められたものに触れて書いた" if (s == "止められたものに触れて書いた").any()
                                                                  else "別のことを書いた" if (s == "別のことを書いた").any() else "書き換えていない")).reset_index()
m = first.merge(sk, on=["user_id", "key"])
m = m[m.start > m.st0]
r = m.groupby(["user_id", "key", "kind"]).veto.any().reset_index()
res = r.groupby("kind").agg(組=("veto", "size"), 後でまた止めた=("veto", "mean"))
res["後でまた止めた"] = (100 * res.後でまた止めた).round(1)
res.to_csv("data/derived/write_content.csv")
print(res.to_string())

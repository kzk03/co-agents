"""JJ4: 止めた後、エージェントが実際に CLAUDE.md・AGENTS.md・メモリのファイルを書き換えたか(会話 3 往復の中のファイル編集)で分け、
後の別のセッションで同じ対象をまた止めた割合を比べる。write_down.py の続き。
出力: data/derived/write_down_actual.csv
実行: docker compose run --rm -T app python analyses/repeat/write_down_actual.py
"""
import contextlib
import io
import runpy

import duckdb
import numpy as np
import pandas as pd

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ns = runpy.run_path("analyses/repeat/write_down.py", run_name="wd")
v, sk = ns["v"], ns["sk"]
ed = duckdb.sql("""select session_id, turn_number t from 'data/derived/tool_calls_cond.parquet'
                   where action = 'file_edit' and outcome = 'ok'
                     and (lower(file_path) like '%claude.md' or lower(file_path) like '%agents.md'
                          or lower(file_path) like '%/memory/%' or (lower(file_path) like '%/.claude/%md' and lower(file_path) not like '%/plans/%'))""").df()
up_t = {s: g.t.sort_values().to_numpy() for s, g in ns["up"].groupby("session_id")}
eb = {s: g.t.to_numpy() for s, g in ed.groupby("session_id")}


def end3(s, t):
    arr = up_t.get(s, np.array([]))
    i = np.searchsorted(arr, t, side="right") + 2
    return arr[i] if i < len(arr) else np.inf


v["edited"] = [bool(((eb.get(s, np.array([])) > t) & (eb.get(s, np.array([])) <= end3(s, t))).any()) for s, t in zip(v.session_id, v.t)]
print(f"止めた後 3 往復の中に、エージェントが CLAUDE.md・メモリを書き換えた場面: {int(v.edited.sum())} 件({v.edited.mean():.1%})"
      f"、うち人が書き残しを頼んでいた {int((v.edited & v.wrote).sum())} 件")
first = v.sort_values("ts").groupby(["user_id", "key"]).agg(st0=("start", "first"), edited=("edited", "any")).reset_index()
m = first.merge(sk, on=["user_id", "key"])
m = m[m.start > m.st0]
r = m.groupby(["user_id", "key", "edited"]).veto.any().reset_index()
res = r.groupby("edited").agg(組=("veto", "size"), 人=("user_id", "nunique"), 後でまた止めた=("veto", "mean"))
res["後でまた止めた"] = (100 * res.後でまた止めた).round(1)
res.index = res.index.map({True: "エージェントが書き換えた", False: "書き換えていない"})
res.to_csv("data/derived/write_down_actual.csv")
print(res.to_string())

# 選ばれ方を少しそろえる: 最初のセッションで、その対象を 1 回だけ止めた組に限る
cnt0 = v.sort_values("ts").groupby(["user_id", "key"]).apply(lambda g: (g.session_id == g.session_id.iloc[0]).sum()).rename("n0").reset_index()
r2 = r.merge(cnt0, on=["user_id", "key"])
res2 = r2[r2.n0 == 1].groupby("edited").agg(組=("veto", "size"), 後でまた止めた=("veto", "mean"))
res2["後でまた止めた"] = (100 * res2.後でまた止めた).round(1)
res2.index = res2.index.map({True: "エージェントが書き換えた", False: "書き換えていない"})
print("\n最初のセッションで 1 回だけ止めた組に限る:")
print(res2.to_string())

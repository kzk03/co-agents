"""HHH8: 自動モードで止まらなかった分は、後からの取り消しに出るか。
undo.py と同じ判定(通った重い行為の後、人の発話 3 回以内に行為の語に直接かかる取り消しの言い回し + その後に git の履歴を戻す操作)で、
権限モード(auto / default・acceptEdits)ごとの取り消しの率を比べる。両方のモードを使った人だけでも出す。
出力: data/derived/undo_by_mode.csv
実行: docker compose run --rm -T app python analyses/undo/undo_by_mode.py
"""
import contextlib
import io
import runpy

import pandas as pd

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ns = runpy.run_path("analyses/undo/undo.py", run_name="undo")
ok, con = ns["ok"], ns["con"]
pm = con.sql("""select session_id, turn_number t, user_id, perm_mode from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
ok = ok.merge(pm, on=["session_id", "t", "user_id"], how="left")
ok["モード"] = ok.perm_mode.map(lambda m: "auto" if m == "auto" else ("確認が出うる" if m in ("default", "acceptEdits") else None))
ok = ok[ok.モード.notna()]
both = ok.groupby("user_id").モード.nunique()
both = both[both == 2].index
rows = []
for lab, d in [("全員", ok), ("両方のモードを使った人", ok[ok.user_id.isin(both)])]:
    for m, g in d.groupby("モード"):
        rows.append(dict(範囲=lab, モード=m, 通った重い行為=len(g), 後で取り消し=int(g.undone.sum()), 率=round(1000 * g.undone.mean(), 2)))
r = pd.DataFrame(rows)
r.to_csv("data/derived/undo_by_mode.csv", index=False)
print("通った重い行為が後で人の指示で取り消された率(‰)")
print(r.to_string(index=False))

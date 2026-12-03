"""GG4: 繰り返し止めた分を前もって書けていたら省けた手間の見積もり(件数と割合だけ)。
繰り返しの止め = 同じ人が、同じ (行為の大分類, 細かい対象) を、それより前の別のセッションでも止めていた場面。
その場面の、再開までの時間(stop_cost.py と同じ取り方)と、人が書いた文字数を合計する。
出力: data/derived/saved_cost.csv
実行: docker compose run --rm -T app python analyses/cost/saved_cost.py
"""
import contextlib
import io
import runpy
import sys

import pandas as pd

sys.path.insert(0, "lib")
from fine_keys import cmd_key, file_key  # noqa: E402

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ns = runpy.run_path("analyses/cost/stop_cost.py", run_name="cost")
m = ns["m"]
m["key"] = [file_key(f) if a == "file_edit" else cmd_key(c) if a in ("run", "bash_other", "test_build", "network") else ""
            for a, f, c in zip(m.act, m.file_path, m.command)]
m["grp_key"] = m.act + ":" + m.key
m = m.sort_values("ts")
first = m.groupby(["user_id", "grp_key"]).session_id.transform("first")
m["repeat"] = m.session_id != first
r = m.groupby("repeat").agg(件数=("minutes", "size"), 再開までの分_合計=("minutes", "sum"), 再開までの分_中央値=("minutes", "median"),
                            文字数_合計=("chars", "sum"), 人=("user_id", "nunique"))
r.index = r.index.map({False: "初めてのセッション", True: "繰り返し(前の別のセッションでも同じものを止めた)"})
r = r.round(1)
r.to_csv("data/derived/saved_cost.csv")
pd.set_option("display.width", 200)
print(r.to_string())
rep = m[m.repeat]
print(f"\n繰り返しの止めは全体の {m.repeat.mean():.0%}。合計で再開まで {rep.minutes.sum() / 60:.0f} 時間(中央値で見ると 1 回 {rep.minutes.median():.1f} 分)、"
      f"人が書いた文字 {int(rep.chars.sum()):,} 字。1 人あたり中央値 {rep.groupby('user_id').size().median():.0f} 回")

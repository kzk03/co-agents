"""EE1: プログラム単位(実行・テスト・ビルド・ネットワーク)の、止められる率・止めた後の 4 区分・決定権の言い回しの割合。
止めた件数が 15 件以上のプログラムだけ。
出力: data/derived/program_profile.csv
実行: docker compose run --rm -T app python analyses/repeat/program_profile.py
"""
import contextlib
import io
import re
import runpy
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from fine_keys import cmd_key  # noqa: E402

c = duckdb.sql("""select tool_call_id, user_id, action, outcome, command from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and action in ('run','bash_other','test_build','network')""").df()
c["prog"] = c.command.map(cmd_key)
c["veto"] = c.outcome.isin(["rejected", "interrupted"])
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ns = runpy.run_path("analyses/humanmd/draft_v4.py", run_name="v4")
v, DEC = ns["v"], ns["DEC"]
v["dec"] = v[["d_" + k for k in DEC]].any(axis=1)
m = v.merge(c[["tool_call_id", "prog"]], on="tool_call_id")
rate = c.groupby("prog").agg(呼び出し=("veto", "size"), 止めた=("veto", "sum"), 人=("user_id", "nunique"))
rate["止める率(‰)"] = (1000 * rate.止めた / rate.呼び出し).round(1)
mix = pd.crosstab(m.prog, m.lab4, normalize="index").mul(100).round(0)
dec = (m.groupby("prog").dec.mean() * 100).round(0).rename("決定権の言い回し(%)")
t = rate.join(mix).join(dec)
t = t[t.止めた >= 15].sort_values("止める率(‰)", ascending=False)
t.to_csv("data/derived/program_profile.csv")
pd.set_option("display.width", 250)
print(t.to_string())

"""HHH13: 中断は、時間のかかる呼び出しを待ちきれずに止めたものか(主張 8 の「中断も繰り返す」の読み方の確かめ)。
中断の直前の呼び出しから中断までの時間(turn_interrupts.parquet の ts と、直前の呼び出しの timestamp の差)と、
直前の呼び出しのプログラム名(lib/fine_keys.cmd_key)を見る。ふつうの呼び出しどうしの間隔(同じセッションの次の呼び出しまで)と比べる。
出力: data/derived/interrupt_wait.csv
実行: docker compose run --rm -T app python analyses/interrupts/interrupt_wait.py
"""
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from fine_keys import cmd_key  # noqa: E402

con = duckdb.connect()
ti = pd.read_parquet("data/derived/turn_interrupts.parquet")
ti = ti[ti.t_call.notna()].copy()
c = con.sql("""select session_id, turn_number t, timestamp ts, action, command from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
c = c.sort_values(["session_id", "t"])
c["gap"] = (c.groupby("session_id").ts.shift(-1) - c.ts).dt.total_seconds()
m = ti.merge(c.rename(columns={"t": "t_call", "ts": "ts_call"}), on=["session_id", "t_call"], how="inner", suffixes=("", "_c"))
m["待ち秒"] = (pd.to_datetime(m.ts, utc=True) - pd.to_datetime(m.ts_call, utc=True)).dt.total_seconds()
m = m[m.待ち秒 >= 0]
m["prog"] = m.command.map(cmd_key)
q = lambda x: x.quantile([0.5, 0.9]).round(0).tolist()
print(f"中断 {len(m)} 件: 直前の呼び出しから中断までの秒 中央値・90% = {q(m.待ち秒)}。ふつうの呼び出しの次までの間隔 = {q(c.gap.dropna())}")
print(f"  直前の呼び出しから 60 秒以上たってからの中断: {(m.待ち秒 >= 60).mean() * 100:.1f}%(ふつうの間隔で 60 秒以上 {(c.gap >= 60).mean() * 100:.1f}%)")
t = m[m.command.notna()].groupby("prog").agg(中断=("待ち秒", "size"), 待ち秒_中央値=("待ち秒", "median")).query("中断 >= 15").sort_values("中断", ascending=False)
t.to_csv("data/derived/interrupt_wait.csv")
print("\n中断の直前のプログラム(15 件以上)")
print(t.head(15).to_string())

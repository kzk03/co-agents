"""T2-1 md の有無の群(主張 226・227)が、t を最初の呼び出しにするとどれだけ入れ替わるか(2026-12-15、トラック 2)。

何をしたか: session_defs(古い)と storyB_defs_at_first_call(最初)の n_def>0 を、clone があり最初の呼び出しがあるセッションで並べる。
  入れ替わったセッション(古い あり → 最初 なし = セッション中に md ができた)の Bash の止め率を、入れ替わらない群と並べる。
  止め = tool_calls_cond の outcome が rejected / interrupted、Bash・entireio 除く(主張 226 と同じ母数)。
データ: data/derived/session_defs・storyB_defs_at_first_call・tool_calls_cond.parquet
再現: docker compose run --rm -T app python analyses/storyB_t2_md_at_start/group_switch.py
"""
import duckdb
import pandas as pd

o = pd.read_parquet("data/derived/session_defs.parquet")[["session_id", "cloned", "n_def"]]
f = pd.read_parquet("data/derived/storyB_defs_at_first_call.parquet")[["session_id", "t", "n_def", "t_old"]]
m = o.merge(f, on="session_id", suffixes=("_old", "_first"))
assert len(m) == len(o)
m = m[m.cloned & m.t.notna()]
m["g"] = (m.n_def_old > 0).map({True: "古いあり", False: "古いなし"}) + "→" + (m.n_def_first > 0).map({True: "最初あり", False: "最初なし"})
c = duckdb.sql("""select session_id, count(*) n, sum((outcome in ('rejected','interrupted'))::int) s from 'data/derived/tool_calls_cond.parquet'
                  where tool_name='Bash' and not coalesce(is_entireio,false) group by 1""").df()
m = m.merge(c, on="session_id", how="left").fillna({"n": 0, "s": 0})
g = m.groupby("g").agg(セッション=("session_id", "size"), Bash=("n", "sum"), 止め=("s", "sum"))
g["止め率‰"] = (g.止め / g.Bash * 1000).round(2)
print(g.to_string())
sw = m[m.g == "古いあり→最初なし"]
print(f"セッション中に md ができた {len(sw)}: 最初の呼び出しから古い t まで 中央 {(sw.t_old - sw.t).median()}")

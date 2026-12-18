"""既存の分析スクリプトを、session_defs だけ別の md の表に差し替えて流す(T2-1、2026-12-15、トラック 2)。

既存のスクリプトは直さない(共有のため)。代わりに pandas の read_parquet を包み、
  data/derived/session_defs.parquet を読むところで storyB_defs_at_first_call.parquet(t = 最初の呼び出し)を同じ列の形で返す。
  書き出し(to_csv・to_parquet)は data/derived/storyB_t2_rerun/ の下に逃がし、共有の出力を上書きしない。
最初の呼び出しが無いセッションは、古い表の値をそのまま使う(呼び出しが無いので止めも無い)。
使い方: docker compose run --rm -T app python analyses/storyB_t2_md_at_start/rerun_with_defs.py <スクリプトのパス>
"""
import os
import runpy
import sys

import pandas as pd

OUTDIR = "data/derived/storyB_t2_rerun"
os.makedirs(OUTDIR, exist_ok=True)
_read = pd.read_parquet


def new_defs():
    old = _read("data/derived/session_defs.parquet")
    a = _read("data/derived/storyB_defs_at_first_call.parquet").set_index("session_id")
    o = old.set_index("session_id")
    use = a.index[a.t.notna()]
    for col in ["cloned", "ref_used", "commit", "def_files", "n_def", "has_claude", "has_agents"]:
        o.loc[use, col] = a.loc[use, col].values
    o.loc[use, "t"] = a.loc[use, "t"].dt.tz_convert("UTC").dt.tz_localize(None).values
    return o.reset_index()[old.columns]


def read_parquet(path, *a, **k):
    if str(path).endswith("session_defs.parquet"):
        d = new_defs()
        cols = k.get("columns")
        return d[cols] if cols else d
    return _read(path, *a, **k)


def redirect(fn):
    def w(self, path=None, *a, **k):
        if isinstance(path, str) and path.startswith("data/"):
            path = os.path.join(OUTDIR, path.replace("/", "__"))
        return fn(self, path, *a, **k)
    return w


pd.read_parquet = read_parquet
pd.DataFrame.to_csv = redirect(pd.DataFrame.to_csv)
pd.DataFrame.to_parquet = redirect(pd.DataFrame.to_parquet)
script = sys.argv[1]
sys.argv = sys.argv[1:]
runpy.run_path(script, run_name="__main__")

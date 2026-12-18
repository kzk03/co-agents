"""build_defs.py の選び方が共有の session_defs と同じかの突き合わせ:t を古い t に戻すと commit・def_files が一致するか。
再現: docker compose run --rm -T app python analyses/storyB_t2_md_at_start/check_same.py
"""
import sys
import pandas as pd
sys.argv = ["x"]
import importlib.util
spec = importlib.util.spec_from_file_location("b", "analyses/storyB_t2_md_at_start/build_defs.py")
src = open("analyses/storyB_t2_md_at_start/build_defs.py").read().split("# ---- (1)")[0]
ns = {}
exec(src, ns)
sd = ns["sd"]
x = sd[["session_id", "repo_id", "branch", "t"]].copy()
x["t"] = pd.to_datetime(x.t).dt.tz_localize("UTC")
x["key"] = x.session_id
m = ns["run"](x)
o = sd.set_index("session_id")
m = m.set_index("session_id")
c = o[o.cloned].index
same_c = (m.loc[c, "commit"].fillna("") == o.loc[c, "commit"].fillna("")).mean()
same_f = (m.loc[c, "def_files"].fillna("") == o.loc[c, "def_files"].fillna("")).mean()
print(f"clone あり {len(c)}: commit 一致 {same_c:.4f}・def_files 一致 {same_f:.4f}")

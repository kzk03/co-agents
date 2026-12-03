"""N2: 止めた後の 4 区分(止めたまま / 別の作業に変えさせた / 確認してから通した / 直させた)を、
止めた後の会話を 1・3・5 往復まで見た場合で出す。区分の作り方は split_stop.py・split_mix.py と同じ。
出力: data/derived/sens_split.csv
実行: docker compose run --rm -T app python analyses/sensitivity/sens_split.py
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import HEAVY_GROUPS, group  # noqa: E402

C = "'data/swe-chat/conversations.parquet'"
READ = {"read", "read_only", "git_read", "wait", "web", "mcp", "tool:TodoWrite", "tool:TaskUpdate", "tool:TaskCreate",
        "tool:TaskList", "tool:ToolSearch", "plan_approval", "question"}
Q = re.compile(r"(?i)[?？]|\b(why|what|how|which|is it|are you|did you|do we)\b|なぜ|なんで|どうして|ですか|ますか")
v0 = pd.read_parquet("data/derived/veto_labels.parquet")
v0 = v0[~v0.is_entireio.fillna(False)].copy()
con = duckdb.connect()
con.register("vs", v0[["session_id"]].drop_duplicates())
calls = con.sql("""select session_id, turn_number t, action, outcome from 'data/derived/tool_calls_cond.parquet' join vs using (session_id)""").df()
up = con.sql(f"""select session_id, turn_number t from {C} join vs using (session_id)
                 where agent = 'Claude Code' and turn_type = 'user_prompt'
                   and content not like '[Request interrupted%' and content not like '<%'""").df()
up_t = {s: g.t.sort_values().to_numpy() for s, g in up.groupby("session_id")}
by = {s: g for s, g in calls.groupby("session_id")}


def eow(s, t, k):
    arr = up_t.get(s)
    if arr is None:
        return np.inf
    i = np.searchsorted(arr, t, side="right") + k - 1
    return arr[i] if i < len(arr) else np.inf


rows = []
for k in [1, 3, 5]:
    v = v0[v0[f"label_k{k}"].isin(["やめさせた", "確認してから通した", "直させた"])].copy()
    lab = []
    for r in v.itertuples():
        l = getattr(r, f"label_k{k}")
        if l != "やめさせた":
            lab.append(l)
            continue
        g = by.get(r.session_id)
        end = eow(r.session_id, r.t_ans if np.isfinite(r.t_ans) else r.t, k)
        moved = g is not None and len(g[(g.t > r.t) & (g.t <= end) & (g.outcome == "ok") & ~g.action.isin(READ)]) > 0
        lab.append("別の作業に変えさせた" if moved else "止めたまま")
    v["lab4"] = lab
    v["heavy"] = v.act.map(group).isin(HEAVY_GROUPS)
    for name, d in [("全行為", v), ("重い行為", v[v.heavy])]:
        p = (d.lab4.value_counts(normalize=True) * 100).round(1)
        rows.append(dict(往復=k, 対象=name, n=len(d), **p.to_dict()))
res = pd.DataFrame(rows)[["往復", "対象", "n", "止めたまま", "別の作業に変えさせた", "確認してから通した", "直させた"]]
res.to_csv("data/derived/sens_split.csv", index=False)
pd.set_option("display.width", 200)
print(res.to_string(index=False))

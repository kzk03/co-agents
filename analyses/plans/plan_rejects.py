"""X3: 計画の承認(ExitPlanMode)の拒否。人が作業を始める前に方針を決める場面。
1. 計画の承認の件数と拒否の割合(月ごと・権限モードごと)
2. 拒否の後、止めた後の会話 3 往復の中で: 計画を出し直した(また ExitPlanMode)/ 出し直した計画が通った / 計画なしで作業に入った / 何もしない
3. 拒否の理由の文の型(lib/reason_words.py)と、決定権の言い回し
出力: data/derived/plan_rejects.csv
実行: docker compose run --rm -T app python analyses/plans/plan_rejects.py
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from reason_words import RX  # noqa: E402

C = "'data/swe-chat/conversations.parquet'"
con = duckdb.connect()
c = con.sql("""select session_id, user_id, turn_number t, timestamp ts, action, outcome, feedback, perm_mode
               from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
p = c[c.action == "plan_approval"].copy()
p["rej"] = p.outcome.isin(["rejected", "interrupted"])
p["month"] = pd.to_datetime(p.ts, utc=True).dt.strftime("%Y-%m")
print(f"計画の承認 {len(p):,} 件、拒否 {int(p.rej.sum()):,} 件({p.rej.mean():.0%})、{p.user_id.nunique()} 人")
print("月ごとの拒否の割合(%):", (p.groupby("month").rej.mean() * 100).round(0).to_dict())
print("件数(月):", p.groupby("month").size().to_dict())

up = con.sql(f"""select session_id, turn_number t, left(content, 1500) content from {C}
                 where agent = 'Claude Code' and turn_type = 'user_prompt'
                   and content not like '[Request interrupted%' and content not like '<%'""").df()
up_t = {s: g.t.sort_values().to_numpy() for s, g in up.groupby("session_id")}
by = {s: g.sort_values("t") for s, g in c.groupby("session_id")}
nxt = up.sort_values("t")


def eow(s, t, k=3):
    arr = up_t.get(s)
    if arr is None:
        return np.inf
    i = np.searchsorted(arr, t, side="right") + k - 1
    return arr[i] if i < len(arr) else np.inf


READ = {"read", "read_only", "git_read", "wait", "web", "mcp", "question"}
out = []
r = p[p.rej].copy()
for x in r.itertuples():
    g = by[x.session_id]
    w = g[(g.t > x.t) & (g.t <= eow(x.session_id, x.t))]
    again = w[w.action == "plan_approval"]
    work = w[(w.outcome == "ok") & ~w.action.isin(READ | {"plan_approval"})]
    if len(again):
        res = "出し直した計画が通った" if (again.outcome == "ok").any() else "出し直したがまた拒否"
    elif len(work):
        res = "計画なしで作業に入った"
    else:
        res = "何もしない(話し合いなど)"
    out.append(res)
r["after"] = out
print("\n== 拒否の後(会話 3 往復の中)(%):", (r.after.value_counts(normalize=True) * 100).round(1).to_dict())
r = pd.merge_asof(r.sort_values("t"), nxt.rename(columns={"t": "t_n", "content": "next"}), left_on="t", right_on="t_n",
                  by="session_id", direction="forward", allow_exact_matches=False)
r["text"] = np.where(r.feedback.fillna("").str.strip() != "", r.feedback, r.next).astype(str)
print(f"理由の文を拒否に添えた割合: {(r.feedback.fillna('').str.strip() != '').mean():.0%}")
types = {k: (r.text.map(lambda s: bool(rx.search(s))).mean() * 100).round(1) for k, rx in RX.items()}
print("\n== 理由の文の型(%、重なりあり):", dict(sorted(types.items(), key=lambda kv: -kv[1])))
r[["session_id", "t", "after", "text"]].to_csv("data/derived/plan_rejects.csv", index=False)
print("\n例:")
for t in r[r.text.str.len().between(15, 150)].text.sample(8, random_state=2):
    print("  ", repr(re.sub(r"\s+", " ", t))[:140])

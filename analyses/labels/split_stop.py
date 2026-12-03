"""E5: 「やめさせた」(止めた後の会話 3 往復の中で、その行為が行われなかった)を、機械的に 3 つに分ける。

  別の作業に移った : 窓の中で、エージェントが別の作業(編集・実行・テスト・git の操作など、読み取り以外)を通した
  質問で返した     : 別の作業はなく、止めた理由の文(または次の人の発話)に問いがある(? / なぜ / why など)
  何もせず止まった : どちらでもない(はっきりやめさせた候補)
出力: data/derived/stop_split.parquet、件数と例を表示
実行: docker compose run --rm -T app python analyses/labels/split_stop.py
"""
import re

import duckdb
import numpy as np
import pandas as pd

C = "'data/swe-chat/conversations.parquet'"
READ = {"read", "read_only", "git_read", "wait", "web", "mcp", "tool:TodoWrite", "tool:TaskUpdate", "tool:TaskCreate",
        "tool:TaskList", "tool:ToolSearch", "plan_approval", "question"}
Q = re.compile(r"(?i)[?？]|\b(why|what|how|which|is it|are you|did you|do we)\b|なぜ|なんで|どうして|ですか|ますか")

v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 == "やめさせた")].copy()
con = duckdb.connect()
con.register("vs", v[["session_id"]].drop_duplicates())
calls = con.sql("""select session_id, turn_number t, action, outcome from 'data/derived/tool_calls_cond.parquet'
                   join vs using (session_id)""").df()
up = con.sql(f"""select session_id, turn_number t from {C} join vs using (session_id)
                 where agent = 'Claude Code' and turn_type = 'user_prompt'
                   and content not like '[Request interrupted%' and content not like '<%'""").df()
up_t = {s: g.t.sort_values().to_numpy() for s, g in up.groupby("session_id")}
by = {s: g for s, g in calls.groupby("session_id")}


def end_of_window(s, t, k=3):
    arr = up_t.get(s)
    if arr is None:
        return np.inf
    i = np.searchsorted(arr, t, side="right") + k - 1
    return arr[i] if i < len(arr) else np.inf


def kind(r):
    g = by.get(r.session_id)
    end = end_of_window(r.session_id, r.t_ans if np.isfinite(r.t_ans) else r.t)
    if g is not None:
        other = g[(g.t > r.t) & (g.t <= end) & (g.outcome == "ok") & ~g.action.isin(READ)]
        if len(other):
            return "別の作業に移った"
    if Q.search(str(r.reason_text or "")):
        return "質問で返した"
    return "何もせず止まった"


v["stop_kind"] = [kind(r) for r in v.itertuples()]
v[["tool_call_id", "session_id", "t", "act", "stop_kind", "reason_text"]].to_parquet("data/derived/stop_split.parquet", index=False)
print("やめさせた", len(v), "件の内訳(%):", (v.stop_kind.value_counts(normalize=True) * 100).round(1).to_dict())
heavy = v.act.isin(["git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "git_merge", "deploy", "publish", "delete", "pkg_install"])
print("重い行為だけ(%):", (v[heavy].stop_kind.value_counts(normalize=True) * 100).round(1).to_dict(), "n =", int(heavy.sum()))
for k in ["何もせず止まった", "質問で返した", "別の作業に移った"]:
    print(f"\n## {k} の例")
    for r in v[v.stop_kind == k].sample(6, random_state=3).itertuples():
        print(f"  [{r.act}] {str(r.reason_text)[:120]!r}")

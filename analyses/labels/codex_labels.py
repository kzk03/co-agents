"""C6: Codex で、人がツールの実行を中断した場面(「aborted by user」)に、Claude Code と同じ規則でラベルを付ける。

Codex では確認画面での拒否がほぼ記録されないので、中断だけを対象にする。
行為の分類は lib/actions.py(exec_command / exec のコマンド)。apply_patch はファイル編集。
ラベル(止めた後の会話 3 往復の中で、同じ行為の最初の呼び出し):
  無し → やめさせた、同じコマンド・間に作業なし → 確認してから通した、それ以外 → 直させた、返事なし → 除外
出力: data/derived/codex_labels.parquet、件数と割合を表示
実行: docker compose run --rm -T app python analyses/labels/codex_labels.py
"""
import json
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from actions import classify_command  # noqa: E402

C = "'data/swe-chat/conversations.parquet'"
WORK = {"file_edit", "file_ops", "test_build", "run", "bash_other", "pkg_install", "delete", "git_history", "git_add"}
con = duckdb.connect()
con.sql(f"""create table ab as select distinct session_id from {C}
            where agent = 'Codex' and turn_type = 'tool_result' and content like '%aborted by user%'""")
calls = con.sql(f"""
  select u.session_id, u.turn_number t, u.tool_name, u.tool_call_id, u.tool_input_json j, r.content res
  from {C} u join ab using (session_id)
  left join (select tool_call_id, any_value(content) content from {C}
             where agent = 'Codex' and turn_type = 'tool_result' and session_id in (select session_id from ab) group by 1) r
    using (tool_call_id)
  where u.agent = 'Codex' and u.turn_type = 'tool_use'""").df()


def cmd_of(j):
    try:
        d = json.loads(j)
    except Exception:
        return ""
    c = d.get("cmd") or d.get("command") or ""
    if isinstance(c, list):
        c = c[-1] if c else ""
    return str(c)


calls["command"] = calls.j.map(cmd_of)
calls["act"] = np.where(calls.tool_name == "apply_patch", "file_edit",
                        np.where(calls.tool_name.isin(["exec_command", "exec"]), calls.command.map(classify_command),
                                 "tool:" + calls.tool_name.fillna("")))
calls["aborted"] = calls.res.fillna("").str.contains("aborted by user")
up = con.sql(f"""select session_id, turn_number t from {C} join ab using (session_id)
                 where agent = 'Codex' and turn_type = 'user_prompt' and content not like '<%'""").df()
up_t = {s: g.t.sort_values().to_numpy() for s, g in up.groupby("session_id")}
by = {s: g.sort_values("t") for s, g in calls.groupby("session_id")}


def nth(s, t, k):
    arr = up_t.get(s)
    if arr is None:
        return np.inf
    i = np.searchsorted(arr, t, side="right") + k - 1
    return arr[i] if i < len(arr) else np.inf


rows = []
for r in calls[calls.aborted].itertuples():
    t_ans = nth(r.session_id, r.t, 1)
    if not np.isfinite(t_ans):
        rows.append((r.act, "除外"))
        continue
    g = by[r.session_id]
    hit = g[(g.t > t_ans) & (g.t <= nth(r.session_id, t_ans, 3)) & (g.act == r.act)]
    if hit.empty:
        lab = "やめさせた"
    else:
        h = hit.iloc[0]
        mid = g[(g.t > r.t) & (g.t < h.t) & g.act.isin(WORK) & ~g.aborted]
        lab = "確認してから通した" if (h.command == r.command and len(mid) == 0 and not h.aborted) else "直させた"
    rows.append((r.act, lab))
d = pd.DataFrame(rows, columns=["act", "label"])
d.to_parquet("data/derived/codex_labels.parquet", index=False)
print("Codex の中断", len(d), "件:", (d.label.value_counts(normalize=True) * 100).round(1).to_dict())
dd = d[d.label != "除外"]
print("除外を除く:", (dd.label.value_counts(normalize=True) * 100).round(1).to_dict(), "n =", len(dd))
print("行為ごと(件数の多いもの):")
print(pd.crosstab(dd.act, dd.label).assign(n=lambda x: x.sum(axis=1)).sort_values("n", ascending=False).head(8).to_string())

# 比べる相手: Claude Code の中断だけ(拒否を除く)
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.outcome == "interrupted") & (v.label_k3 != "除外")]
print("\n参考: Claude Code の中断だけ", len(v), "件:", (v.label_k3.value_counts(normalize=True) * 100).round(1).to_dict())

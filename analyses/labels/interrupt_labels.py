"""III1: ターンの途中の中断にも、止めた後の形のラベルを同じ規則で付ける(主張 2〜4 が確認画面での拒否に偏っていないかの確かめ)。
単位: ターンの途中の中断(turn_interrupts.parquet)で、直前にエージェントが呼んでいた行為(act・対象)があるもの。
人の返事の位置: 中断の行そのもの。窓: その後 K 回目の人の発話まで(K = 1, 3, 5)。
結果(窓の中の、同じ行為・同じ対象の最初の呼び出し。veto_labels.py と同じ):
  無し → 実行されなかった → やめさせた / 拒否・中断 → また止められた → やめさせた
  入力が同じ(Bash は骨格)、間に作業なし → そのまま実行 → 確認してから通した
  入力が同じ、間に作業あり / 文面だけ違う / 入力が違う → 直させた
  中断の後に人の発話が無い → 除外
確認画面での拒否(veto_labels.parquet の label_k3)の割合と並べる。重い行為だけでも出す。
出力: data/derived/interrupt_labels.parquet、interrupt_labels.csv
実行: docker compose run --rm -T app python analyses/labels/interrupt_labels.py
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from actions import SPLIT, classify_segment, skeleton  # noqa: E402

C = "'data/swe-chat/conversations.parquet'"
FILE_ACTS = {"file_edit", "read"}
HEAVY = {"git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "deploy", "publish", "delete", "pkg_install"}
WORK = {"file_edit", "file_ops", "test_build", "run", "bash_other", "pkg_install", "delete", "git_history", "git_add"}
LABEL = {"実行されなかった": "やめさせた", "また止められた": "やめさせた", "そのまま実行": "確認してから通した",
         "作業を挟んでそのまま実行": "直させた", "文面を変えて実行": "直させた", "変えて実行": "直させた", "返事なし": "除外"}
GIT_C = re.compile(r"\s-C\s+\S+")
con = duckdb.connect()
ti = pd.read_parquet("data/derived/turn_interrupts.parquet")
ti = ti[ti.action.notna() & ti.t_call.notna()].copy()
con.register("tis", ti[["session_id"]].drop_duplicates())
calls = con.sql(f"""select t.session_id, t.user_id, t.turn_number t, t.tool_name, t.action act, t.outcome, t.command, t.file_path, t.is_entireio,
                           md5(coalesce(c.tool_input_json, '')) input_hash
                    from 'data/derived/tool_calls_cond.parquet' t join tis using (session_id)
                    left join (select tool_call_id, any_value(tool_input_json) tool_input_json from {C}
                               where agent = 'Claude Code' and turn_type = 'tool_use' group by 1) c using (tool_call_id)""").df()
calls = calls[~calls.is_entireio.fillna(False)]


def core(cmd):
    segs = []
    for seg in SPLIT.split(skeleton(cmd if isinstance(cmd, str) else "")):
        seg = " ".join(GIT_C.sub("", re.sub(r"\d?>&\d|\d?>\s*/dev/null", "", seg)).split())
        a = classify_segment(seg.split())
        if a and a not in ("read_only", "wait"):
            segs.append(seg)
    if not segs:
        return " ".join(skeleton(cmd if isinstance(cmd, str) else "").split())
    return " && ".join(segs)


calls["same_key"] = np.where(calls.tool_name == "Bash", calls.command.map(core), calls.input_hash)
calls["obj"] = np.where(calls.act.isin(FILE_ACTS), calls.file_path.fillna(""), "")
by_sess = {s: g.sort_values("t") for s, g in calls.groupby("session_id")}
up = con.sql(f"""select session_id, turn_number t from {C} where agent = 'Claude Code' and turn_type = 'user_prompt'
                 and session_id in (select session_id from tis) and content not like '[Request interrupted%' and content not like '<%'""").df()
up_t = {s: g.t.sort_values().to_numpy() for s, g in up.groupby("session_id")}


def nth_after(s, t, k):
    arr = up_t.get(s)
    if arr is None:
        return np.inf
    i = np.searchsorted(arr, t, side="right") + k - 1
    return arr[i] if i < len(arr) else np.inf


def follow(s, t_int, t_call, k):
    g = by_sess.get(s)
    if g is None:
        return "返事なし"
    r = g[g.t == t_call]
    if r.empty:
        return "返事なし"
    r = r.iloc[0]
    if not np.isfinite(nth_after(s, t_int, 1)):
        return "返事なし"
    end = nth_after(s, t_int, k)
    hit = g[(g.t > t_int) & (g.t <= end) & (g.act == r.act) & (g.obj == r.obj)]
    if hit.empty:
        return "実行されなかった"
    h = hit.iloc[0]
    if h.outcome in ("rejected", "interrupted"):
        return "また止められた"
    if h.same_key == r.same_key:
        mid = g[(g.t > t_int) & (g.t < h.t) & (g.outcome == "ok")]
        if len(mid[mid.act.isin(WORK)]):
            return "作業を挟んでそのまま実行"
        if isinstance(r.command, str) and " ".join(str(h.command).split()) != " ".join(r.command.split()):
            return "文面を変えて実行"
        return "そのまま実行"
    return "変えて実行"


for k in [1, 3, 5]:
    ti[f"result_k{k}"] = [follow(s, t, tc, k) for s, t, tc in zip(ti.session_id, ti.t, ti.t_call)]
    ti[f"label_k{k}"] = ti[f"result_k{k}"].map(LABEL)
ti.to_parquet("data/derived/interrupt_labels.parquet", index=False)
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False)]
rows = []
for name, d, col in [("中断(全行為)", ti, "label_k3"), ("中断(重い行為)", ti[ti.action.isin(HEAVY)], "label_k3"),
                     ("止めた呼び出し(全行為)", v, "label_k3"), ("止めた呼び出し(重い行為)", v[v.act.isin(HEAVY)], "label_k3")]:
    x = d[d[col] != "除外"][col].value_counts(normalize=True).mul(100).round(1)
    rows.append(dict(単位=name, 件数=int((d[col] != "除外").sum()), **x.to_dict()))
res = pd.DataFrame(rows).fillna(0)
res.to_csv("data/derived/interrupt_labels.csv", index=False)
pd.set_option("display.width", 200)
print("止めた後の形(3 往復、除外を除いた %)")
print(res.to_string(index=False))
for k in [1, 5]:
    x = ti[ti[f"label_k{k}"] != "除外"][f"label_k{k}"].value_counts(normalize=True).mul(100).round(1)
    print(f"中断 K={k}:", x.to_dict())

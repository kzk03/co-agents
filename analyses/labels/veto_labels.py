"""止められた呼び出しのすべてに、その後の行動から 留保 / 留保(時機)/ 修正 / 除外 を付ける(人の判定も LLM も使わない)。

evaluation_plan.md の 1-2 を、重い行為だけでなく全行為に広げたもの(followthrough.py の一般化)。

単位: 行為の拒否・実行中の中断(計画承認と質問は除く)。
  並行した呼び出しのまとめての拒否は、(セッション, 人の返事の位置, 行為, 対象) が同じなら 1 つにまとめる。
人の返事の位置 t_ans: 拒否に理由の文があればその呼び出し自体、無ければ次の人の発話。
窓: t_ans の後、K 回目の人の発話まで。
同じ行為: 行為の分類が同じで、ファイルの道具ならファイルも同じもの。
結果(窓の中の、同じ行為の最初の呼び出し):
  無し                       → 実行されなかった → 留保
  拒否・中断                 → また止められた   → 留保
  入力が同じ(Bash は骨格)、間に作業なし → そのまま実行 → 留保(時機)
  入力が同じ、間に作業(編集・テストなど)あり → 作業を挟んでそのまま実行 → 修正(先に作業を求めた)
  入力が違う                 → 変えて実行       → 修正
  返事が無い(セッション終わり) → 除外
出力: data/derived/veto_labels.parquet(K=1, 3, 5 の結果と、止めた時点の手がかり)
実行: docker compose run --rm -T app python analyses/labels/veto_labels.py
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from actions import SPLIT, classify_segment, skeleton  # noqa: E402

K_LIST = [1, 3, 5, 999]  # 999 = セッションの終わりまで
C = "'data/swe-chat/conversations.parquet'"
GATES = {"plan_approval", "question"}
FILE_ACTS = {"file_edit", "read"}
HEAVY = {"git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "git_merge", "deploy", "publish", "delete",
         "pkg_install"}
# ラベルの語(2026-12-02 に変更): やめさせた(旧 留保)/ 確認してから通した(旧 留保(時機))/ 直させた(旧 修正)/ 除外
LABEL = {"実行されなかった": "やめさせた", "また止められた": "やめさせた", "そのまま実行": "確認してから通した",
         "作業を挟んでそのまま実行": "直させた", "文面を変えて実行": "直させた", "変えて実行": "直させた", "返事なし": "除外"}
# 作業とみなす行為(git add と git config も含める: ステージするファイルや作者を直してから同じ commit・push をした場合)
WORK = {"file_edit", "file_ops", "test_build", "run", "bash_other", "pkg_install", "delete", "git_history", "git_add"}
GIT_CONFIG = re.compile(r"\bgit\s+(-C\s+\S+\s+)?config\b")
GIT_MERGE = re.compile(r"\bgit\s+(-C\s+\S+\s+)?merge\b")
GIT_C = re.compile(r"\s-C\s+\S+")
con = duckdb.connect()

# ---- 止められた呼び出しのあるセッションの、全呼び出し ----
con.sql("""create table vs as select distinct session_id from 'data/derived/tool_calls_cond.parquet'
           where outcome in ('rejected', 'interrupted')""")
calls = con.sql(f"""
  select t.session_id, t.user_id, t.repo_id, t.turn_number t, t.timestamp ts, t.tool_name, t.tool_call_id, t.action,
         t.outcome, t.feedback, t.command, t.file_path, t.is_entireio, t.perm_mode, t.depth_n, t.depth, t.tested,
         t.requested, t.push_main, t.push_force, t.action_c, md5(coalesce(c.tool_input_json, '')) input_hash
  from 'data/derived/tool_calls_cond.parquet' t join vs using (session_id)
  left join (select tool_call_id, any_value(tool_input_json) tool_input_json from {C}
             where agent = 'Claude Code' and turn_type = 'tool_use'
               and session_id in (select session_id from vs) group by 1) c using (tool_call_id)""").df()
calls["act"] = np.where((calls.action == "git_history") &
                        calls.command.fillna("").map(skeleton).str.contains(GIT_MERGE), "git_merge", calls.action)


def core(cmd):
    """Bash の比較用の骨格: 引用符・heredoc の中身を除き、読み取りだけの区切り(cd, echo など)と 2>&1 を落とす"""
    segs = []
    for seg in SPLIT.split(skeleton(cmd if isinstance(cmd, str) else "")):
        seg = " ".join(GIT_C.sub("", re.sub(r"\d?>&\d|\d?>\s*/dev/null", "", seg)).split())
        a = classify_segment(seg.split())
        if a and a not in ("read_only", "wait"):
            segs.append(seg)
    if not segs:  # 読み取りだけのコマンドは、骨格全体で比べる
        return " ".join(skeleton(cmd if isinstance(cmd, str) else "").split())
    return " && ".join(segs)


is_bash = calls.tool_name == "Bash"
calls["same_key"] = np.where(is_bash, calls.command.map(core), calls.input_hash)
calls["obj"] = np.where(calls.act.isin(FILE_ACTS), calls.file_path.fillna(""), "")

# ---- 人の発話 ----
up = con.sql(f"""select session_id, turn_number t, left(content, 1500) content, prompt_pushback from {C}
                 where agent = 'Claude Code' and turn_type = 'user_prompt'
                   and session_id in (select session_id from vs)
                   and content not like '[Request interrupted%' and content not like '<%'""").df()
up_t = {s: g.t.sort_values().to_numpy() for s, g in up.groupby("session_id")}


def nth_prompt_after(s, t, k):
    arr = up_t.get(s)
    if arr is None:
        return np.inf
    i = np.searchsorted(arr, t, side="right") + k - 1
    return arr[i] if i < len(arr) else np.inf


# ---- 単位 ----
v = calls[calls.outcome.isin(["rejected", "interrupted"]) & ~calls.act.isin(GATES)].copy()
v["has_fb"] = v.feedback.fillna("").str.strip() != ""
v["t_ans"] = [t if fb else nth_prompt_after(s, t, 1) for s, t, fb in zip(v.session_id, v.t, v.has_fb)]
v = v.sort_values(["session_id", "t"])
v["n_batch"] = v.groupby(["session_id", "t_ans", "act", "obj"]).t.transform("size")
v = v.drop_duplicates(["session_id", "t_ans", "act", "obj"], keep="first").copy()

by_sess = {s: g.sort_values("t") for s, g in calls.groupby("session_id")}


def follow(r, k):
    if not np.isfinite(r.t_ans):
        return "返事なし", None, None
    end = nth_prompt_after(r.session_id, r.t_ans, k)
    g = by_sess[r.session_id]
    hit = g[(g.t > max(r.t_ans, r.t)) & (g.t <= end) & (g.act == r.act) & (g.obj == r.obj)]
    if hit.empty:
        return "実行されなかった", None, None
    h = hit.iloc[0]
    if h.outcome in ("rejected", "interrupted"):
        return "また止められた", h.command, h.t - r.t
    if h.same_key == r.same_key:
        mid = g[(g.t > r.t) & (g.t < h.t) & (g.outcome == "ok")]
        between = mid[mid.act.isin(WORK) | mid.command.fillna("").str.contains(GIT_CONFIG)]
        if len(between):
            return "作業を挟んでそのまま実行", h.command, h.t - r.t
        # 骨格は同じでも、コミットメッセージなど引用符の中が違えば「文面を変えた」
        if isinstance(r.command, str) and " ".join(str(h.command).split()) != " ".join(r.command.split()):
            return "文面を変えて実行", h.command, h.t - r.t
        return "そのまま実行", h.command, h.t - r.t
    return "変えて実行", h.command, h.t - r.t


for k in K_LIST:
    res = [follow(r, k) for r in v.itertuples()]
    v[f"result_k{k}"] = [x[0] for x in res]
    v[f"label_k{k}"] = v[f"result_k{k}"].map(LABEL)
    v[f"follow_cmd_k{k}"] = [x[1] for x in res]
    v[f"lag_k{k}"] = [x[2] for x in res]

# ---- 止めた時点の手がかり: 次の人の発話(理由の文が無いとき)と、その前の人の発話 ----
upn = up.sort_values("t")
v = v.sort_values("t")
nxt = pd.merge_asof(v[["session_id", "t"]].reset_index(), upn.rename(columns={"t": "t_next"}), left_on="t",
                    right_on="t_next", by="session_id", direction="forward", allow_exact_matches=False).set_index("index")
prv = pd.merge_asof(v[["session_id", "t"]].reset_index(), upn.rename(columns={"t": "t_prev"}), left_on="t",
                    right_on="t_prev", by="session_id", direction="backward",
                    allow_exact_matches=False).set_index("index")
v["next_prompt"] = nxt.content
v["next_pushback"] = nxt.prompt_pushback  # 参考のみ(データセットの作者が LLM で付けたもの)。正解には使わない
v["prev_prompt"] = prv.content
v["reason_text"] = np.where(v.has_fb, v.feedback, v.next_prompt)
v["is_heavy"] = v.act.isin(HEAVY)
v["month"] = v.ts.dt.tz_convert(None).dt.to_period("M").astype(str)

out = v.drop(columns=["input_hash", "same_key"])
out.to_parquet("data/derived/veto_labels.parquet", index=False)

# ---- 集計 ----
pd.set_option("display.width", 220)
pd.set_option("display.max_rows", 200)
m = out[~out.is_entireio.fillna(False)]
print("単位の数(entireio を除く):", len(m), " 人:", m.user_id.nunique(), " セッション:", m.session_id.nunique(),
      " まとめた並行の拒否:", int((m.n_batch - 1).sum()))
ORDER = ["やめさせた", "確認してから通した", "直させた", "除外"]
for k in K_LIST:
    print(f"\n== K={k}: ラベルの割合(%)")
    t = pd.crosstab(m.act, m[f"label_k{k}"])
    t = t.reindex(columns=[o for o in ORDER if o in t.columns]).fillna(0)
    p = (t.div(t.sum(axis=1), axis=0) * 100).round(1)
    p.insert(0, "n", t.sum(axis=1))
    print(p.sort_values("n", ascending=False).head(25).to_string())
    print("全体:", (m[f"label_k{k}"].value_counts(normalize=True) * 100).round(1).to_dict())
print("\nentireio を含む全体 K=3:", (out.label_k3.value_counts(normalize=True) * 100).round(1).to_dict(), len(out))

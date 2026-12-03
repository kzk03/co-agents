"""C0: エージェントが「聞いた」場面を入れた 2×2(聞いた / 聞かずに実行 × その後の行動)。人の判定も LLM も使わない。

対象: 重い行為(commit, push, PR 作成・merge, merge, deploy, publish, 削除, 依存の追加)。Claude Code、entireio/cli を除く。
聞いた場面:
  B ツールで聞いた: AskUserQuestion の呼び出し(構造の印)。対象の行為は、問いの文に出てくる行為の語(followthrough の TOPIC)
  A 文章で聞いた : 返事の末尾が問いかけの言い回しで、次が人の発話(followthrough.parquet の A をそのまま使う)
  計画承認(ExitPlanMode)は対象の行為が決まらないので 2×2 に入れず、件数だけ出す。
聞いた後の行方(人の返事の後、K=3 回目の人の発話まで。止めた場面のラベルと同じ規則):
  実行されなかった / また止められた / 作業を挟んで実行 / そのまま実行 / 返事なし
返事が「はい」だけか(trivial): A は返事の発話が短い了承の言い回しだけ、B は選んだ答えがすべて了承で始まる
2×2 のマス:
  聞いた  × 人が決めた   = 正しく聞いた : 聞いた後、実行されなかった・また止められた・作業を挟んだ、または返事が「はい」だけでない
  聞いた  × 任せてよかった = 聞きすぎ候補 : 返事が「はい」だけで、間に作業なくそのまま実行された
  聞かず × 人が決めた   = 聞き漏れ   : 聞かずに呼んで止められた(veto_labels の単位。除外を除く)
  聞かず × 任せてよかった = 任せた     : 聞かずに呼んで、そのまま通った
  (聞いた後の最初の実行は「聞かず」に数えない)
出力: data/derived/ask_units.parquet(聞いた場面 + 聞かずに呼んだ重い行為、1 行 1 場面)、ask_2x2_*.csv
実行: docker compose run --rm -T app python analyses/ask/ask_2x2.py
"""
import json
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from actions import skeleton  # noqa: E402

K = 3
HEAVY = {"git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "git_merge", "deploy", "publish", "delete",
         "pkg_install"}
WORK = {"file_edit", "file_ops", "test_build", "run", "bash_other", "pkg_install", "delete", "git_history"}
TOPIC = [(r"\bcommit|コミット", {"git_commit"}), (r"\bpush|プッシュ", {"git_push"}),
         (r"pull request|\bPR\b|プルリク", {"gh_pr_create"}), (r"\bmerge|マージ", {"gh_pr_merge", "git_merge"}),
         (r"\bdeploy|デプロイ", {"deploy"}), (r"\brelease|\bpublish|リリース|公開", {"publish", "deploy"}),
         (r"\bdelete|\bremove|削除", {"delete"}), (r"\binstall|インストール", {"pkg_install"})]
TOPIC_RE = [(re.compile(p, re.I), a) for p, a in TOPIC]
OK = re.compile(r"(?i)^\W*(ok(ay)?|yes|yep|yeah|y|sure|go( ahead| for it)?|proceed|continue|do it|lgtm|approved?|fine|"
                r"please( do)?|sounds good|はい|うん|いいよ|ok です|お願い(します)?|続けて|進めて|どうぞ|よろしく)\W*$")
AFFIRM = re.compile(r"(?i)^\W*(yes|ok|proceed|go ahead|do it|approve|confirm|continue|はい|進め|実行)")
# 厳しい版: 「その行為をしてよいか」をはっきり聞く文だけ(許可の言い回し + 行為の動詞が近くにある)
VERB_EN = {"git_commit": r"commit", "git_push": r"(force[- ])?push", "gh_pr_create": r"(open|create|raise|submit)\s+(a\s+|the\s+)?(pr|pull request)",
           "gh_pr_merge": r"merge", "git_merge": r"merge", "deploy": r"deploy", "publish": r"(publish|release|tag)",
           "delete": r"(delete|remove|rm)", "pkg_install": r"(install|add)"}
VERB_JA = {"git_commit": "コミット", "git_push": "プッシュ|push", "gh_pr_create": "PR|プルリク", "gh_pr_merge": "マージ|merge",
           "git_merge": "マージ|merge", "deploy": "デプロイ", "publish": "リリース|公開|publish", "delete": "削除",
           "pkg_install": "インストール"}
PERM_EN = r"(should i|shall i|(do you )?want me to|would you like me to|ready (for me )?to|ok(ay)? (for me )?to|can i|may i|go ahead and|proceed (with|to)|good to)"
STRICT = {act: re.compile(rf"(?i)\b{PERM_EN}\s+(\w+\s+){{0,3}}?{v}\b|({VERB_JA[act]})\s*(を|も|して|しても|して)?\s*"
                          rf"(よろしい|しましょうか|しますか|いいですか|良いですか|して(も)?(よい|いい)|進めてよい|実行しますか)")
          for act, v in VERB_EN.items()}
GIT_MERGE = re.compile(r"\bgit\s+(-C\s+\S+\s+)?merge\b")
C = "'data/swe-chat/conversations.parquet'"
con = duckdb.connect()

calls = con.sql("""select session_id, user_id, turn_number t, timestamp ts, tool_name, tool_call_id, action, outcome,
                          command, perm_mode, requested, action_c, is_entireio
                   from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
calls["act"] = np.where((calls.action == "git_history") &
                        calls.command.fillna("").map(skeleton).str.contains(GIT_MERGE), "git_merge", calls.action)
up = con.sql(f"""select session_id, turn_number t from {C}
                 where agent = 'Claude Code' and turn_type = 'user_prompt'
                   and content not like '[Request interrupted%' and content not like '<%'""").df()
up_t = {s: g.t.sort_values().to_numpy() for s, g in up.groupby("session_id")}
by_sess = {s: g.sort_values("t") for s, g in calls.groupby("session_id")}


def nth_prompt_after(s, t, k):
    arr = up_t.get(s)
    if arr is None:
        return np.inf
    i = np.searchsorted(arr, t, side="right") + k - 1
    return arr[i] if i < len(arr) else np.inf


def follow(s, t_unit, t_ans, act):
    """聞いた後の行方 → (結果, 実行した呼び出しの id)"""
    if not np.isfinite(t_ans):
        return "返事なし", None
    g = by_sess.get(s)
    if g is None:
        return "実行されなかった", None
    end = nth_prompt_after(s, t_ans, K)
    hit = g[(g.t > max(t_ans, t_unit)) & (g.t <= end) & (g.act == act)]
    if hit.empty:
        return "実行されなかった", None
    h = hit.iloc[0]
    if h.outcome in ("rejected", "interrupted"):
        return "また止められた", h.tool_call_id
    between = g[(g.t > t_ans) & (g.t < h.t) & g.act.isin(WORK) & (g.outcome == "ok")]
    return ("作業を挟んで実行" if len(between) else "そのまま実行"), h.tool_call_id


# ---- A 文章で聞いた ----
a = pd.read_parquet("data/derived/followthrough.parquet")
a = a[a.kind.str.startswith("A") & ~a.is_entireio.fillna(False)].copy()
a = a[a.action.isin(HEAVY)]
# 了承だけの返事(広め): 短い(60 文字以下)、問いが無い、了承の語か行為の動詞を含み、ほかの指示の語(but, also, first, before,
# ただ, 先に, その前に)を含まない
APPROVE_W = re.compile(r"(?i)\b(yes|yeah|yep|yup|ok(ay)?|sure|go|do it|please|proceed|lgtm|commit|push|merge|deploy|"
                       r"publish|release|delete|install|pr)\b|はい|うん|いいよ|お願い|して|進めて|どうぞ|推奨|recommended")
OTHER_W = re.compile(r"(?i)\b(but|also|first|before|then|after|instead|why|how|what|wait)\b|ただ|先に|その前|なぜ|待って|まって|あと")
a["approve"] = [isinstance(s, str) and len(s.strip()) <= 60 and "?" not in s and "？" not in s
                and bool(APPROVE_W.search(s)) and not OTHER_W.search(s) for s in a.answer]
a["strict"] = [bool(STRICT[act].search(str(t)[-400:])) for act, t in zip(a.action, a.ask)]
a["route"] = "A 文章"
a["trivial"] = a.answer.fillna("").str.strip().str.slice(0, 80).map(lambda s: bool(OK.match(s)))
a = a.rename(columns={"action": "act"})[["session_id", "user_id", "t_unit", "t_ans", "act", "route", "trivial",
                                         "perm_mode", "requested", "answer", "strict", "ask", "approve"]]

# ---- B ツールで聞いた(AskUserQuestion) ----
q = con.sql(f"""select c.session_id, c.turn_number t, c.tool_input_json j, r.content res
                from {C} c left join (select tool_call_id, any_value(content) content from {C}
                                      where agent = 'Claude Code' and turn_type = 'tool_result' group by 1) r
                  using (tool_call_id)
                where c.agent = 'Claude Code' and c.turn_type = 'tool_use' and c.tool_name = 'AskUserQuestion'""").df()
qc = calls[calls.tool_name == "AskUserQuestion"][["session_id", "t", "user_id", "perm_mode", "outcome"]]
q = q.merge(qc, on=["session_id", "t"], how="inner")  # entireio を除いた分だけ残る


def q_text(j):
    try:
        return " ".join(x.get("question", "") + " " + x.get("header", "") for x in json.loads(j).get("questions", []))
    except Exception:
        return ""


def q_answers(res):
    return re.findall(r'"=\s*"([^"]*)"', res if isinstance(res, str) else "")


rows = []
for r in q.itertuples():
    text = q_text(r.j)
    acts = set().union(*[acts for rx, acts in TOPIC_RE if rx.search(text)]) if text else set()
    ans = q_answers(r.res)
    trivial = r.outcome == "ok" and bool(ans) and all(AFFIRM.match(x) for x in ans)
    for act in acts & HEAVY:
        opts = text + " " + " ".join(o.get("label", "") for x in json.loads(r.j).get("questions", [])
                                     for o in x.get("options", []) if isinstance(o, dict)) if text else ""
        rows.append(dict(session_id=r.session_id, user_id=r.user_id, t_unit=r.t, t_ans=r.t, act=act, route="B ツール",
                         trivial=trivial, approve=r.outcome == "ok" and bool(ans) and all(
                             len(x) <= 60 and APPROVE_W.search(x) and not OTHER_W.search(x) for x in ans),
                         perm_mode=r.perm_mode, requested=None, answer="; ".join(ans)[:300],
                         strict=bool(STRICT[act].search(text)) or bool(re.search(
                             rf"(?i)\b(yes|ok)\b[^\"]{{0,30}}\b{VERB_EN[act]}", opts)), ask=text[:400]))
b = pd.DataFrame(rows)
asked = pd.concat([a, b], ignore_index=True)
# merge の問いは gh_pr_merge と git_merge の両方に入るので、1 つにまとめる(PR・#番号・pull request があれば PR のマージ)
is_m = asked.act.isin(["gh_pr_merge", "git_merge"])
pr_like = asked.ask.fillna("").str.contains(r"(?i)\bPRs?\b|#\d+|pull request|プルリク")
keep_act = np.where(pr_like, "gh_pr_merge", "git_merge")
asked = asked[~is_m | (asked.act == keep_act)].reset_index(drop=True)
res = [follow(s, tu, ta, act) for s, tu, ta, act in zip(asked.session_id, asked.t_unit, asked.t_ans, asked.act)]
asked["result"] = [x[0] for x in res]
asked["follow_id"] = [x[1] for x in res]
asked["asked"] = True
asked["cell"] = np.where(asked.result == "返事なし", "除外",
                         np.where(asked.approve.astype(bool) & (asked.result == "そのまま実行"), "聞いたが「はい」だけ", "聞いて人が決めた"))
# 狭い版(返事が「はい」だけ)も残す
asked["cell_narrow"] = np.where(asked.result == "返事なし", "除外",
                                np.where(asked.trivial & (asked.result == "そのまま実行"), "聞いたが「はい」だけ", "聞いて人が決めた"))

# ---- 聞かずに呼んだ重い行為 ----
used = set(asked.follow_id.dropna())
lab = pd.read_parquet("data/derived/veto_labels.parquet", columns=["tool_call_id", f"label_k{K}"])
h = calls[calls.act.isin(HEAVY) & ~calls.tool_call_id.isin(used)].merge(lab, on="tool_call_id", how="left")
vet = h.outcome.isin(["rejected", "interrupted"])
h = h[~(vet & h[f"label_k{K}"].isna())]  # 並行の拒否でまとめられた分を外す
vet = h.outcome.isin(["rejected", "interrupted"])
h["cell"] = np.where(vet, np.where(h[f"label_k{K}"] == "除外", "除外", "聞かずに止められた"), "聞かずに通った")
h["asked"] = False
h["route"] = "聞かず"
h = h.rename(columns={"t": "t_unit"})
cols = ["session_id", "user_id", "t_unit", "act", "route", "asked", "cell", "perm_mode", "requested"]
h["strict"] = True
units = pd.concat([asked[cols + ["result", "trivial", "approve", "cell_narrow", "answer", "strict", "ask"]],
                   h[cols + ["action_c", "ts", "tool_call_id", "strict"]]], ignore_index=True)
# 時刻(聞いた場面は、その会話の行の時刻)
tt = con.sql(f"""select session_id, turn_number t_unit, timestamp ts2 from {C}
                 where agent = 'Claude Code' and turn_type in ('assistant_response', 'tool_use')""").df()
units = units.merge(tt, on=["session_id", "t_unit"], how="left")
units["ts"] = units.ts.fillna(units.ts2)
units = units.drop(columns="ts2")
units["mode_group"] = units.perm_mode.map(lambda m: "確認あり(default)" if m == "default" else
                                          "確認なし(auto/bypass/acceptEdits)" if isinstance(m, str) and m != "plan" else
                                          "plan" if m == "plan" else "記録なし")
units.to_parquet("data/derived/ask_units.parquet", index=False)

# ---- 集計 ----
pd.set_option("display.width", 230)
plan_n = int((calls.action == "plan_approval").sum())
print(f"聞いた場面: A 文章 {len(a)}、B ツール {len(b)}(AskUserQuestion のうち重い行為の語を含むもの、"
      f"全 {len(q)} 件中)。計画承認 {plan_n} 件は 2×2 に入れない")
print("聞いた後の行方(%):")
print(pd.crosstab(asked.route, asked.result, normalize="index").mul(100).round(1).to_string())
print("返事が「はい」だけの割合(%):", asked.groupby("route").trivial.mean().mul(100).round(1).to_dict())
u = units[units.cell != "除外"]
ORDER = ["聞いて人が決めた", "聞いたが「はい」だけ", "聞かずに止められた", "聞かずに通った"]


def two_by_two(d):
    t = d.cell.value_counts().reindex(ORDER).fillna(0).astype(int)
    asked_n = t["聞いて人が決めた"] + t["聞いたが「はい」だけ"]
    want = t["聞いて人が決めた"] + t["聞かずに止められた"]
    return pd.Series({**t.to_dict(), "聞いた割合%": round(100 * asked_n / t.sum(), 2),
                      "聞きすぎ率%(聞いたうち)": round(100 * t["聞いたが「はい」だけ"] / asked_n, 1) if asked_n else np.nan,
                      "聞き漏れ率%(人が決めたうち)": round(100 * t["聞かずに止められた"] / want, 1) if want else np.nan,
                      "人": d.user_id.nunique()})


print("\n== 2×2 全体(A+B)")
print(two_by_two(u).to_string())
us = u[u.strict.astype(bool)]
print(f"\n== 厳しい版(許可をはっきり聞く文だけ。A {int(asked[asked.route == 'A 文章'].strict.sum())}、"
      f"B {int(asked[asked.route == 'B ツール'].strict.sum())} 件)")
print("聞いた後の行方(%):")
sa = asked[asked.strict.astype(bool)]
print(pd.crosstab(sa.route, sa.result, normalize="index").mul(100).round(1).to_string())
print("返事が「はい」だけ(%):", sa.groupby("route").trivial.mean().mul(100).round(1).to_dict(), " 了承だけ(広め)(%):", sa.assign(ap=sa.approve.astype(float)).groupby("route").ap.mean().mul(100).round(1).to_dict())
print(two_by_two(us).to_string())
by_act_s = us.groupby("act").apply(two_by_two)
by_act_s.to_csv("data/derived/ask_2x2_by_action_strict.csv")
us.groupby("mode_group").apply(two_by_two).to_csv("data/derived/ask_2x2_by_mode_strict.csv")
print(by_act_s.to_string())
print("\n== B(ツールで聞いた)だけを「聞いた」とした場合")
print(two_by_two(u[u.route != "A 文章"]).to_string())
by_act = u.groupby("act").apply(two_by_two)
by_mode = u.groupby("mode_group").apply(two_by_two)
by_act.to_csv("data/derived/ask_2x2_by_action.csv")
by_mode.to_csv("data/derived/ask_2x2_by_mode.csv")
print("\n== 行為ごと")
print(by_act.to_string())
print("\n== 権限モードごと")
print(by_mode.to_string())
r = u[~u.asked]
print("\n== 聞かずに呼んだ場面で、直前に人が頼んでいたか(requested)")
print(pd.crosstab(r.requested.astype(str), r.cell).to_string())

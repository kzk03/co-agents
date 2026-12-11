"""PPP3: 「聞いた」まわりの主な数字を、直した「頼まれたか」(requested_v2)で数え直す(元のファイルは書き換えない)。

何をしたか:
  元の「頼まれたか」は「直前の人の発話にその行為の語があるか」で、エージェントの提案(「Want me to commit and push?」)に
  人が短く了承した場面(「yes」「お願いします」)を頼まれていないと数えていた。analyses/ask/requested_v2.py の
  requested_v2 は (1) < で始まる差し込みの行を飛ばし、(2) 短い了承 + 前のエージェントの返事の最後 600 字に行為の語と
  問いかけ、があれば頼まれたとし、(3) 打ち間違いを語に足したもの。これで次を数え直し、元と並べる。
    1. 重い行為の場面のうち頼まれていない割合 / 頼まれた・頼まれていない別の聞いた率
    2. 頼まれていない場面だけの 2×2 のマス(聞いて人が決めた / 聞いたが「はい」だけ / 聞かずに止められた / 聞かずに通った)
    3. ask_timing.py の 自走の深さ × 聞いた率(全体・頼まれていない場面だけ)、頼まれ × 聞いた率、モード × 頼まれ
    4. ask_vs_interrupts.py の順位相関(行為ごとの聞いた割合 対 聞かずに止められた率 / 中断の率)を、頼まれていない場面だけで
    5. 「頼まれずに実行」(聞かずに通った かつ 頼まれていない)の件数
  頼まれたかの決め方(どれも「場面の時点 t_unit より前」の人の発話で決める):
    旧  = ask_timing.py の req(TOPIC の正規表現。< で始まる行と中断の行は人の発話に入れない)。全場面に同じ規則。
    新  = requested_v2.py の judge と同じ規則を、全場面の t_unit で当てたもの(この中で書き直した。git_merge は
          requested_v2 に無いので gh_pr_merge と同じ語 \\bmerge|マージ を使う)。
    旧+了承 = 旧 OR 新の理由が「提案への了承」(語の違いを除いて、了承の足し分だけの効き目を見る)。
  聞いた場面(A 文章・B ツール)には tool_call_id が無いので parquet を結合できない。後に続いた実行の呼び出し(follow_id)
  を使うと、その直前の人の発話は「聞かれて答えた yes」そのものになり、v2 ではほぼ全部が「提案への了承」= 頼まれたになる
  (循環)。そこで聞いた場面は、問いの時点(t_unit)より前の人の発話に同じ規則を当てる。聞かずに呼んだ場面は
  tool_call_id で requested_v2.parquet と結合し、書き直した規則との一致率を出して確かめる(git_merge は parquet に無い)。
使ったデータ:
  data/derived/ask_units.parquet(cell='除外' を除く 67,175 行 = 聞いた 8,416 + 聞かず 58,759。厳しい版 strict=True 61,602 行)
    列: session_id, user_id, t_unit, act, asked, cell, strict, perm_mode, route, tool_call_id, requested
  data/derived/requested_v2.parquet(60,670 行: tool_call_id, requested, requested_v2, why)
  data/derived/tool_calls_cond.parquet(is_entireio を除く: session_id, turn_number, tool_call_id, action, outcome, command)
  data/derived/turn_interrupts.parquet(3,059 行: session_id, t_call, action)
  data/swe-chat/conversations.parquet(agent='Claude Code' の user_prompt / assistant_response。'[Request interrupted' で始まる行は除く)
確かめたこと(2026-12-03 の実行):
  書き直した新規則と parquet の requested_v2 の一致 99.6%(聞かず 57,552 件)。
  旧→新で頼まれたになった場面(厳しい版): 提案への了承 1,445 件(聞いた 69)、語の違い 2,493 件(pkg_install 996 など)。
  例を目で読んだ精度(default_rng(1)): 提案への了承 15/30(聞かず 10/15、聞いた 5/15)、語の違い 5/20
  (「create a todo list based on priority and dependencies」の定型文、pre-commit、"clean" などの誤り)。
  → 語の違いを含む「新」は頼まれたを多めに取る。了承の足し分だけの「旧+了承」を主に見る。
出力: data/derived/ask_recount_v2.csv(表, 区分, 指標, 旧, 新, 旧+了承 の長い表)
再現手順:
  入力を作る順: pipeline(tool_calls → permission_mode → conditions)→ analyses/followthrough/followthrough.py
    → analyses/labels/veto_labels.py → analyses/ask/ask_2x2.py → analyses/ask/requested_v2.py
    → analyses/turn_interrupts を作るスクリプト(turn_interrupts.parquet)
  実行: docker compose run --rm -T app python analyses/ask/ask_recount_v2.py
  乱数: 入れ替わり例の抽出に numpy default_rng(1)。
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from actions import skeleton  # noqa: E402

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)
C = "'data/swe-chat/conversations.parquet'"
con = duckdb.connect()

u = pd.read_parquet("data/derived/ask_units.parquet",
                    columns=["session_id", "user_id", "t_unit", "act", "asked", "cell", "strict", "perm_mode", "route",
                             "tool_call_id", "requested"])
u = u[u.cell != "除外"].reset_index(drop=True)
print("ask_units(除外を除く):", len(u), " 聞いた:", int(u.asked.sum()), " 厳しい版:", int(u.strict.sum()))

# ---- 人の発話とエージェントの返事 ----
conv = con.sql(f"""select session_id, turn_number t, turn_type, left(content, 4000) content from {C}
                   where agent = 'Claude Code' and turn_type in ('user_prompt', 'assistant_response')""").df()
conv = conv[~conv.content.fillna("").str.startswith("[Request interrupted")]
conv = conv[conv.session_id.isin(set(u.session_id))].sort_values(["session_id", "t"])
print("会話の行(user_prompt + assistant_response、該当会話):", len(conv))
S = {}
for s, g in conv.groupby("session_id"):
    S[s] = (g.t.to_numpy(), g.turn_type.to_numpy(), g.content.fillna("").to_numpy())

# 旧: ask_timing.py の TOPIC(そのまま写す)
NOUN_COMMIT = r"(?<!later )(?<!previous )(?<!last )(?<!earlier )(?<!latest )(?<!recent )(?<!initial )(?<!each )(?<!every )"
TOPIC = [(rf"{NOUN_COMMIT}(?<![-/.])\bcommit\b(?!-)(?!\s+(hash|message|id|sha|history|log)\b)|コミット", {"git_commit"}),
         (r"(?<![-/.])\bpush\b(?!-)|プッシュ", {"git_push"}),
         (r"pull request|\bPR\b|プルリク", {"gh_pr_create"}), (r"(?<![-/.])\bmerge\b(?!-)|マージ", {"gh_pr_merge", "git_merge"}),
         (r"\bdeploy\b|デプロイ", {"deploy"}), (r"\brelease\b|\bpublish\b|リリース|公開", {"publish", "deploy"}),
         (r"\bdelete\b|\bremove\b|削除", {"delete"}), (r"\binstall\b|インストール", {"pkg_install"})]
OLD_RX = {}
for p, acts in TOPIC:
    for a in acts:
        OLD_RX[a] = re.compile(OLD_RX[a].pattern + "|" + p if a in OLD_RX else p, re.I)

# 新: requested_v2.py の規則(そのまま写す + git_merge)
REQ = {"git_commit": r"\bcommit|コミット|\bcomit|\bcommt",
       "git_push": r"\bpush|プッシュ|\bship\b|\bpsuh|\bpussh",
       "gh_pr_create": r"\bpr\b|pull request|プルリク|\bpr作",
       "gh_pr_merge": r"\bmerge|マージ", "git_merge": r"\bmerge|マージ",
       "deploy": r"deploy|デプロイ|release|リリース",
       "publish": r"publish|release|リリース|公開",
       "delete": r"delete|remove|\brm\b|clean|prune|削除|消して|消す",
       "pkg_install": r"install|\badd\b|dependenc|依存|インストール|パッケージ"}
YES = re.compile(r"(?i)^\W*(y|yes|yeah|yep|yup|sure|ok|okay|go|go ahead|go for it|do it|please|please do|proceed|sounds good|lgtm|ship it|continue|approved?|that'?s fine|fine)\b"
                 r"|^\W*(はい|うん|お願い|おねがい|どうぞ|進めて|やって|それで|ok|おk|了解|いいよ|いいです|大丈夫)")
QUESTION = re.compile(r"\?|？|しますか|しましょうか|よろしいですか|いいですか|でしょうか|\bshall i\b|\bshould i\b|\bwant me to\b|\bwould you like\b|\bready to\b")


def judge(s, t, a):
    """→ (旧 req, 新 req, 新の理由, 人の発話, 前のエージェントの返事の末尾)"""
    x = S.get(s)
    if x is None:
        return False, False, "なし", "", ""
    ts, tt, cc = x
    k = np.searchsorted(ts, t, side="left")  # t より前
    ts, tt, cc = ts[:k], tt[:k], cc[:k]
    real = np.where((tt == "user_prompt") & ~np.char.startswith(cc.astype(str), "<"))[0] if k else np.array([], int)
    if len(real) == 0:
        return False, False, "なし", "", ""
    i = real[-1]
    human = cc[i]
    old = bool(OLD_RX[a].search(human))
    txt = human.lower()
    ar = np.where(tt[:i] == "assistant_response")[0]
    last = cc[ar[-1]][-600:].lower() if len(ar) else ""
    if re.search(REQ[a], txt):
        ups = np.where(tt == "user_prompt")[0]
        return old, True, ("語あり" if ups[-1] == i else "差し込みの前の発話に語あり"), human, last
    if len(txt) < 120 and YES.search(txt) and last and re.search(REQ[a], last) and QUESTION.search(last):
        return old, True, "提案への了承", human, last
    return old, False, "語なし", human, last


res = [judge(s, t, a) for s, t, a in zip(u.session_id, u.t_unit, u.act)]
u["req_old"] = [r[0] for r in res]
u["req_new"] = [r[1] for r in res]
u["why_new"] = [r[2] for r in res]
u["human"] = [r[3] for r in res]
u["agent_tail"] = [r[4] for r in res]
u["req_hyb"] = u.req_old | (u.why_new == "提案への了承")

# 聞かずの場面は parquet と結合して確かめる
rv = pd.read_parquet("data/derived/requested_v2.parquet", columns=["tool_call_id", "requested", "requested_v2", "why"])
rv = rv.rename(columns={"requested": "pipe_v1", "requested_v2": "pipe_v2", "why": "pipe_why"})
rv = rv.dropna(subset=["tool_call_id"]).drop_duplicates("tool_call_id")
n0 = len(u)
u = u.join(rv.set_index("tool_call_id"), on="tool_call_id")  # 聞いた場面(tool_call_id 無し)は空のまま
assert len(u) == n0
na = u[~u.asked & u.pipe_v2.notna()]
print(f"\n聞かずの場面で parquet と結合できた: {len(na)} / {int((~u.asked).sum())}(残りは git_merge、parquet に無い)")
print(f"書き直した新規則 と parquet の requested_v2 の一致: {(na.req_new == na.pipe_v2.astype(bool)).mean():.4f}")
print("旧(ask_timing の req)と パイプラインの requested(conditions.py)の一致:",
      f"{(na.req_old == na.pipe_v1.astype(bool)).mean():.4f}")
ok_na = na[na.cell == "聞かずに通った"]
print(f"参考(パイプラインの旗で数えた「頼まれずに実行」、git_merge を除く {len(ok_na)} 件中): "
      f"requested(元) {int((~ok_na.pipe_v1.astype(bool)).sum())} → requested_v2 {int((~ok_na.pipe_v2.astype(bool)).sum())}")

# ---- 自走の深さ(ask_timing.py と同じ) ----
calls = con.sql("""select session_id, turn_number t, tool_call_id, action, outcome, command
                   from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
GIT_MERGE = re.compile(r"\bgit\s+(-C\s+\S+\s+)?merge\b")
calls["act"] = np.where((calls.action == "git_history") &
                        calls.command.fillna("").map(skeleton).str.contains(GIT_MERGE), "git_merge", calls.action)
up = conv[(conv.turn_type == "user_prompt") & ~conv.content.fillna("").str.startswith("<")][["session_id", "t"]]
upt = {s: g.t.to_numpy() for s, g in up.groupby("session_id")}
ct = {s: g.t.sort_values().to_numpy() for s, g in calls.groupby("session_id")}
depth = []
for s, tu in zip(u.session_id, u.t_unit):
    a = upt.get(s)
    tp = a[np.searchsorted(a, tu, side="left") - 1] if a is not None and np.searchsorted(a, tu, side="left") > 0 else -1
    c = ct.get(s)
    depth.append(0 if c is None else int(((c > tp) & (c < tu)).sum()))
u["depth"] = depth
u["depth_bin"] = pd.cut(u.depth, [-1, 0, 5, 30, np.inf], labels=["0", "1–5", "6–30", "31+"]).astype(str)
u["mode4"] = u.perm_mode.map(lambda m: "自動系(auto/bypass)" if m in ("auto", "bypassPermissions") else
                             "確認系(default/acceptEdits)" if m in ("default", "acceptEdits") else
                             "plan" if m == "plan" else "記録なし")

# ---- 集計 ----
OUT = []
VERS = [("旧", "req_old"), ("新", "req_new"), ("旧+了承", "req_hyb")]


def put(table, slice_, metric, vals):
    OUT.append({"表": table, "区分": slice_, "指標": metric, **vals})


def show(table):
    d = pd.DataFrame([r for r in OUT if r["表"] == table])
    print(f"\n== {table}")
    print(d.drop(columns="表").to_string(index=False))


ORDER = ["聞いて人が決めた", "聞いたが「はい」だけ", "聞かずに止められた", "聞かずに通った"]
for vname, d in [("厳しい版", u[u.strict]), ("広い版", u)]:
    T = f"1. 頼まれていない割合と聞いた率 [{vname}]"
    put(T, "全場面", "場面数", {v: len(d) for v, _ in VERS})
    put(T, "全場面", "頼まれていない%", {v: round(100 * (~d[c]).mean(), 1) for v, c in VERS})
    nd = d[~d.asked]
    put(T, "聞かずに呼んだ場面", "頼まれていない%", {v: round(100 * (~nd[c]).mean(), 1) for v, c in VERS})
    for lab, val in [("頼まれていない", False), ("頼まれた", True)]:
        put(T, lab, "場面数", {v: int((d[c] == val).sum()) for v, c in VERS})
        put(T, lab, "聞いた率%", {v: round(100 * d[d[c] == val].asked.mean(), 2) for v, c in VERS})
    put(T, "頼まれた/頼まれていない", "聞いた率の比", {
        v: round(d[d[c]].asked.mean() / d[~d[c]].asked.mean(), 2) for v, c in VERS})
    show(T)

    T = f"2. 頼まれていない場面だけの 2×2 [{vname}]"
    for cell in ORDER:
        put(T, cell, "件数", {v: int((d[~d[c]].cell == cell).sum()) for v, c in VERS})
        put(T, cell, "%", {v: round(100 * (d[~d[c]].cell == cell).mean(), 2) for v, c in VERS})

    def rates(x):
        t = x.cell.value_counts().reindex(ORDER).fillna(0)
        asked_n = t.iloc[0] + t.iloc[1]
        want = t.iloc[0] + t.iloc[2]
        return 100 * t.iloc[1] / asked_n, 100 * t.iloc[2] / want
    put(T, "聞きすぎ率%(聞いたうち はいだけ)", "%", {v: round(rates(d[~d[c]])[0], 1) for v, c in VERS})
    put(T, "聞き漏れ率%(人が決めたうち 聞かずに止められた)", "%", {v: round(rates(d[~d[c]])[1], 1) for v, c in VERS})
    put(T, "参考: 頼まれた場面の聞きすぎ率%", "%", {v: round(rates(d[d[c]])[0], 1) for v, c in VERS})
    put(T, "頼まれずに実行(聞かずに通った かつ 頼まれていない)", "件数",
        {v: int(((d.cell == "聞かずに通った") & ~d[c]).sum()) for v, c in VERS})
    show(T)

    T = f"3. 自走の深さ × 聞いた率 [{vname}]"
    for b in ["0", "1–5", "6–30", "31+"]:
        g = d[d.depth_bin == b]
        put(T, f"全場面 深さ {b}", "聞いた率%(頼まれに依らない)", {v: round(100 * g.asked.mean(), 1) for v, _ in VERS})
    for b in ["0", "1–5", "6–30", "31+"]:
        put(T, f"頼まれていない 深さ {b}", "場面数", {v: int(((d.depth_bin == b) & ~d[c]).sum()) for v, c in VERS})
        put(T, f"頼まれていない 深さ {b}", "聞いた率%",
            {v: round(100 * d[(d.depth_bin == b) & ~d[c]].asked.mean(), 1) for v, c in VERS})
        put(T, f"頼まれた 深さ {b}", "聞いた率%",
            {v: round(100 * d[(d.depth_bin == b) & d[c]].asked.mean(), 1) for v, c in VERS})
    for m in ["自動系(auto/bypass)", "確認系(default/acceptEdits)", "記録なし"]:
        for lab, val in [("頼まれていない", False), ("頼まれた", True)]:
            put(T, f"{m} | {lab}", "聞いた率%",
                {v: round(100 * d[(d.mode4 == m) & (d[c] == val)].asked.mean(), 1) for v, c in VERS})
    show(T)

# ---- 4. 行為ごとの順位相関(ask_vs_interrupts.py)。広い版(元と同じ ask_2x2_by_action の母集団) ----
ti0 = pd.read_parquet("data/derived/turn_interrupts.parquet", columns=["session_id", "t_call", "action"])
# 中断の直前の呼び出しを (session_id, turn_number, action) で引く。同じ turn に同じ行為が複数あれば最初の 1 つ
key = calls[["session_id", "t", "action", "tool_call_id"]].drop_duplicates(["session_id", "t", "action"])
key = key.assign(t_call=key.t.astype(float)).drop(columns="t")
ti = ti0.reset_index().merge(key, on=["session_id", "t_call", "action"], how="left").drop_duplicates("index")
assert len(ti) == len(ti0)
rq = pd.concat([u[~u.asked][["tool_call_id", "req_old", "req_new", "req_hyb"]].dropna(subset=["tool_call_id"])])
# 中断の直前の呼び出しの頼まれ(重い行為で ask_units にあるもの)
ti = ti.merge(rq, on="tool_call_id", how="left")
callreq = calls.merge(rq, on="tool_call_id", how="left")
HEAVY_A = set(u.act)
print(f"\n中断 {len(ti)} 件。直前が重い行為: {int(ti.action.isin(HEAVY_A).sum())}、そのうち ask_units(聞かず)の呼び出しに結び付いたもの: {int(ti.req_new.notna().sum())}")
T = "4. 行為ごとの順位相関(広い版)"
acts = sorted(u.act.unique())


def per_act(d, ti_d, calls_d):
    rows = {}
    for a in acts:
        g = d[d.act == a]
        stop, ok = (g.cell == "聞かずに止められた").sum(), (g.cell == "聞かずに通った").sum()
        n_calls = (calls_d.action == a).sum() if a != "git_merge" else np.nan
        rows[a] = {"聞いた割合%": 100 * g.asked.mean() if len(g) else np.nan,
                   "聞かずに止められた率": 1000 * stop / (stop + ok) if stop + ok else np.nan,
                   "中断の率": 1000 * (ti_d.action == a).sum() / n_calls if n_calls else np.nan}
    return pd.DataFrame(rows).T


tabs = {"全場面": per_act(u, ti0, calls)}
for v, c in VERS:
    tabs[v] = per_act(u[~u[c]], ti[ti[c] == False], callreq[callreq[c] == False])  # noqa: E712
for k, t in tabs.items():
    print(f"\n[{'全場面(元の ask_vs_interrupts)' if k == '全場面' else '頼まれていない場面だけ ' + k}]\n{t.round(2).to_string()}")


def rho(t, col):
    return round(t["聞いた割合%"].corr(t[col], method="spearman"), 2)


for col in ["聞かずに止められた率", "中断の率"]:
    put(T, "全場面(頼まれに依らない。元の数字)", f"順位相関 聞いた割合 対 {col}", {v: rho(tabs["全場面"], col) for v, _ in VERS})
    put(T, "頼まれていない場面だけ", f"順位相関 聞いた割合 対 {col}", {v: rho(tabs[v], col) for v, _ in VERS})
show(T)

pd.DataFrame(OUT).to_csv("data/derived/ask_recount_v2.csv", index=False)
print("\n→ data/derived/ask_recount_v2.csv")

# ---- 5. 入れ替わりの数と例 ----
for vname, d in [("厳しい版", u[u.strict]), ("広い版", u)]:
    print(f"\n[{vname}] 旧→新 の入れ替わり(聞いた/聞かず × 理由):")
    f = d[d.req_old != d.req_new]
    print(pd.crosstab([f.asked, f.req_old], f.why_new).to_string())
rng = np.random.default_rng(1)
fl = u[u.strict & ~u.req_old & u.req_new & (u.why_new == "提案への了承")]
print(f"\n頼まれていない → 頼まれた(提案への了承、厳しい版)の例: 全 {len(fl)} 件(聞いた {int(fl.asked.sum())})")
for part in [fl[fl.asked], fl[~fl.asked]]:
    pick = part.iloc[rng.choice(len(part), min(15, len(part)), replace=False)]
    for r in pick.itertuples():
        print(f"- [{r.act}|asked={r.asked}|{r.cell}] 人: {' '.join(r.human.split())[:80]} || 前のエージェント: …{' '.join(r.agent_tail.split())[-200:]}")
fl2 = u[u.strict & ~u.req_old & u.req_new & (u.why_new != "提案への了承")]
print(f"\n頼まれていない → 頼まれた(語の違い、厳しい版)の例: 全 {len(fl2)} 件。行為ごと:", fl2.act.value_counts().to_dict())
for r in fl2.iloc[rng.choice(len(fl2), min(20, len(fl2)), replace=False)].itertuples():
    h = " ".join(r.human.split()).lower()
    m = re.search(REQ[r.act], h)
    lo = max(0, (m.start() if m else 0) - 70)
    print(f"- [{r.act}|asked={r.asked}|{r.why_new}] …{h[lo:lo + 170]}")

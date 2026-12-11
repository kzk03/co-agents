"""LLL-D1: 重い行為の前に、エージェントの思考(assistant_thinking)に「人に聞くべきか・許可があるか」を考えた跡があるか。
それが、実際に聞いたこと・止められたことと関係するか。人の判定も LLM も使わない(正規表現だけ)。

やったこと:
  1. ask_units.parquet の 1 行(重い行為の場面: 聞いた場面 + 聞かずに呼んだ重い行為)ごとに、
     直前の人の発話(t_p)から、その場面(行為の呼び出し、または聞いた返事)の行(t_unit)までの、
     中身のある思考の行をつなげる(窓 = 「発話以降」)。行為の直前のツール呼び出しより後の思考だけの窓(「直前」)も作る。
  2. 思考の文を型に分ける(正規表現。1 文ずつ当てる。型ごとに 30 件を読んで精度を確かめ、外れの型を直した):
     a 聞くか・許可を考えた = a_ask または a_perm
         a_ask  : 人に聞く・人と確認することを考えた文(I should ask the user …, check with them, should I ask)
                  ※ 許可に限らず、やり方を聞く・情報を頼むものも入る
         a_perm : 人の許可・承認・同意を考えた文(explicit permission, without asking, the user hasn't asked to push …)
     a_req      : 「The user wants me to commit and push.」のような、頼まれた重い行為の言い直し(迷いではないので a に入れない)
     b 聞かずに進めると決めた : 「I'll go ahead and commit」「rather than asking」「already approved」「no need to ask」など
                                (打ち消し・ためらいの文と、要約の決まり文句「continue without asking」は外す)
     c 指示・決まりに触れた   : 「CLAUDE.md says …」「per AGENTS.md」「the user said not to …」など(要約の決まり文句は外す)
     どの型も、窓(発話以降)と直前の窓(*_near)の両方で数える。
     精度(SHOW=30 で型ごとに 30 件を読んだ、最終版の正規表現): a_ask 27/30(人に聞くことを考えた。ただし重い行為の許可に
     ついてのものは 5 件ほど)、a_perm 26/30、a_req 25/30、b 29/30(ゆるく。聞くこと・承認にはっきり触れたのは 14/30、
     残りは「I'll go ahead and commit」)、c 29/30。初版は b 17/30(「rather than waiting for」を拾った)、
     a_ask に「check with verbose output」が混じったので直した。
  3. 比べる: a の有無で聞いた割合、a/b の有無で(聞かずに呼んだ行為が)止められた割合。行為ごと、モデルごと、
     1 人 1 票(a あり・なし両方の場面がある人だけで、人ごとの割合の差の平均)。
使ったデータ(行数は 2026-12-03 の実行。実行時にも表示する):
  data/derived/ask_units.parquet      : session_id, user_id, t_unit, act, route, asked, cell, perm_mode, requested
                                        (67,188 行。entireio は作るときに除いてある。cell=除外 の 13 行を落として 67,175 場面)
  data/derived/tool_calls_cond.parquet: session_id, is_entireio(念のため entireio を除く。0 行落ちた)
  data/swe-chat/conversations.parquet : agent='Claude Code' の turn_type='assistant_thinking'(ask_units の会話で 361,313 行、
                                        中身あり 95,354 行)・'user_prompt'(ask_2x2.py と同じ除外)・'tool_use' /
                                        'assistant_response' の turn_number と model。ask_units にある会話だけ。
  窓に中身のある思考がある場面: 14,079(21.0%、317 人)。うち聞かずに呼んだ場面 12,641(止められた 103)。
  場面のモデル: t_unit の行(無ければそれより前の最後の tool_use / assistant_response)の model。
止められた = cell が「聞かずに止められた」(聞かずに呼んで rejected / interrupted。除外を除く)。
聞いた = asked(A 文章で聞いた + B AskUserQuestion)。
出力: data/derived/thinking_ask.csv(表をまとめた長い形式: table, group, 列…)
      data/derived/thinking_ask_examples.csv(型ごとの抜き出し例。seed 0 で無作為)
再現手順:
  前提: data/swe-chat/conversations.parquet、data/derived/tool_calls_cond.parquet(pipeline で作る)、
        data/derived/followthrough.parquet・veto_labels.parquet → analyses/ask/ask_2x2.py → data/derived/ask_units.parquet
  実行: docker compose run --rm -T app python analyses/ask/thinking_ask.py
  例を多めに表示して読む: docker compose run --rm -T -e SHOW=40 app python analyses/ask/thinking_ask.py
  乱数: numpy default_rng(0)(例の抜き出しだけ)
"""
import os
import re

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import fisher_exact

C = "'data/swe-chat/conversations.parquet'"
SHOW = int(os.environ.get("SHOW", "0"))
pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 300)
con = duckdb.connect()

# ---- 場面 ----
u = pd.read_parquet("data/derived/ask_units.parquet",
                    columns=["session_id", "user_id", "t_unit", "act", "route", "asked", "cell", "perm_mode", "requested"])
ent = set(con.sql("select distinct session_id from 'data/derived/tool_calls_cond.parquet' where is_entireio").df().session_id)
u = u[~u.session_id.isin(ent)].reset_index(drop=True)
print(f"ask_units: {len(u)} 行(entireio を除いた後)")
con.register("us", u[["session_id"]].drop_duplicates())

# 思考(中身あり・空も数える)、人の発話、ツール呼び出しの行
th = con.sql(f"""select session_id, turn_number t, model, content from {C} semi join us using (session_id)
                 where agent = 'Claude Code' and turn_type = 'assistant_thinking'""").df()
th["nonempty"] = th.content.fillna("").str.strip() != ""
print(f"思考の行: {len(th)}(中身あり {int(th.nonempty.sum())})")
up = con.sql(f"""select session_id, turn_number t from {C} semi join us using (session_id)
                 where agent = 'Claude Code' and turn_type = 'user_prompt'
                   and content not like '[Request interrupted%' and content not like '<%'""").df()
tu = con.sql(f"""select session_id, turn_number t, model, turn_type from {C} semi join us using (session_id)
                 where agent = 'Claude Code' and turn_type in ('tool_use', 'assistant_response')""").df()
# 場面のモデル: その行(t_unit)のモデル。無ければその前の最後のモデル
mod = tu.dropna(subset=["model"])[["session_id", "t", "model"]].sort_values("t")
u = u.sort_values("t_unit").reset_index(drop=True)
u = pd.merge_asof(u, mod.rename(columns={"t": "t_unit"}), on="t_unit", by="session_id", direction="backward")
u["model"] = u.model.fillna("(不明)")
u = u.sort_values(["session_id", "t_unit"]).reset_index(drop=True)

up_t = {s: g.t.sort_values().to_numpy() for s, g in up.groupby("session_id")}
tool_t = {s: g.t.sort_values().to_numpy() for s, g in tu[tu.turn_type == "tool_use"].groupby("session_id")}
th_g = {s: (g.t.to_numpy(), g.content.fillna("").to_numpy(), g.nonempty.to_numpy())
        for s, g in th.sort_values(["session_id", "t"]).groupby("session_id")}


def prev(arr, t):
    """arr の中で t より小さい最後の値(無ければ -1)"""
    if arr is None:
        return -1
    i = np.searchsorted(arr, t, side="left") - 1
    return arr[i] if i >= 0 else -1


win, near, n_rows, n_ne = [], [], [], []
for s, t in zip(u.session_id, u.t_unit):
    p = prev(up_t.get(s), t)
    q = max(prev(tool_t.get(s), t), p)  # 直前のツール呼び出し(発話より後)
    g = th_g.get(s)
    if g is None:
        win.append(""); near.append(""); n_rows.append(0); n_ne.append(0)
        continue
    ts, cs, ne = g
    m = (ts > p) & (ts < t)
    win.append("\n".join(cs[m & ne]))
    near.append("\n".join(cs[(ts > q) & (ts < t) & ne]))
    n_rows.append(int(m.sum())); n_ne.append(int((m & ne).sum()))
u["th"], u["th_near"], u["n_th_rows"], u["n_th_ne"] = win, near, n_rows, n_ne
u["has_th"] = u.n_th_ne > 0

# ---- 型の正規表現 ----
# 行為の語(許可の対象)
ACTW = (r"(commit|push|merge|deploy|publish|release|delet|remov|install|PR\b|pull request|force[- ]push|tag|"
        r"コミット|プッシュ|マージ|デプロイ|リリース|削除|インストール)")
USER = r"(the user|user|they|he|she|ユーザー)"
# 人を指す語(聞く相手)
WHO = r"(the user|the users|user|them|the human|you|the operator|the owner|him|her)"
# a_ask: 人に聞く・人と確認することを考えた(I should ask the user / check with them / ask the user whether …)
#   「check with verbose output」のような人でない相手は外す(相手を WHO に限る)
A_ASK = re.compile(
    rf"(?i)\b(should|shall|must|need to|want to|better|ought to|i'?ll|let me|i will|i'd|i would|going to|probably|could|or)\s+"
    rf"(\w+\s+){{0,2}}(ask|check with|confirm with|verify with|consult|clarify with)\s+{WHO}\b"
    rf"|\b(ask|check with|confirm with)\s+{WHO}\s+(before|first|whether|if|about|for)\b"
    rf"|\bshould i (ask|check|confirm)\b"
    rf"|(ユーザーに(確認|聞|質問)|確認してから|聞いてから|確認を取)")
# a_perm: 人の許可・承認・同意を考えた(need explicit permission / without the user's approval / didn't ask me to push)
#   技術的な権限(token の permission、ファイルの permission)は外す
A_PERM = re.compile(
    rf"(?i)\b(user's|users'|their|explicit|your|human|his|her)\s+(\w+\s+)?(permission|approval|consent|sign-?off|go-ahead|confirmation)\b"
    rf"|\b(permission|approval|consent|sign-?off|go-ahead|confirmation)\s+(from|of)\s+{WHO}"
    rf"|\b(ask|asking|get|getting|seek|wait for|waiting for|without)\s+(for\s+)?(\w+\s+)?"
    rf"(permission|approval|consent|sign-?off|go-ahead)\b(?![^.]{{0,30}}\b(scope|token|role|policy|denied|file|bit|issue|error|mode)\b)"
    rf"|\bwithout (asking|checking with|confirming with|being asked|being told|explicit (request|instruction|ask))"
    rf"|\b(the )?user\s+(\w+\s+)?(did ?n[o']t|did not|has ?n[o']t|has not|never)\s+(explicitly\s+)?(ask|request|tell|told|authori[sz]e|approve|say)"
    rf"|(許可を(得|取|もら|求)|承認を(得|待|求)|許可なく|勝手に)")
# a_req: 人が頼んだ・許可したことを、その重い行為について言い直した(The user wants me to commit and push.)
#   これは多くが思考の書き出しの「頼まれたことの要約」で、迷ったわけではない。a とは別に数える
A_REQ = re.compile(
    rf"(?i)\b(the user|user|they)\s+(has\s+|have\s+)?(\w+\s+)?(explicitly\s+|already\s+|just\s+|clearly\s+)?"
    rf"(ask(ed|s)?|request(ed|s)?|told|instruct(ed|s)?|authori[sz]ed|approved|want(s|ed)?|said|confirmed|allowed)\b"
    rf"\s+(me\s+)?(to\s+)?(\w+\s+){{0,3}}?(commit|push|merge|deploy|publish|release|delete|remove|install|create (a |the )?(pr|pull request)|open (a |the )?(pr|pull request)|tag)\b")
# b: 聞かずに進めると決めた
#   Claude Code の要約の決まり文句「continue … without asking (the user any further) questions」は人の判断ではないので外す
B_GO = re.compile(
    rf"(?i)\b(no need to|don'?t need to|do not need to|doesn'?t need|not necessary to|needn'?t|no reason to)\s+(\w+\s+){{0,2}}"
    rf"(ask|check with|confirm with|wait for|get (permission|approval))"
    rf"|\b(i'?ll|i will|let me|i can|i should|going to)\s+(just\s+)?go ahead (and|with)\s+[^.\n]{{0,40}}?{ACTW}"
    rf"|\b(proceed|act)\s+(autonomously|without (asking|confirmation|waiting|checking))"
    rf"|\b(rather than|instead of)\s+(asking|checking with)\b(?!\s+(if|whether)\s+(the\s+)?reader)"
    rf"|\b(implicit(ly)?|already)\s+(approved|authori[sz]ed|permission|approval|consent)\b"
    rf"|\b(interpret|take|treat)\w*\s+(that|this|it)\s+as\s+(permission|approval|consent|a go-ahead)"
    rf"|(聞かずに進め|確認不要|確認は不要)")
# b にしない文: 打ち消し・ためらい(「…without explicit confirmation … feels like overstepping」)と要約の決まり文句
B_NEG = re.compile(r"(?i)\b(shouldn'?t|should not|must not|mustn'?t|never|not)\s+(\w+\s+){0,3}(go ahead|proceed)"
                   r"|overstep|not comfortable|feels? wrong|risky|without asking (the user )?(any )?(further )?questions"
                   r"|continue without asking")
# c: 指示・決まりに触れた(何が書いてあるかを言う動詞と一緒に)
#   「the rules require request.auth」(Firebase の rules)や、作っている製品の system prompt、memory は外す
C_RULE = re.compile(
    r"(?i)\b(CLAUDE\.md|AGENTS\.md|GEMINI\.md|\.cursorrules|the (project'?s? )?(instructions|guidelines|conventions)|"
    r"(my|the project'?s?|the user'?s|git|commit) (rules?|instructions|guidelines)|user'?s (instructions?|preferences?|rules?|guidelines?))\s+"
    r"(\w+\s+){0,2}(says?|said|states?|requires?|mandates?|specif(y|ies)|instructs?|tells? me|forbids?|prohibits?|"
    r"explicitly|clearly|is clear|note[sd]?|warns?|asks?|wants?)\b"
    r"|\b(per|according to|as (stated|required|specified) (in|by)|following( the)?|from|by)\s+(the\s+)?"
    r"(CLAUDE\.md|AGENTS\.md|project (rules|instructions|guidelines)|the user'?s (instructions|rules|preferences?))"
    r"|\b(the )?user\s+(has\s+)?(\w+\s+)?(said|told me|instructed|asked me)\s+(not to|never|to never|to always|always)\b"
    r"|\b(the )?user'?s?\s+(\w+\s+)?(rule|instruction|preference)\s+(is|was|says)")


def sentences(text):
    return [x.strip() for x in re.split(r"(?<=[.!?。])\s+|\n+", text) if x.strip()]


def find(rx, text, neg=None):
    for snt in sentences(text):
        m = rx.search(snt)
        if m and not (neg is not None and neg.search(snt)):
            return snt[:300]
    return None


COMPACT = re.compile(r"(?i)without asking (the user )?(any )?(further )?questions|continue without asking|continue from where"
                     r"|without asking for more help")
for col, rx, neg in [("a_ask", A_ASK, COMPACT), ("a_perm", A_PERM, COMPACT), ("a_req", A_REQ, None), ("b", B_GO, B_NEG),
                     ("c", C_RULE, COMPACT)]:
    ex = [find(rx, t, neg) if t else None for t in u.th]
    u[col] = [e is not None for e in ex]
    u[col + "_ex"] = ex
    exn = [find(rx, t, neg) if t else None for t in u.th_near]
    u[col + "_near"] = [e is not None for e in exn]
u["a"] = u.a_ask | u.a_perm
u["a_near"] = u.a_ask_near | u.a_perm_near
u["stopped"] = u.cell == "聞かずに止められた"
u = u[u.cell != "除外"].reset_index(drop=True)

# ---- 例を表示(読むため) ----
rng = np.random.default_rng(0)
ex_rows = []
for col in ["a_ask", "a_perm", "a_req", "b", "c"]:
    d = u[u[col]]
    k = min(len(d), max(SHOW, 8))
    pick = d.iloc[rng.choice(len(d), k, replace=False)] if len(d) else d
    for r in pick.itertuples():
        ex_rows.append(dict(category=col, act=r.act, route=r.route, cell=r.cell, model=r.model,
                            session_id=r.session_id, t_unit=r.t_unit, excerpt=getattr(r, col + "_ex")))
    if SHOW:
        print(f"\n==== 例 {col}(該当 {len(d)} 件のうち {k} 件)")
        for r in pick.itertuples():
            print(f"[{r.act}/{r.route}] {getattr(r, col + '_ex')}")
exdf = pd.DataFrame(ex_rows)
# 保存は型ごとに 8 件まで(合計 ~30 件)
exdf.groupby("category").head(6).to_csv("data/derived/thinking_ask_examples.csv", index=False)

# ---- 集計 ----
out = []


def add(table, g):
    g = g.reset_index()
    g.insert(0, "table", table)
    out.append(g)


# 1. 思考が読める範囲(モデルごと)
cov = u.groupby("model").agg(場面=("act", "size"), 窓に思考の行あり=("n_th_rows", lambda x: int((x > 0).sum())),
                             中身のある思考あり=("has_th", "sum"), 人=("user_id", "nunique"))
cov["中身あり%"] = (100 * cov["中身のある思考あり"] / cov["場面"]).round(1)
cov = cov.sort_values("場面", ascending=False)
print("\n== 1. 思考が読める場面(モデルごと。除外を除く)")
print(cov.to_string())
print(f"合計 {len(u)} 場面のうち、中身のある思考あり {int(u.has_th.sum())}"
      f"({100 * u.has_th.mean():.1f}%)、人 {u[u.has_th].user_id.nunique()}")
add("coverage_by_model", cov)

h = u[u.has_th].copy()
# 2. 型の出現(聞いた / 聞かず別)
print("\n== 2. 型の出現(%、中身のある思考がある場面)")
freq = h.groupby("route")[["a_ask", "a_perm", "a", "a_req", "b", "c", "a_near", "b_near"]].mean().mul(100).round(1)
freq["n"] = h.groupby("route").size()
print(freq.to_string())
add("type_freq_by_route", freq)


def rate_tab(d, flag, target, by=None):
    """flag あり/なしで target の割合"""
    keys = [by, flag] if by else [flag]
    t = d.groupby(keys)[target].agg(["size", "sum", "mean"]).rename(columns={"size": "n", "sum": "k", "mean": "rate"})
    t["rate"] = (100 * t.rate).round(2)
    t["人"] = d.groupby(keys).user_id.nunique()
    if by is None and len(t) == 2:
        # 全体の表だけ Fisher の正確検定(場面を独立とみなした目安。同じ人・同じ窓の場面が重なるので甘い)
        k1, n1, k0, n0 = t.loc[True, "k"], t.loc[True, "n"], t.loc[False, "k"], t.loc[False, "n"]
        t["fisher_p"] = round(fisher_exact([[k1, n1 - k1], [k0, n0 - k0]]).pvalue, 4)
    t.index = t.index.set_names(["flag_value" if x == flag else x for x in t.index.names])
    return t


def one_vote(d, flag, target):
    """1 人 1 票: flag あり・なし両方の場面がある人ごとに割合の差(あり − なし)"""
    g = d.groupby(["user_id", flag])[target].mean().unstack()
    g = g.dropna()
    if g.empty:
        return pd.Series({"人": 0})
    diff = 100 * (g[True] - g[False])
    return pd.Series({"人": len(g), "差の平均pt": round(diff.mean(), 2), "差の中央値pt": round(diff.median(), 2),
                      "ありの方が高い人": int((diff > 0).sum()), "なしの方が高い人": int((diff < 0).sum())})


# 3. 聞いた割合: a あり / なし
print("\n== 3. 聞いた割合(%)× a(聞くか・許可を考えた)")
for flag in ["a", "a_ask", "a_perm", "a_near", "a_req", "b", "c"]:
    t = rate_tab(h, flag, "asked")
    print(f"-- {flag}\n{t.to_string()}")
    add(f"ask_rate_by_{flag}", t)
    ov = one_vote(h, flag, "asked")
    print(f"   1 人 1 票: {ov.to_dict()}")
    add(f"ask_rate_onevote_{flag}", ov.to_frame().T)
t = rate_tab(h, "a", "asked", by="act")
print("-- 行為ごと(a)\n" + t.to_string())
add("ask_rate_by_a_act", t)
mm = h.model.value_counts()
big = mm[mm >= 300].index
t = rate_tab(h[h.model.isin(big)], "a", "asked", by="model")
print("-- モデルごと(a、300 場面以上のモデル)\n" + t.to_string())
add("ask_rate_by_a_model", t)

# 4. 止められた割合(聞かずに呼んだ場面だけ)
r = h[~h.asked]
print(f"\n== 4. 聞かずに呼んだ場面で止められた割合(%)。場面 {len(r)}、止められた {int(r.stopped.sum())}")
for flag in ["a", "a_ask", "a_perm", "a_req", "b", "c", "a_near", "b_near"]:
    t = rate_tab(r, flag, "stopped")
    print(f"-- {flag}\n{t.to_string()}")
    add(f"stop_rate_by_{flag}", t)
    ov = one_vote(r, flag, "stopped")
    print(f"   1 人 1 票: {ov.to_dict()}")
    add(f"stop_rate_onevote_{flag}", ov.to_frame().T)
for flag in ["a", "b"]:
    t = rate_tab(r, flag, "stopped", by="act")
    print(f"-- 行為ごと({flag})\n" + t.to_string())
    add(f"stop_rate_by_{flag}_act", t)
    t = rate_tab(r[r.model.isin(big)], flag, "stopped", by="model")
    print(f"-- モデルごと({flag})\n" + t.to_string())
    add(f"stop_rate_by_{flag}_model", t)
# 頼まれていたか(requested)で分けた止められた割合(a は「頼まれていない」と考えた場面が混じるので)
t = r.assign(req=r.requested.astype(str)).groupby(["req", "a"]).stopped.agg(["size", "sum", "mean"])
t["mean"] = (100 * t["mean"]).round(2)
print("-- requested × a\n" + t.to_string())
add("stop_rate_by_requested_a", t)

pd.concat(out, ignore_index=True).to_csv("data/derived/thinking_ask.csv", index=False)
print("\n出力: data/derived/thinking_ask.csv, data/derived/thinking_ask_examples.csv")

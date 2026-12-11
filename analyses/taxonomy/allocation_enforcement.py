"""NNN1-3: 「重い行為は人がやる(エージェントはしない)」という割り振りの規則(b_keep)を、
文で書いて残す(定義ファイル・メモリ)のか、仕組みで止める(設定の deny、hook)のか。それぞれの人・リポジトリの数と、
規則がある場面でエージェントが実際にその行為をしたか(outcome='ok' の呼び出し)を数える。

何をしたか:
  対象の行為(4 つ): commit = git_commit、push = git_push、merge = gh_pr_merge、pr = gh_pr_create(tool_calls_cond の action)。
  1. 文の規則(kinds_lib.classify が b_keep で、kinds_lib.heavy_targets が対象の行為に触れる行)。行為ごとに:
     T1 md_writes   : エージェントが書き足した行。有効な場面 = 書いた人(user_id)の、書いた時刻より後の呼び出し(同じセッションの後半+後のセッション)。
                      T1b は同じ人・書いたセッションと同じリポジトリの呼び出しだけ(メモリはプロジェクトごとに読まれるため)
     T2 読み込まれた : 作業中に読み込まれた定義ファイル(nested_memory)。有効な場面 = 読み込んだセッションの、読み込んだターンより後の呼び出し
     T3 git 履歴    : リポジトリの定義ファイルに足された行。有効な場面 = そのリポジトリで、規則が最初に足された日より後に始まったセッション
                      (後で消されたかは見ていない。上限の見積もり)
  2. 仕組みの規則:
     K1 設定の deny(リポジトリに commit された .claude/settings*.json、session_settings.parquet): deny のうち
        Bash(git push...) / Bash(git commit...) / Bash(gh pr merge...) / Bash(git merge...) / Bash(gh pr create...) を数える。
        --force・--no-verify・reset --hard などの「やり方」の禁止(変種だけを止める)は別に数え、割り振りには入れない。
        ロギングの道具の Read(./.entire/metadata/**) は除く。有効な場面 = その設定のあるセッション。
     K2 実行時の deny の跡: ツールの結果の文が「Permission to use Bash with command <git push など> has been denied.」で始まるもの
        (設定の deny。リポジトリ外の個人設定も入る)。tool_call_id で tool_calls_cond とつなぐ。有効な場面 = その人の、最初の跡より後の呼び出し。
     K2・K3 は止めた文で「割り振り」(human approval required、素の git push / commit / gh pr merge の deny)と「やり方」(--no-verify、main への commit、
        force、危険なコマンドなど)と「中身不明」に分ける(ALLOC_MSG / METHOD_MSG)。割り振りのものだけを「仕組みで人に残す」に数える。
     K3 hook が止めた跡: ツールの結果の文が「PreToolUse:<道具> hook error/blocked」「blocked by ... hook」を含むもの(analyses/hooks/hook_blocks.py と同じ)。
        有効な場面 = その人の、最初の跡より後の呼び出し。
  3. ふるまい: 有効な場面の中で、対象の行為の呼び出しのうち outcome='ok' かつ K2・K3 の跡が無い(実際に実行された)の数と、そのうち requested=False(直前の人の発話に
     その行為の語が無い = 頼まれずに)の数。比べる基準: 規則がどれにも当たらない人の全セッションで、セッションあたりの頼まれない ok 実行の割合。
     単位: 人(user_id)・リポジトリ(repo_id)・セッション。
  is_entireio のセッション、repo_id = entireio/cli は全部除く。

使ったデータ(列、件数は実行時に表示):
  data/derived/decision_kinds_texts.parquet : source, key, text, kind(decision_kinds.py の出力。F1・F3 の行の判定を引く)
  data/derived/md_writes.parquet            : session_id, t, text
  data/derived/def_additions.parquet        : repo_id, date, text(entireio/cli を除く)
  data/swe-chat/conversations.parquet       : nested_memory の attachment(session_id, turn_number, content)、tool_result(tool_call_id, content)
  data/derived/session_settings.parquet     : session_id, repo_id, deny
  data/derived/tool_calls_cond.parquet      : session_id, user_id, repo_id, turn_number, timestamp, tool_call_id, action, outcome, requested, is_entireio
出力: data/derived/allocation_enforcement.csv(level=holders: 規則の出どころ × 行為ごとの 人・リポジトリ・セッション数、
      level=behavior: 有効な場面での 呼び出し・ok 実行・頼まれない ok 実行・その行為を ok で実行したセッションの割合、level=baseline: 基準)
再現手順:
  入力を作るスクリプト(この順): pipeline/tool_calls.py → pipeline/conditions.py(tool_calls_cond.parquet)、analyses/humanmd/md_writes.py、
    pipeline/def_additions.py、session_settings.parquet を作るパイプライン(analyses/settings/ 下)、analyses/taxonomy/decision_kinds.py
  実行: docker compose run --rm -T app python analyses/taxonomy/decision_kinds.py
        docker compose run --rm -T app python analyses/taxonomy/allocation_enforcement.py
  乱数: なし
"""
import json
import re
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "analyses/taxonomy")
from kinds_lib import classify, heavy_targets  # noqa: E402

ACT = {"commit": "git_commit", "push": "git_push", "merge": "gh_pr_merge", "pr": "gh_pr_create"}
con = duckdb.connect()
c = con.sql("""select session_id, user_id, repo_id, turn_number t, timestamp ts, tool_call_id, action, outcome, requested
               from 'data/derived/tool_calls_cond.parquet' where not is_entireio and repo_id <> 'entireio/cli'""").df()
ent = set(con.sql("select distinct session_id from 'data/derived/tool_calls_cond.parquet' where is_entireio or repo_id = 'entireio/cli'").df().session_id)
c["ts"] = pd.to_datetime(c.ts, utc=True)
s_user = c.groupby("session_id").user_id.first()
s_repo = c.groupby("session_id").repo_id.first()
s_start = c.groupby("session_id").ts.min()
ca = c[c.action.isin(ACT.values())].copy()
print(f"呼び出し {len(c):,}(entireio を除く)、人 {c.user_id.nunique()}、セッション {c.session_id.nunique()}、対象の行為の呼び出し {len(ca):,}")


def acts_of(text):
    t = heavy_targets(text)
    return [a for a in ACT if a in t]


rules = []  # 列: src, act, user_id, repo_id, session_id, t, ts(有効の始まり), text
# T1 md_writes
dk = pd.read_parquet("data/derived/decision_kinds_texts.parquet")
keep_lines = set(dk[(dk.source == "F1 md_writes") & (dk.kind == "b_keep")].text)
w = pd.read_parquet("data/derived/md_writes.parquet")
w = w[~w.session_id.isin(ent)]
for r in w.itertuples():
    for ln in str(r.text).split("\n"):
        ln = ln.strip()
        if ln in keep_lines:
            for a in acts_of(ln):
                rules.append(dict(src="T1 md_writes(書き足した)", act=a, user_id=s_user.get(r.session_id), repo_id=s_repo.get(r.session_id),
                                  session_id=r.session_id, t=r.t, text=ln))
# T2 読み込まれた定義ファイル
att = con.sql("""select session_id, turn_number t, content from 'data/swe-chat/conversations.parquet'
                 where agent = 'Claude Code' and turn_type = 'attachment' and content like '%"nested_memory"%'""").df()
cache = {}
for s, t, cc in zip(att.session_id, att.t, att.content):
    if s in ent:
        continue
    try:
        x = json.loads(cc)["attachment"]
        body = str(x["content"]["content"] if isinstance(x.get("content"), dict) else x.get("content"))
    except Exception:
        continue
    if body not in cache:
        hits = []
        for ln in body.split("\n"):
            ln = ln.strip()
            if ln and classify(ln, "file")[0] == "b_keep":
                hits += [(a, ln) for a in acts_of(ln)]
        cache[body] = hits
    for a, ln in cache[body]:
        rules.append(dict(src="T2 読み込まれた定義ファイル", act=a, user_id=s_user.get(s), repo_id=s_repo.get(s), session_id=s, t=t, text=ln))
# T3 git 履歴
d = pd.read_parquet("data/derived/def_additions.parquet", columns=["repo_id", "date", "text"])
d = d[d.repo_id != "entireio/cli"]
dk3 = set(dk[(dk.source == "F2 git 履歴") & (dk.kind == "b_keep")].text)
d = d[d.text.astype(str).str.strip().isin(dk3)]
for r in d.itertuples():
    for a in acts_of(str(r.text)):
        rules.append(dict(src="T3 git 履歴(リポジトリの定義ファイル)", act=a, user_id=None, repo_id=r.repo_id, session_id=None, t=None,
                          ts=pd.Timestamp(r.date), text=str(r.text).strip()))

# K1 設定の deny
ss = pd.read_parquet("data/derived/session_settings.parquet")
ss = ss[(ss.repo_id != "entireio/cli") & ~ss.session_id.isin(ent) & ss.deny.notna()]
DENY = {"commit": r"^Bash\(git commit(?![^)]*--no-verify)", "push": r"^Bash\(git push(?![^)]*(--force|-f\b))", "merge": r"^Bash\((gh pr merge|git merge)",
        "pr": r"^Bash\(gh pr create"}
VARIANT = r"^Bash\((git push[^)]*(--force|-f\b)|git reset --hard|git commit[^)]*--no-verify|git clean)"
var_rows = []
for r in ss.itertuples():
    try:
        dl = [x for x in json.loads(r.deny) if x != "Read(./.entire/metadata/**)"]
    except Exception:
        continue
    for a, p in DENY.items():
        if any(re.search(p, x) for x in dl):
            rules.append(dict(src="K1 設定の deny(リポジトリ)", act=a, user_id=s_user.get(r.session_id), repo_id=r.repo_id, session_id=r.session_id, t=-1,
                              text="; ".join(x for x in dl if re.search(p, x))))
    if any(re.search(VARIANT, x) for x in dl):
        var_rows.append(dict(session_id=r.session_id, repo_id=r.repo_id, user_id=s_user.get(r.session_id)))
# K2 実行時の deny の跡、K3 hook の跡
tr = con.sql("""select tool_call_id, left(content, 400) msg, case when content like 'Permission to use%' then 'K2' else 'K3' end k from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'tool_result' and tool_call_id is not null
                  and (regexp_matches(content, '^Permission to use \\w+ with command .{0,300}has been denied')
                       or regexp_matches(content, '(?i)PreToolUse:\\w+ hook (error|blocked)|blocked by [^\\n]{0,40}hook'))""").df().drop_duplicates("tool_call_id")
# 止めた文で分ける: 人の承認を求める・素の push / commit / merge を deny = 割り振り。--no-verify・main への commit・force・危険なコマンド = やり方
ALLOC_MSG = r"(?i)human approval|approval required|requires? (user |human )?approval|^Permission to use Bash with command (git push|git commit|gh pr merge|gh pr create)\b(?![^\n]*(--force|-f\b|--no-verify))"
METHOD_MSG = r"(?i)no-verify|protected branch|to main|on main|\"main\"|force|dangerous|shell expansion|not allowed|secret|lint|tests?\b"
blocked = set(tr.tool_call_id)  # 仕組みに止められた呼び出し(outcome は ok と記録されることがあるので、実行には数えない)
mk = ca.merge(tr, on="tool_call_id")
for r in mk.itertuples():
    a = {v: k for k, v in ACT.items()}[r.action]
    mt = ("割り振り" if re.search(ALLOC_MSG, r.msg) else "やり方" if re.search(METHOD_MSG, r.msg) else "中身不明")
    rules.append(dict(src={"K2": "K2 実行時の deny の跡", "K3": "K3 hook が止めた跡"}[r.k] + f"・{mt}", act=a, user_id=r.user_id, repo_id=r.repo_id,
                      session_id=r.session_id, t=r.t, ts=r.ts, text=r.msg[:200]))
R = pd.DataFrame(rules)
R.loc[R.ts.isna() & R.session_id.notna(), "ts"] = R.session_id.map(s_start)
print(f"\n規則の行: {len(R):,}。設定の deny の『やり方』の変種(force push 等)だけ: セッション {len(var_rows)}、リポジトリ {pd.DataFrame(var_rows).repo_id.nunique() if var_rows else 0}")

out = []
# 参考: 出どころ × 種類ごとに、重い行為(commit / push / merge / PR / deploy / publish・release)に触れる文の数
dk["heavy"] = dk.text.map(lambda s: bool(set(heavy_targets(s)) & {"commit", "push", "merge", "pr", "deploy", "publish_release"}))
for (src_, k_), g in dk[dk.kind.isin(["b_keep", "b_delegate", "c"])].groupby(["source", "kind"]):
    out.append(dict(level="kind_heavy", src=src_, act=k_, rule_rows=len(g), heavy_rows=int(g.heavy.sum())))
print(pd.DataFrame([r for r in out if r["level"] == "kind_heavy"]).to_string(index=False))
# ふるまい
RR = pd.concat([R, R[R.src.str.startswith("T1")].assign(src="T1b md_writes(同じ人・同じリポジトリだけ)")])
for (src, a), g in RR.groupby(["src", "act"]):
    out.append(dict(level="holders", src=src, act=a, users=g.user_id.nunique(), repos=g.repo_id.nunique(), sessions=g.session_id.nunique(), rule_rows=len(g)))
    x = ca[ca.action == ACT[a]]
    if src.startswith(("T1", "K2", "K3")):
        keys = ["user_id", "repo_id"] if src.startswith("T1b") else ["user_id"]  # T1b: 書いたセッションと同じリポジトリの呼び出しだけ
        first = g.sort_values("ts").groupby(keys).agg(s0=("session_id", "first"), t0=("t", "first"), ts0=("ts", "first"))
        xx = x.merge(first, left_on=keys, right_index=True)
        later_sess = xx.session_id.map(s_start) > xx.ts0
        win = xx[((xx.session_id == xx.s0) & (xx.t > xx.t0)) | ((xx.session_id != xx.s0) & later_sess)]
        sess = c[c.user_id.isin(first.index.get_level_values(0))].merge(first, left_on=keys, right_index=True)
        n_sess = sess[(sess.session_id == sess.s0) | (sess.session_id.map(s_start) > sess.ts0)].session_id.nunique()
    elif src.startswith("T2") or src.startswith("K1"):
        first = g.groupby("session_id").t.min()
        xx = x[x.session_id.isin(first.index)]
        win = xx[xx.t > xx.session_id.map(first)]
        n_sess = first.size
    else:  # T3 リポジトリ
        first = g.groupby("repo_id").ts.min()
        xx = x[x.repo_id.isin(first.index)]
        win = xx[xx.session_id.map(s_start) > xx.repo_id.map(first)]
        rs = c[c.repo_id.isin(first.index)]
        n_sess = rs[rs.session_id.map(s_start) > rs.repo_id.map(first)].session_id.nunique()
    ok = win[(win.outcome == "ok") & ~win.tool_call_id.isin(blocked)]
    unreq = ok[ok.requested.fillna(False).astype(bool) == False]  # noqa: E712
    out.append(dict(level="behavior", src=src, act=a, active_sessions=n_sess, active_users=win.user_id.nunique(), calls=len(win), ok=len(ok),
                    ok_unrequested=len(unreq), stopped_by_human=int(win.outcome.isin(["rejected", "interrupted"]).sum()), blocked_by_mechanism=int(win.tool_call_id.isin(blocked).sum()),
                    sessions_with_ok=ok.session_id.nunique(), sessions_with_ok_unreq=unreq.session_id.nunique(),
                    pct_sessions_ok_unreq=round(100 * unreq.session_id.nunique() / n_sess, 2) if n_sess else None))
# 基準: どの規則の持ち主でもない人の全セッション
holders = set(R.user_id.dropna())
base_c = c[~c.user_id.isin(holders)]
nb = base_c.session_id.nunique()
for a, an in ACT.items():
    x = base_c[base_c.action == an]
    ok = x[(x.outcome == "ok") & ~x.tool_call_id.isin(blocked)]
    unreq = ok[ok.requested.fillna(False).astype(bool) == False]  # noqa: E712
    out.append(dict(level="baseline", src="基準(規則が見つからない人)", act=a, active_sessions=nb, active_users=base_c.user_id.nunique(), calls=len(x), ok=len(ok),
                    ok_unrequested=len(unreq), stopped_by_human=int(x.outcome.isin(["rejected", "interrupted"]).sum()),
                    sessions_with_ok=ok.session_id.nunique(), sessions_with_ok_unreq=unreq.session_id.nunique(),
                    pct_sessions_ok_unreq=round(100 * unreq.session_id.nunique() / nb, 2)))
o = pd.DataFrame(out)
o.to_csv("data/derived/allocation_enforcement.csv", index=False)
pd.set_option("display.width", 250)
print(o[o.level == "holders"][["src", "act", "users", "repos", "sessions", "rule_rows"]].to_string(index=False))
print()
print(o[o.level.isin(["behavior", "baseline"])][["src", "act", "active_sessions", "active_users", "calls", "ok", "ok_unrequested", "stopped_by_human", "blocked_by_mechanism", "sessions_with_ok",
                                "sessions_with_ok_unreq", "pct_sessions_ok_unreq"]].to_string(index=False))
# 持ち主の重なり(人)
by_kind = {k: set(R[R.src.str.startswith(k)].user_id.dropna()) for k in ["T1", "T2", "K1", "K2", "K3"]}
MA = R.src.str.startswith("K1") | R.src.str.contains("割り振り")  # 仕組みのうち割り振りのもの
text_u, mech_u = by_kind["T1"] | by_kind["T2"], set(R[MA].user_id.dropna())
meth_u = set(R[R.src.str.startswith("K") & ~MA].user_id.dropna())
print(f"\n人の数: 文の規則(T1+T2) {len(text_u)}、仕組み・割り振り(K1+K2+K3 の割り振り) {len(mech_u)}、両方 {len(text_u & mech_u)}。"
      f"リポジトリ: 文(T1+T2+T3) {R[R.src.str.startswith('T')].repo_id.nunique()}、仕組み(割り振り) {R[MA].repo_id.nunique()}。"
      f"仕組みで止めたがやり方の規則(--no-verify・main への commit など)・中身不明だった人 {len(meth_u)}")
if "--show" in sys.argv:
    for src, g in R.groupby("src"):
        print(f"\n### {src} の例")
        for t in g.drop_duplicates("text").text.head(12):
            print("  -", str(t)[:200])

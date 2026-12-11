"""QQQ1: 「人がエージェントの変更を理解しようとする要求」(理解要求)を人の発話から拾い、その変更が入った場所・ファイルの種類に結びつける。

何をしたか
  1. 人の発話を集める: conversations.parquet の agent='Claude Code', turn_type='user_prompt' から、差し込み文
     (先頭が < / [Request interrupted / Caveat: など。下の INJ)を除く。entireio/cli リポジトリと、tool_calls_cond で
     is_entireio のセッションを除く。出所 source は
       prompt         普通の発話
       interrupt_next 中断の直後の発話(turn_interrupts の t_next と同じ turn)
       stop_feedback  拒否に添えた文(veto_labels の has_fb=True の feedback。窓は拒否された呼び出しまで)
  2. 理解要求の正規表現 PAT(A1 何を変えた / A2 差分を見せて / A3 変更を説明して / A4 なぜ変えた / A5 自分で確認する)を当てる。
     1000 字を超える発話、エージェント出力の貼り付け(⏺・"Agent:")は対象外。
     NEG(PR 説明・コミットメッセージ・CLAUDE.md への書き出し依頼など)に当たるものは「書き出し依頼」として外す。
     B(explain / how does … work / 説明して / 教えて だけ)は問題そのものへの一般的な質問として数えるだけ。
  3. 編集窓 = 人の発話 2 つの間にエージェントが行った file_edit(Edit/Write/MultiEdit/NotebookEdit。outcome ok と rejected)。
     理解要求の対象 = 自分の直前の編集窓。直前の窓に編集がなければ 3 発話前までさかのぼって最も近い編集窓(lag を記録)。
     stop_feedback は拒否した呼び出しまでの編集(拒否された編集を含む)。
     (a) 変更の理解要求 = A に当たり、対象の編集窓が見つかったもの。
     (b) A に当たるが 3 発話前までに編集がない / B だけ = 変更ではなく問題・挙動への質問。
  4. パスのリポジトリ相対化: 同じリポジトリのコミットの相対パス(file_attr.parquet の path)と末尾一致する最長の接尾辞から根を求め、
     セッションごとの最頻値(なければ同じユーザー×リポジトリの最頻値)を使う。だめなら repo 名のディレクトリの下。
     .claude/worktrees/<x>/ などは剥がす。場所 dir1 = 相対パスの 1 段目、dir2 = 2 段目まで(直下のファイルは (root))。
     種類 = lib/fine_keys.py の file_key。
  5. 率 = 理解要求が来た編集窓のうちその場所/種類を含む数 ÷ その場所/種類を含む編集窓の数。全体・ユーザー別・リポジトリ別。

入力
  data/swe-chat/conversations.parquet  data/derived/tool_calls_cond.parquet(pipeline/tool_calls.py → pipeline/conditions.py)
  data/derived/veto_labels.parquet  data/derived/turn_interrupts.parquet  data/derived/file_attr.parquet(pipeline/file_attr.py)
  (行数は実行時に表示。2026-12-03 の実行: 人の発話 108,162 / セッション 9,595 / ユーザー 482、拒否文 215、編集 226,764)
出力
  data/derived/comprehension_requests.parquet  A または B に当たった発話・拒否文(cat, kind_ab, is_a, lag, files, dir1, dir2, kinds)
  data/derived/comprehension_windows.parquet   編集窓 × ファイル(率の分母。hit = 理解要求が来た窓)
  data/derived/comprehension_areas.csv         level(kind/dir1/dir2) × scope(全体/ユーザー別/リポジトリ別) の windows, hits, rate
  data/derived/comprehension_samples.csv       精度確認用: カテゴリごとに無作為 20 例(seed=0)
再現
  docker compose run --rm -T app python analyses/understanding/comprehension.py
  前提: pipeline/file_attr.py, pipeline/tool_calls.py, pipeline/conditions.py と veto_labels / turn_interrupts を作る既存スクリプト。
  乱数は精度確認用の抜き出し(seed=0)だけ。
結果(2026-12-03): (a) 62 件(33 ユーザー・43 リポジトリ)、編集窓 27,239 のうち 59 窓(0.22%)。
  (a) を全件読んだ精度: A1 9/10, A2 0/1, A3 14/17, A4 16/18, A5 12/16 → 全体 約 51/62(82%)。
  A5 の誤りは「so I can check」が動作確認(サーバー起動など)を指す例。A3 の誤りは書き出し依頼・レビュー指摘の内容の質問。
"""
import re
import sys
from collections import Counter, defaultdict

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from fine_keys import file_key  # noqa: E402

LAG_MAX = 3
INJ = (r"^\s*(<|\[Request interrupted|Caveat:|This session is being continued|# AGENTS\.md|>>>|Planned action JSON"
       r"|Assess the exact|The following is the Codex|The Codex agent has requested|Reviewed Codex session id"
       r"|\[\d+\] |\{|Warning: The maximum|# In app browser|Some conversation entries were omitted)")
CH = (r"(change|changed|chang\w+|do|done|did|modif\w*|edit\w*|add|added|remov\w*|delet\w*|fix\w*|implement\w*|touch\w*|"
      r"updat\w*|writ\w*|wrote|break|broke|refactor\w*|rewr\w+|renam\w+|mov\w+)")
PAT = {
    "A1_何を変えた": (r"\bwhat (did|have) you (just |actually |exactly |really )?" + CH + r"\b"
                  r"|\bwhat (exactly )?(was|has been|got|have you) changed\b|\bwhat (changes|edits) (did|have) you\b"
                  r"|何を(変更|変え|修正|追加|削除|編集|いじ)(した|しました|たの|ました|ったの)"
                  r"|どこを(変更|変え|修正|直|いじ)(した|しました|たの|ったの|りました)"
                  r"|何が変わった(の)?か?を?(教え|説明|見せ|まとめ)|(今回|この|さっき)の?.{0,10}で何が変わった"),
    "A2_差分を見せて": (r"\bshow (me )?(the |your |a )?(git )?(diff|changes|patch)\b(?! ?(view|panel|window|ui|screen|page|mode|in a))"
                   r"|\b(let me|i want to|can i) see the (diff|changes)\b|差分を(見せ|表示して|出して|確認させ)"),
    "A3_変更を説明": (r"\b(explain|summari[sz]e|describe|walk me through|recap) (to me )?(the |your |these |those |all |this |that |what )?"
                 r"(\w+ )?(changes|change|diff|edits|modifications|fix|fixes|refactor)\b"
                 r"|\b(explain|walk me through|tell me) (what|why|how) you (did|do|changed|chang\w*|chose|choose|us\w*|implement\w*|fix\w*|"
                 r"thought|decided|are doing|were doing|were trying|modif\w*|add\w*|remov\w*|wrote|approach\w*|handl\w*)\b"
                 r"|変更(点|内容|箇所)を?(説明|教え|まとめて|要約)|修正(内容|箇所)を?(説明|教え)|何をした(のか|か)を?(説明|教え)"),
    "A4_なぜ変えた": (r"\bwhy (did|would|do|are|were) you (\w+ ){0,2}(change|add|remov|modif|delet|edit|us|mak|made|writ|wrote|creat|put|"
                  r"choos|chose|decid|introduc|replac|touch|renam|mov|hardcod|implement|skip|drop|disabl|comment|switch|revert)\w*\b"
                  r"|(なぜ|なんで|どうして).{0,40}(変更|変え|追加|削除|消し|書き換え|修正)(した|たの|しまし|ました|ている|てる)"),
    "A5_自分で確認": (r"(^|[.!?,;:\n]\s*|\b(wait|ok|okay|hold on|stop|hmm|no)[, ]+)let me (review|read|look at|look over|check|see|inspect|verify|go through) "
                  r"(it|them|this|that|those|the (code|changes|diff|pr|implementation|file|files|edits?)|your|first|before)\b"
                  r"|\bi('ll| will| want to| need to|'d like to| wanna| have to| can) (review|read through|look over|look at|check|inspect|go through|read) "
                  r"(it|them|this|that|the (code|changes|diff|pr|implementation|edits?)|your)\b"
                  r"|\b(review|check|look at|read) (it|them|the (changes|code|diff)) myself\b|\bso (that )?i can (review|read)\b"
                  r"|\buntil i (review|read|approve)|before (you )?(commit|merg|push)\w*.{0,40}(let me|i('ll| will| want| need)|show me)"
                  r"|確認させて|レビューさせて|自分で(確認|見|読|レビュー)|(私|俺|僕|わたし)が(確認|レビュー|見て|チェック)"),
}
NEG = (r"pr description|commit message|changelog|release notes|post a comment|comment to|\bin (the )?(claude|agents|readme)\.md"
       r"|updat\w* .{0,40} with what|書き足|追記|コミットメッセージ|tell me what you (want|need|think|see|understood)")
GEN = r"\bexplain\b|\bhow does .{1,60} work\b|\bwhat does .{1,60} do\b|説明して|教えて"
PAT_C = {k: re.compile(v, re.I) for k, v in PAT.items()}
NEG_C, GEN_C = re.compile(NEG, re.I), re.compile(GEN, re.I)


def classify(text):
    t = str(text or "")
    if len(t) > 1000 or "⏺" in t or re.search(r"(^|\n)\s*(Agent|Assistant|Claude):", t):
        return None, None
    for k, c in PAT_C.items():
        m = c.search(t)
        if m:
            return (("N_書き出し依頼" if NEG_C.search(t) else k), m.start())
    m = GEN_C.search(t)
    return ("B_一般の説明要求", m.start()) if m else (None, None)


con = duckdb.connect()
con.sql("create table ent as select distinct session_id from 'data/derived/tool_calls_cond.parquet' where is_entireio")
P = con.sql(f"""select session_id, user_id, repo_id, turn_number t, content text from 'data/swe-chat/conversations.parquet'
  where agent='Claude Code' and turn_type='user_prompt' and coalesce(repo_id,'')<>'entireio/cli'
    and not regexp_matches(content, '{INJ}') and session_id not in (select session_id from ent)""").df()
print("人の発話:", len(P), "セッション", P.session_id.nunique(), "ユーザー", P.user_id.nunique())
ti = con.sql("select distinct session_id, t_next::bigint t, 1 as i_ from 'data/derived/turn_interrupts.parquet' where t_next is not null").df()
P = P.merge(ti, on=["session_id", "t"], how="left")
P["source"] = P.i_.map(lambda x: "interrupt_next" if x == 1 else "prompt")
P = P.drop(columns="i_").sort_values(["session_id", "t"]).reset_index(drop=True)
P["i"] = P.groupby("session_id").cumcount()
P["t_prev"] = P.groupby("session_id").t.shift(1).fillna(-1).astype(int)

V = con.sql("""select session_id, user_id, repo_id, t, feedback text from 'data/derived/veto_labels.parquet'
  where has_fb and not coalesce(is_entireio, false) and coalesce(repo_id,'')<>'entireio/cli'""").df()
# 拒否を含む編集窓 = 拒否より後の最初の人の発話で閉じる窓
V = pd.merge_asof(V.sort_values("t"), P[["session_id", "t", "i"]].rename(columns={"t": "t_close"}).sort_values("t_close"),
                  left_on="t", right_on="t_close", by="session_id", direction="forward", allow_exact_matches=False)
V["source"] = "stop_feedback"
print("拒否に添えた文(has_fb):", len(V))

E = con.sql("""select session_id, user_id, repo_id, turn_number t, file_path, outcome from 'data/derived/tool_calls_cond.parquet'
  where action='file_edit' and outcome in ('ok','rejected') and file_path is not null and not coalesce(is_entireio,false)
    and coalesce(repo_id,'')<>'entireio/cli'""").df()
print("編集の呼び出し(ok/rejected):", len(E), "うち rejected", int((E.outcome == "rejected").sum()))

# ---- リポジトリ相対パス ----
fa = con.sql("select distinct repo_id, path from 'data/derived/file_attr.parquet' where repo_id in (select distinct repo_id from E)").df()
rset = defaultdict(set)
for r, p in zip(fa.repo_id, fa.path):
    rset[r].add(p)
del fa


def root_of(repo, path):
    parts = path.split("/")
    s = rset.get(repo, ())
    for k in range(1, len(parts)):
        if "/".join(parts[k:]) in s:
            return "/".join(parts[:k])
    return None


sess_root, user_root = {}, {}
for (s, repo), g in E.groupby(["session_id", "repo_id"]):
    c = Counter(r for r in (root_of(repo, p) for p in g.file_path.unique()) if r)
    if c:
        sess_root[s] = c.most_common(1)[0][0]
for (u, repo), g in E.groupby(["user_id", "repo_id"]):
    c = Counter(sess_root[s] for s in g.session_id.unique() if s in sess_root)
    if c:
        user_root[(u, repo)] = c.most_common(1)[0][0]
WT = re.compile(r"^(\.claude/worktrees|\.worktrees|worktrees|\.git/worktrees)/[^/]+/")


def rel_path(s, u, repo, p):
    root = sess_root.get(s) or user_root.get((u, repo))
    if root and p.startswith(root + "/"):
        return WT.sub("", p[len(root) + 1:]), "commit"
    base = str(repo).split("/")[-1]
    i = p.rfind("/" + base + "/")
    if i >= 0:
        return WT.sub("", p[i + len(base) + 2:]), "repo名"
    return None, "不明"


rp = [rel_path(s, u, r, p) for s, u, r, p in zip(E.session_id, E.user_id, E.repo_id, E.file_path)]
E["rel"], E["rel_how"] = [x[0] for x in rp], [x[1] for x in rp]
print("相対パスの決め方:", E.rel_how.value_counts().to_dict())
E = E[E.rel.notna() & ~E.rel.str.startswith("/") & ~E.rel.str.startswith("..")].copy()
E["dir1"] = E.rel.map(lambda r: r.split("/")[0] if "/" in r else "(root)")
E["dir2"] = E.rel.map(lambda r: "/".join(r.split("/")[:2]) if r.count("/") >= 2 else (r.split("/")[0] if "/" in r else "(root)"))
E["kind"] = E.rel.map(lambda r: file_key("/" + r))
print("相対パスにできた編集:", len(E), f"({len(E) / len(rp):.1%})")

# ---- 編集窓(人の発話 i で閉じる窓) ----
con.register("E", E)
con.register("P", P[["session_id", "t", "t_prev", "i"]])
W = con.sql("""select distinct P.session_id, P.i, E.t et, E.rel, E.dir1, E.dir2, E.kind from P join E
   on E.session_id = P.session_id and E.t > P.t_prev and E.t < P.t""").df()
has_w = set(zip(W.session_id, W.i))
print("編集窓:", len(has_w))

# ---- 分類と対象の窓 ----
ev = pd.concat([P.assign(t_close=P.t), V], ignore_index=True)
cl = [classify(x) for x in ev.text]
ev["cat"], ev["pos"] = [c[0] for c in cl], [c[1] for c in cl]
ev = ev[ev.cat.notna()].copy()
# 同じセッションで同じ文面を送り直したものは 1 件にする
ev = ev.drop_duplicates(["session_id", "text"])


def target(r):
    s, i = r.session_id, r.i
    if pd.isna(i):
        return None, None
    i = int(i)
    if r.source == "stop_feedback":
        w = W[(W.session_id == s) & (W.i == i) & (W.et <= r.t)]
        if len(w):
            return i, 0
        start = i - 1
    else:
        start = i
    for k in range(start, i - LAG_MAX - 1, -1):
        if (s, k) in has_w:
            return k, i - k
    return None, None


tg = [target(r) for r in ev.itertuples()]
ev["wi"], ev["lag"] = [x[0] for x in tg], [x[1] for x in tg]
ev["is_a"] = ev.cat.str.startswith("A") & ev.wi.notna()
ev["kind_ab"] = ev.cat.map(lambda c: "A" if c.startswith("A") else ("N" if c.startswith("N") else "B"))
ev.loc[(ev.kind_ab == "A") & ~ev.is_a, "kind_ab"] = "A_編集なし"
wf = W.groupby(["session_id", "i"]).agg(files=("rel", lambda x: sorted(set(x))), dir1=("dir1", lambda x: sorted(set(x))),
                                         dir2=("dir2", lambda x: sorted(set(x))), kinds=("kind", lambda x: sorted(set(x)))).reset_index()
ev = ev.merge(wf.rename(columns={"i": "wi"}), on=["session_id", "wi"], how="left")
for c in ["files", "dir1", "dir2", "kinds"]:
    ev[c] = ev[c].map(lambda x: list(x) if isinstance(x, list) else [])
print("\n分類(発話・拒否文の数):")
print(ev.groupby(["cat", "kind_ab"]).size().unstack(fill_value=0).to_string())
A = ev[ev.is_a]
print("\n(a) 変更の理解要求:", len(A), "件 / セッション", A.session_id.nunique(), "/ ユーザー", A.user_id.nunique(), "/ リポジトリ", A.repo_id.nunique())
print("出所別:", A.source.value_counts().to_dict(), " lag:", A.lag.value_counts().sort_index().to_dict())
ev.drop(columns=["t_prev"]).to_parquet("data/derived/comprehension_requests.parquet", index=False)

rows = []
for c, g in ev.groupby("cat"):
    for sub, gg in [("a", g[g.is_a]), ("編集なし", g[~g.is_a])]:
        for _, r in gg.sample(min(20, len(gg)), random_state=0).iterrows():
            tx = re.sub(r"\s+", " ", str(r.text))
            i = int(r.pos or 0)
            rows.append({"cat": c, "sub": sub, "source": r.source, "lag": r.lag, "user_id": r.user_id, "session_id": r.session_id, "t": r.t,
                         "snippet": tx[max(0, i - 150): i + 220], "files": "; ".join(r.files[:4])})
pd.DataFrame(rows).to_csv("data/derived/comprehension_samples.csv", index=False)

# ---- 率 ----
hit = set(zip(A.session_id, A.wi.astype(int)))
WW = W.drop(columns="et").drop_duplicates().copy()
WW["hit"] = [(s, i) in hit for s, i in zip(WW.session_id, WW.i)]
um = P.drop_duplicates("session_id").set_index("session_id")[["user_id", "repo_id"]]
WW = WW.join(um, on="session_id")
WW.to_parquet("data/derived/comprehension_windows.parquet", index=False)
nw = WW.drop_duplicates(["session_id", "i"])
print(f"\n編集窓 {len(nw)} / うち理解要求が来た窓 {int(nw.hit.sum())}(基準率 {nw.hit.mean():.3%})")

res = []
for lvl in ["kind", "dir1", "dir2"]:
    d = WW.drop_duplicates(["session_id", "i", lvl])
    for scope, keys in [("全体", []), ("ユーザー別", ["user_id"]), ("リポジトリ別", ["repo_id"])]:
        g = d.groupby(keys + [lvl]).agg(windows=("hit", "size"), hits=("hit", "sum"), users=("user_id", "nunique"),
                                        repos=("repo_id", "nunique")).reset_index().rename(columns={lvl: "area"})
        g["level"], g["scope"] = lvl, scope
        g["rate"] = g.hits / g.windows
        res.append(g)
R = pd.concat(res, ignore_index=True)
R.to_csv("data/derived/comprehension_areas.csv", index=False)
for lvl, mn in [("kind", 300), ("dir1", 300)]:
    x = R[(R.scope == "全体") & (R.level == lvl) & (R.windows >= mn)].sort_values("rate", ascending=False)
    print(f"\n[{lvl}] 窓 {mn} 以上:")
    print(x[["area", "windows", "hits", "users", "rate"]].to_string(index=False))

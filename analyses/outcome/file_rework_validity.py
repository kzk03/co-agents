"""AAA4: ファイル単位の手戻り(file_rework.py)の作り方を変えた版で、正の対照(テストが落ちたまま commit 対 通ってから commit)に差が出るものを探す。

背景
  file_rework.py・file_rework_compare.py の「ファイル単位の手戻り」(エージェントが足した行を、後のセッションのエージェントが直した・消した)は
  件数が多く精度も高い(18/20)が、正の対照で差を出さなかった(人×リポジトリの中 +0.1pt [−3.8, +3.5]、もと 18.4%)。また二値の印はセッションの大きさで
  ほぼ決まる。ここでは、印を絞る・分ける・割合にする版を作り、どれかが正の対照で差を出すかを見る。差を出した版があれば、人のやり方の比べをやり直す。

何をしたか
  入力は file_rework.py の出力(足した行 1 行 1 件 = items、セッション = sessions)をそのまま使い、作り直さない。比べの道具 cmp と、テストの失敗の
  決まり FAIL_RE・例を読む関数(snippet・near・call_inputs)は file_rework_compare.py・file_rework.py のソースから ast で取り出して実行して使う(写さない)。
  (0) commit と行のつなぎ(file_rework_compare.py (6) と同じ規則): 通った git_commit を、同じセッションでその前の最後のテスト・ビルドの結果で分ける
      (落ちたまま 1 / 通ってから 0、テスト無しは除く)。commit の行 = 同じセッションで前の commit の後からこの commit までに足され、commit の時点で生きていた行。
      観測窓のあるセッション(S の終わり + 14 日 ≤ データの最後)だけ。file_rework_pos.csv と件数が一致することを確かめる。
  (1) 手戻りの行(kind = 手戻り)に印を付けた版:
      (a) テストの失敗の後: a1 = 手戻りの編集より前に、手戻りのセッションでテスト・ビルドの失敗が 1 回でもあった。
          a2 = 手戻りの編集の直前のテスト・ビルドが失敗だった(落ちている間の直し)。
          a3 = 手戻りの編集より前の、手戻りのセッションの失敗したテスト・ビルドの出力に、そのファイルの名前(basename)が出ている。
      (b) 直したか消したか: 手戻りの呼び出しの新しい文字列(Edit・MultiEdit の new_string、Write の content)に、消した行と似た行
          (difflib の比 ≥0.6)があれば「直した」、無ければ「消した」。
      (c) 近さ: c1 = 手戻りのセッションが、同じ人×リポジトリで S の次のセッション(足した行のあるセッションを始まりの順に並べた次)。
          c2 = 手戻りの編集が S の終わりから 3 日以内。
      (d) ファイルの種類と行の範囲: d1 = テストでないソースのファイルの行だけ(行の母数も絞る。拡張子がコード、パスに test・spec・__tests__ 等が無い)。
          d2 = commit の行を、前の commit からではなくセッションの始まりから commit までに足され commit の時点で生きていた行に広げる。
          d3 = 落ちたまま commit のうち、直前の失敗の出力に commit の行のファイル名が出ているもの(落ちたテストが commit の書き込みに関わる)だけを 1 とする
               (印は元のまま。曝露を鋭くした対照)。
          a1d1 = a1 と d1 を重ねた版。
      (e) 割合: e1 = commit の行のうち手戻りになった割合を commit 1 件 1 票で平均(行で重みを付けない)。
          e2 = ファイル単位: commit × ファイルを 1 件とし、そのファイルの行に手戻りがあったか(層 = 人×リポジトリ × ファイルの行数 3 分位)。
          e3 = ファイル単位の割合(commit × ファイルごとの手戻りの割合を 1 件 1 票)。
  (2) 正の対照: 各版で、人×リポジトリの中 と 人×リポジトリ × 行数 3 分位(大きさをそろえる。行の母数は版の行の範囲)。後者を主とし、
      「通った」= 主の版の 95% 区間の下が 0 より上(落ちたまま commit の方が多い)。版は 15 あるので、1 つだけ通っても偶然でありうる(5% × 15 ≒ 0.75 本)。
  (3) 通った版があれば: 正の対照の例を読んで精度を見て、人のやり方の比べ(直させた 対 黙って通した・画面 対 auto系・merge 人が持つ 対 任せる)を
      file_rework_compare.py (5) と同じ層でやり直し、MDE と要る人数(今の人数 × (MDE 相対 / 0.25)^2)を出す。
  区間は人を単位の bootstrap 2000 回(numpy default_rng(0)、比べごとに順に引く)。MDE = (1.96 + 0.84) × SE。

使ったデータ
  data/derived/file_rework_items.parquet・file_rework_sessions.csv・file_rework_pos.csv(file_rework.py・file_rework_compare.py の出力)、
  data/derived/tool_calls_cond.parquet、data/swe-chat/conversations.parquet(テスト・ビルドの出力、手戻りの呼び出しの入力)

出力
  data/derived/file_rework_validity.csv          版ごとの正の対照(と通った版の人のやり方の比べ)。cmp の列 + 版の名前
  data/derived/file_rework_validity_summary.csv  版ごとの もとの率・差 [区間]・MDE・通ったか の一覧
  data/derived/audit_samples/file_rework_validity_2026-12-07.csv  読んだ例と判断

再現手順
  docker compose run --rm -T app python analyses/outcome/file_rework_validity.py
  前提: file_rework.py → file_rework_compare.py の出力。seed 0。

  (2b) 厳しい正の対照(読んだ例から足した): 落ちたまま = 直前のコマンドが lint・型の確かめ(ruff・eslint・tsc・go vet 等)でなく、出力にテストの失敗の
      数・印(「N failed」「--- FAIL」「TEST FAILED」「AssertionError」等)がある commit だけ。通ってから は同じ。主な版と、参考に同じセッションの
      commit の後の書き直し(file_rework_pos.csv の any_wa)でも見る。この決まりの当たりは例を読んでいない(下の注意)。

結果(2026-12-07。差は 落ちたまま − 通ってから、[ ] は人を単位の 95% 区間。主 = 人×リポジトリ × 行数 3 分位)
  つなぎの確かめ: commit 6,584(落ちたまま 416・通ってから 6,168、314 人)で file_rework_pos.csv と一致。比べに残るのは層の中に両方がある 385 対 3,008(79 人)。
  手戻りの行 52,268 のうち: a1 16.3%・a2 3.5%・a3 3.5%・直した 53%・消した 47%・次のセッション 32.3%・3 日以内 72.1%・テストでないソース 75.9%。
  (2) 正の対照: 16 版すべて通らない(区間の下が 0 より上の版は 0)。
    元の印 19.4% −0.6pt [−4.3, +2.8](MDE 26%)。a1 9.0% +1.3 [−1.7, +4.2](比 1.14)、a2 3.4% +0.8 [−1.0, +2.5](比 1.23)、a3 2.4% −0.2 [−1.7, +1.2]、
    直した 17.5% −0.2 [−4.5, +3.3]、消した 12.2% +0.3 [−2.7, +3.7]、次のセッション 8.0% −0.2 [−3.4, +3.2]、3 日以内 14.8% −0.5 [−5.0, +3.8]、
    テストでないソース 18.2% +1.0 [−3.7, +5.2]、a1×ソース 7.8% +1.8 [−1.3, +4.9](比 1.23)、行をセッションの始まりから 38.8% +3.5 [−2.3, +10.3]、
    曝露を失敗の出力にファイル名がある commit に絞る 23.9% −1.4 [−11.2, +7.4](69 対 1,202)、割合(1 commit 1 票)27.1‰ +4.3 [−5.7, +16.2]、
    割合(行で重み)17.7‰ −1.1 [−7.8, +6.9]、ファイル単位の二値 9.3% −0.2 [−2.5, +2.1](1,656 対 15,003)、ファイル単位の割合 26.4‰ +3.5 [−5.1, +14.1]。
    向きは失敗に寄った版(a1・a2・a1×ソース)だけ比 1.14〜1.23 で正だが、区間は 0 をまたぐ。
  読んだ例(audit_samples/file_rework_validity_2026-12-07.csv):
    落ちたまま commit 15 件: 本当にテストが落ちていた 4(うち 1 は TDD の RED でわざと落とした commit、3 は commit のファイルとの関係が不明)、
      lint の指摘だけ 5(ruff の前からある指摘が多い)、誤検出 6(「6 errors (6 fixed, 0 remaining)」「FAIL count (0 = all pass)」・go: command not found・
      head の Exit code 1・調べの出力の FLOOR-FAIL・環境の確かめ)。→ 正の対照の「落ちたまま」は 4/15 しか「落ちたコードを commit した」になっていない。
    直した/消したの分け 16 件: 直した 8 件中 正しい 6・誤り 1・不明 1、消した 8 件中 正しい 7・不明 1。
  (2b) 厳しい正の対照(落ちたまま 416 → 93、比べに残るのは 83 対 1,357・29 人): どの版も通らない。元の印 −1.1 [−9.1, +5.9]、a2 +2.4 [−1.4, +8.4]
    (比 1.65)、ファイル単位の二値 +1.3 [−2.8, +10.0]。参考の同じセッションの commit の後の書き直しも +1.4 [−10.2, +9.5] で動かない。人が少なく MDE は 45〜190%。
  (3) 通った版が無いので、人のやり方の比べはやり直していない(file_rework_validity.csv に (3) の行は無い)。
  言えること: ファイル単位の手戻りは、絞る・分ける・割合にする・ファイル単位にするのどれでも、正の対照で差を出さない(元の印で ±19% まで差なし)。
    ただし正の対照そのものが弱い: 「テストが落ちたまま commit」の 11/15 は落ちたコードの commit ではなく(lint・誤検出)、本当のテストの失敗に絞ると
    93 件・29 人しか残らず、同じセッションの書き直しでさえ差が出ない。→ 「印が質を測らない」と「対照が質の差を作らない」を分けられない。
  言えないこと: この印が書き込みの質を測ること。厳しい対照の決まり(LINT・STRICT)は例を読んで確かめていない。版は 16(厳しい対照で +10)あり、
    1 つ通っても偶然でありうる数だった。
"""
import ast
import difflib
import json
import re
import warnings

warnings.filterwarnings("ignore", "This pattern is interpreted")

import duckdb
import numpy as np
import pandas as pd

B, SEED = 2000, 0
K_MDE = 1.959964 + 0.841621
WIN = pd.Timedelta(days=14)
pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 500)
pd.set_option("display.max_columns", 40)
pd.set_option("display.max_colwidth", 90)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
rng = np.random.default_rng(SEED)
OUT = []
WS = re.compile(r"\s+")


def reuse(path, names):
    """既存のスクリプトから、名前の付いた関数・代入だけを取り出してこのモジュールで実行する(スクリプト全体は走らせない)。"""
    tree = ast.parse(open(path, encoding="utf-8").read())
    keep = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in names)
            or (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in n.targets))]
    got = {n.name if isinstance(n, ast.FunctionDef) else n.targets[0].id for n in keep}
    assert got == set(names), (path, set(names) - got)
    exec(compile(ast.Module(body=keep, type_ignores=[]), path, "exec"), globals())


reuse("analyses/outcome/file_rework_compare.py", ["cmp", "nl", "snippet", "near", "call_inputs"])
reuse("analyses/outcome/file_rework.py", ["FAIL_RE"])

# ---------------- 入力 ----------------
I = pd.read_parquet("data/derived/file_rework_items.parquet")
S = pd.read_csv("data/derived/file_rework_sessions.csv")
for c in ["st", "en", "next_st"]:
    S[c] = pd.to_datetime(S[c], utc=True, format="ISO8601")
for c in ["window_ok", "has_next", "fix", "clean"]:
    S[c] = S[c].astype(bool)
okses = set(S[S.window_ok].session_id)
print(f"足した行 {len(I)}、セッション {len(S)}(観測窓あり {len(okses)})", flush=True)

calls = con.sql("""select session_id, user_id, lower(repo_id) repo, timestamp ts, turn_number, tool_call_id, action, outcome
                   from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
calls = calls.sort_values(["session_id", "ts", "turn_number", "tool_call_id", "action", "outcome"], kind="stable").drop_duplicates("tool_call_id").reset_index(drop=True)
calls["idx"] = calls.groupby("session_id").cumcount()
tb = con.sql("""select t.tool_call_id, min(r.content) content
                from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                  on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
                where t.action = 'test_build' and not t.is_entireio and t.outcome = 'ok' group by 1""").df()
tb["tfail"] = tb.content.fillna("").str.contains(FAIL_RE, regex=True).astype(float)
T = calls[(calls.action == "test_build") & (calls.outcome == "ok")].merge(tb, on="tool_call_id")
T = T.sort_values(["session_id", "idx"]).reset_index(drop=True)
F = T[T.tfail == 1][["session_id", "idx", "tool_call_id", "content"]].copy()
F["content"] = F.content.fillna("")
del tb
print(f"テスト・ビルド {len(T)}(失敗 {len(F)})", flush=True)

# ---------------- (1) 手戻りの行に印 ----------------
I["base"] = I.key.str.split("|").str[-1].str.split("/").str[-1]
I["path"] = I.key.str.split("|", n=2).str[-1]
SRC = re.compile(r"\.(py|pyi|ts|tsx|js|jsx|mjs|cjs|go|rs|java|kt|kts|rb|php|c|cc|cpp|cxx|h|hh|hpp|cs|swift|scala|vue|svelte|ex|exs|"
                 r"erl|hs|ml|clj|dart|lua|r|jl|m|mm|sh|bash|zsh|sql|zig|nim|elm|fs|gd)$", re.I)
TESTP = re.compile(r"(^|/)(tests?|__tests__|spec|specs|testing|e2e|fixtures?)/|(^|/)test_[^/]*$|_test\.[a-z]+$|\.(test|spec)\.[a-z]+$|_spec\.[a-z]+$|Tests?\.[a-z]+$", re.I)
I["src_nontest"] = I.path.map(lambda p: bool(SRC.search(p)) and not TESTP.search(p))
R = I[I.kind == "手戻り"][["item_id", "session_id", "ur", "key", "base", "line", "en", "rem_session", "rem_call", "rem_ts", "rem_idx"]].copy()
R["rem_idx"] = R.rem_idx.astype("int64")
print(f"手戻りの行 {len(R)}、テストでないソースの行の割合 {I.src_nontest.mean() * 100:.1f}%(手戻りの中 {I.loc[R.index, 'src_nontest'].mean() * 100:.1f}%)", flush=True)

# a1: 手戻りの編集より前に、手戻りのセッションで失敗があった
fmin = F.groupby("session_id").idx.min()
R["a1"] = (R.rem_idx > R.rem_session.map(fmin).fillna(np.inf)).astype(int)
# a2: 手戻りの編集の直前のテスト・ビルドが失敗
t_ = T[["session_id", "idx", "tfail"]].sort_values(["idx", "session_id"])
r_ = R[["item_id", "rem_session", "rem_idx"]].rename(columns={"rem_session": "session_id", "rem_idx": "idx"}).sort_values(["idx", "session_id"])
r_ = pd.merge_asof(r_, t_, on="idx", by="session_id", direction="backward", allow_exact_matches=False)
R["a2"] = R.item_id.map(r_.set_index("item_id").tfail).fillna(0).astype(int)
# a3: 手戻りの前の失敗の出力にファイル名が出る
pairs = R[R.a1 == 1][["rem_session", "base"]].drop_duplicates()
pf = pairs.merge(F, left_on="rem_session", right_on="session_id")
pf = pf[[b in c for b, c in zip(pf.base, pf.content)]]
mmin = pf.groupby(["rem_session", "base"]).idx.min()
R["a3"] = [int(i > mmin.get((s, b), np.inf)) for s, b, i in zip(R.rem_session, R.base, R.rem_idx)]
del pf
# b: 直したか消したか
ids = pd.DataFrame({"tool_call_id": sorted(R.rem_call.dropna().unique())})
con.register("ids", ids)
ri = con.sql("""select c.tool_call_id, min(c.tool_name) tn, min(c.tool_input_json) j from 'data/swe-chat/conversations.parquet' c
                join ids using (tool_call_id) where c.turn_type = 'tool_use' group by 1""").df()


def new_text(tn, j):
    d = json.loads(j)
    if tn == "Write":
        return d.get("content") or ""
    if tn == "Edit":
        return d.get("new_string") or ""
    return "\n".join(e.get("new_string") or "" for e in (d.get("edits") or []))


NEWL = {c: [nl(x) for x in new_text(tn, j).split("\n") if nl(x)] for c, tn, j in zip(ri.tool_call_id, ri.tn, ri.j)}
del ri
R["b_mod"] = [int(bool(difflib.get_close_matches(l_, NEWL.get(c, []), n=1, cutoff=0.6))) for l_, c in zip(R.line, R.rem_call)]
R["b_del"] = 1 - R.b_mod
# c: 近さ
X = S[S.user_id.notna() & S.repo.notna()].sort_values(["user_id", "repo", "st", "session_id"])
X["nxt"] = X.groupby(["user_id", "repo"]).session_id.shift(-1)
R["c1"] = (R.rem_session == R.session_id.map(X.set_index("session_id").nxt)).astype(int)
R["c2"] = ((R.rem_ts - R.en) <= pd.Timedelta(days=3)).astype(int)
R["d1"] = I.loc[R.index, "src_nontest"].astype(int).to_numpy()
R["a1d1"] = R.a1 * R.d1
FLAGS = ["a1", "a2", "a3", "b_mod", "b_del", "c1", "c2", "a1d1"]
print("手戻りの行のうち各印の割合:", {f: round(R[f].mean(), 3) for f in FLAGS}, flush=True)
for f in FLAGS:
    I[f] = 0
    I.loc[R.index, f] = R[f].to_numpy()
I["rw"] = (I.kind == "手戻り").astype(int)

# ---------------- (0) commit と行のつなぎ ----------------
C = calls[(calls.action == "git_commit") & (calls.outcome == "ok")][["session_id", "user_id", "tool_call_id", "idx"]].copy()
C = C[C.session_id.isin(okses)].sort_values(["idx", "session_id"]).reset_index(drop=True)
C["prev_fail"] = pd.merge_asof(C[["session_id", "idx"]], t_, on="idx", by="session_id", direction="backward", allow_exact_matches=False).tfail.to_numpy()
C = C[C.prev_fail.notna()].copy()
# 直前のテストの呼び出し(d3 で出力を見る)
tt = T[["session_id", "idx", "tool_call_id"]].rename(columns={"tool_call_id": "prev_test", "idx": "t_idx"}).sort_values(["t_idx", "session_id"])
C = pd.merge_asof(C.sort_values(["idx", "session_id"]), tt, left_on="idx", right_on="t_idx", by="session_id", direction="backward", allow_exact_matches=False)
C = C.sort_values(["session_id", "idx"]).reset_index(drop=True)
C["prev_c"] = C.groupby("session_id").idx.shift(1).fillna(-1).astype(int)
# 前の commit が「前にテスト無し」で落ちた commit でもつなぎは変わらない(file_rework_compare.py と同じにするため、全ての通った commit で前の commit を取る)
Call = calls[(calls.action == "git_commit") & (calls.outcome == "ok") & calls.session_id.isin(okses)][["session_id", "idx", "tool_call_id"]]
J = I[I.session_id.isin(set(C.session_id))][["item_id", "session_id", "ur", "key", "add_idx", "rem_idx", "kind", "src_nontest", "rw"] + FLAGS].copy()
J["add_idx"] = J.add_idx.astype("int64")
J["rem_idx"] = J.rem_idx.astype("int64")
J = J.sort_values(["add_idx", "session_id"])
c_ = Call.rename(columns={"idx": "c_idx"}).sort_values(["c_idx", "session_id"])
J1 = pd.merge_asof(J, c_, left_on="add_idx", right_on="c_idx", by="session_id", direction="forward")
J1 = J1[J1.c_idx.notna() & J1.tool_call_id.isin(set(C.tool_call_id))]
J1 = J1[~((J1.kind == "その場の書き直し") & (J1.rem_idx <= J1.c_idx))]
# d2: セッションの始まりから commit までに足され、commit の時点で生きていた行
cj = C[["session_id", "tool_call_id", "idx"]].rename(columns={"idx": "c_idx"})
J2 = J.merge(cj, on="session_id")
J2 = J2[(J2.add_idx < J2.c_idx) & ~((J2.rem_idx >= 0) & (J2.rem_idx <= J2.c_idx) & (J2.kind == "その場の書き直し"))]
print(f"commit {len(C)}(落ちたまま {int(C.prev_fail.sum())})、commit の行 {len(J1)}、セッションの始まりからの行 {len(J2)}", flush=True)

C["ur"] = C.tool_call_id.map(J1.groupby("tool_call_id").ur.first())
C = C[C.ur.notna()].copy()
C["g"] = C.prev_fail.astype(int)
POS0 = pd.read_csv("data/derived/file_rework_pos.csv")
assert set(POS0.tool_call_id) == set(C.tool_call_id), (len(POS0), len(C))
print(f"file_rework_pos.csv と一致: {len(C)}(落ちたまま {int(C.g.sum())}・通ってから {int((1 - C.g).sum())}、人 {C.user_id.nunique()})", flush=True)

# d3: 直前の失敗の出力に commit の行のファイル名が出る
fc = F.set_index("tool_call_id").content
cb = J1[["tool_call_id", "key"]].drop_duplicates().merge(C[C.g == 1][["tool_call_id", "prev_test"]], on="tool_call_id")
cb["base"] = cb.key.str.split("/").str[-1].str.split("|").str[-1]
cb["hit"] = [b in fc.get(t, "") for b, t in zip(cb.base, cb.prev_test)]
C["mention"] = C.tool_call_id.isin(set(cb[cb.hit].tool_call_id)).astype(int)
print(f"落ちたまま commit のうち、直前の失敗の出力に commit のファイル名が出る {int(C.mention.sum())}", flush=True)


# ---------------- 読む例: 正の対照の曝露(落ちたまま commit)と、直した/消したの分け ----------------
FAILLINE = re.compile(FAIL_RE)
# 2026-12-07 に読んだ判断(id → (読み, 注))。落ちたまま commit の読みは
#   テストの失敗 = 本当にテストが落ちていた、lint = 型・lint の指摘だけ、誤検出 = 落ちていない(FAIL_RE が別の文字に当たった・環境の失敗)
_E, _L, _T = "誤検出", "lint", "テストの失敗"
AJ = {
    "functions.Bash:54": (_L, "ruff --statistics の 1064 件(前からある指摘)。commit のファイルと関係ない"),
    "toolu_011ssuYaFUvtdDrXucE6jwaU": (_T, "go test で別のテスト(gradient)が落ちている。自分のテストは PASS。commit の書き込みとの関係は不明"),
    "toolu_015aTHeJ8HG45w5zhjqgQpVg": (_E, "go: command not found(環境)。コードの失敗ではない"),
    "toolu_01CVJvCAFUHWhiFQypyni78v": (_E, "Exit code 1 は head・wc がファイルを見つけられなかったため(go vet の出力は無い)"),
    "toolu_01Dx9SnfCcKbfvcszk31Ep51": (_T, "TDD の RED(落ちるテストを先に書いて commit、件名にも RED)。わざと落としている"),
    "toolu_01GCCRN3Cj1Z3EnXkKN4Bniz": (_T, "bun test 5 fail(モジュールが見つからない等)。commit のファイルとの関係は不明"),
    "toolu_01JiB2bQxKmhKAnDH8yc4CMN": (_L, "ruff の残り 7 件(行が長い等)。commit のファイルの指摘だが質の欠陥ではない"),
    "toolu_01MeckxfCmVTYheHi3dBoLJU": (_E, "FLOOR-FAIL はスクリプトの調べの出力(わざと出す文)で、失敗ではない"),
    "toolu_01RkiqJGXnNevP4KoXgVki2s": (_T, "bun test 1 fail。commit のファイルとの関係は不明"),
    "toolu_01RpRxsbxvPusjSHapDdMdLn": (_L, "ruff の残り 1093 件(前からある指摘)。commit と関係ない"),
    "toolu_01UNWhDKS1uJ6LhcQCTy2diz": (_E, "echo の文「FAIL count (0 = all pass)」に当たった。数は 0 で全部通っている"),
    "toolu_01UfWCBay9aFSPHVz4dRPNnV": (_L, "ruff E741 1 件。commit は CSV の amend で関係ない"),
    "toolu_01V2sMHVk1RxbUSpyej69Kut": (_E, "make validate の環境の確かめ(DB に記録が無い)。コードのテストではない"),
    "toolu_01XEW7q4FUCV2LGKBLgjM3ZL": (_E, "「6 errors (6 fixed, 0 remaining)」に当たった。全部直っていて落ちていない"),
    "toolu_01YCNnFSv2CypvG8cDX5BwYw": (_L, "ruff E741 1 件(commit のファイル)。質の欠陥ではない"),
}
# 直した/消した: 読みは 正しい(分けが合う)・誤り・不明
AJ.update({k: ("正しい", "") for k in ["388046", "713334", "765699", "970157", "1301886", "1534509",
                                        "1130", "389305", "575900", "972101", "1270218", "1301286", "1571826"]})
AJ.update({
    "399751": ("誤り", "abortRef の行を消して別の行 sessionIdRef = null が似ていただけ(消したが正しい)"),
    "939648": ("不明", "引数の行の折り返しが変わった。似た行として拾った行は別の if"),
    "1447757": ("不明", "同じ関数の return を別の式に置き換えた。意味では「直した」だが文字は似ていない"),
})


def fail_lines(txt, k=6):
    out = [x.strip()[:200] for x in txt.split("\n") if FAILLINE.search(x)]
    return " ⏎ ".join(out[:k])


ex = C[C.g == 1].sort_values("tool_call_id").sample(15, random_state=0).sort_values("tool_call_id")
cin = con.sql(f"""select tool_call_id, min(tool_input_json) j from 'data/swe-chat/conversations.parquet' where turn_type = 'tool_use'
                  and tool_call_id in ({','.join("'" + x + "'" for x in list(ex.tool_call_id) + list(ex.prev_test))}) group by 1""").df().set_index("tool_call_id").j
aud = []
for r in ex.itertuples():
    out = fc.get(r.prev_test, "")
    files = sorted(set(J1[J1.tool_call_id == r.tool_call_id].key.str.split("|").str[-1]))
    aud.append(dict(種類="落ちたまま commit", id=r.tool_call_id, 人=r.user_id, テスト=str(cin.get(r.prev_test, ""))[:300],
                    失敗の行=fail_lines(out), 出力の終わり=out[-700:], commit=str(cin.get(r.tool_call_id, ""))[:400],
                    commit_のファイル=" ".join(files[:12]), 出力にファイル名=int(r.mention)))
for f_, lab in [("b_mod", "直した"), ("b_del", "消した")]:
    exr = R[R[f_] == 1].sort_values("item_id").sample(8, random_state=0).sort_values("item_id")
    for r in exr.itertuples():
        nw = NEWL.get(r.rem_call, [])
        m = difflib.get_close_matches(r.line, nw, n=1, cutoff=0.3)
        aud.append(dict(種類=f"手戻り・{lab}", id=str(r.item_id), 人="", テスト="", 失敗の行=r.line, 出力の終わり="(最も近い新しい行) " + (m[0] if m else "なし"),
                        commit=r.rem_call, commit_のファイル=r.key.split("|")[-1], 出力にファイル名=np.nan))
A0 = pd.DataFrame(aud)
A0["読み"] = A0.id.map(lambda x: AJ.get(x, ("", ""))[0])
A0["注"] = A0.id.map(lambda x: AJ.get(x, ("", ""))[1])
A0.to_csv("data/derived/audit_samples/file_rework_validity_2026-12-07.csv", index=False)
if AJ:
    print("読んだ例:", A0.groupby("種類").読み.value_counts().to_dict(), flush=True)
import os  # noqa: E402
if os.environ.get("AUDIT_ONLY"):
    raise SystemExit(0)


def per_commit(Jx, flag, lineset=None):
    d = Jx if lineset is None else Jx[Jx[lineset]]
    y = d.rw if flag is None else d.rw * d[flag]
    a = d.assign(y=y).groupby("tool_call_id").agg(n_line=("item_id", "size"), n_y=("y", "sum"))
    return a


def size_bins(s, k=3):
    return pd.qcut(s.rank(method="first"), k, labels=False).astype(str)


VARS = [  # (名前, 説明, flag, lineset, 行の範囲, 曝露)
    ("元の印", "後のセッションの手戻り(すべて)", None, None, "J1", "g"),
    ("a1", "手戻りのセッションで編集より前に失敗があった", "a1", None, "J1", "g"),
    ("a2", "手戻りの編集の直前のテストが失敗", "a2", None, "J1", "g"),
    ("a3", "編集より前の失敗の出力にファイル名", "a3", None, "J1", "g"),
    ("b_mod", "直した(似た行に置き換え)", "b_mod", None, "J1", "g"),
    ("b_del", "消した(似た行なし)", "b_del", None, "J1", "g"),
    ("c1", "次のセッションでの手戻り", "c1", None, "J1", "g"),
    ("c2", "3 日以内の手戻り", "c2", None, "J1", "g"),
    ("d1", "テストでないソースの行だけ", None, "src_nontest", "J1", "g"),
    ("a1d1", "a1 × テストでないソース", "a1d1", "src_nontest", "J1", "g"),
    ("d2", "行をセッションの始まりから commit までに広げる", None, None, "J2", "g"),
    ("d3", "曝露: 失敗の出力に commit のファイル名(元の印)", None, None, "J1", "g_mention"),
]
C = C.sort_values("tool_call_id").reset_index(drop=True)
C["one"] = "all"
C["g_mention"] = np.where(C.g == 0, 0, np.where(C.mention == 1, 1, np.nan))
SUM = []


def record(vname, desc, rows, unit_note):
    r_ur, r_sz = rows
    SUM.append(dict(版=vname, 説明=desc, 単位=unit_note, 落ちたまま=r_sz["単位_1"], 通ってから=r_sz["単位_0"], 人=r_sz["人"],
                    もとの率=r_sz["もとの率"], 差_人リポ=r_ur["差"], lo_人リポ=r_ur["lo95"], hi_人リポ=r_ur["hi95"],
                    差=r_sz["差"], lo95=r_sz["lo95"], hi95=r_sz["hi95"], 比=r_sz["比"], MDE=r_sz["MDE"], MDE相対=r_sz["MDE相対"],
                    通った=bool(r_sz["lo95"] > 0)))


print("\n========== (2) 正の対照(版ごと) ==========", flush=True)
for vname, desc, flag, ls, src, gcol in VARS:
    Jx = J1 if src == "J1" else J2
    a = per_commit(Jx, flag, ls)
    d = C.drop(columns=[c for c in ["n_line", "n_y"] if c in C]).join(a, on="tool_call_id")
    d = d[d.n_line.notna() & (d.n_line > 0) & d[gcol].notna()].copy()
    d["y"] = (d.n_y > 0).astype(int)
    d["st"] = d.ur + "|" + size_bins(d.n_line)
    nm = f"正の対照・{vname}: {desc}"
    rows = (cmp(d, "y", gcol, "ur", "user_id", "AAA4", nm, "人×リポジトリの中"),
            cmp(d, "y", gcol, "st", "user_id", "AAA4", nm, "人×リポジトリ×行数"))
    record(vname, desc, rows, "commit・二値 %")
# e1: commit ごとの手戻りの割合(1 commit 1 票)
a = per_commit(J1, None)
d = C.join(a, on="tool_call_id")
d = d[d.n_line > 0].copy()
d["y"] = d.n_y / d.n_line
d["st"] = d.ur + "|" + size_bins(d.n_line)
nm = "正の対照・e1: commit の行のうち手戻りの割合(commit 1 票)"
record("e1", "commit の行の手戻りの割合(1 commit 1 票)", (cmp(d, "y", "g", "ur", "user_id", "AAA4", nm, "人×リポジトリの中", 1000, "‰"),
                                               cmp(d, "y", "g", "st", "user_id", "AAA4", nm, "人×リポジトリ×行数", 1000, "‰")), "commit・割合 ‰")
nm = "正の対照・e1b: commit の行のうち手戻りの割合(行で重み)"
record("e1b", "commit の行の手戻りの割合(行で重み、元の行の割合)", (cmp(d, "n_y", "g", "ur", "user_id", "AAA4", nm, "人×リポジトリの中", 1000, "‰", "n_line"),
                                                  cmp(d, "n_y", "g", "st", "user_id", "AAA4", nm, "人×リポジトリ×行数", 1000, "‰", "n_line")), "commit・行 ‰")
# e2・e3: commit × ファイル
FJ = J1.groupby(["tool_call_id", "key"]).agg(n_line=("item_id", "size"), n_y=("rw", "sum")).reset_index()
FJ = FJ.merge(C[["tool_call_id", "user_id", "ur", "g"]], on="tool_call_id").sort_values(["tool_call_id", "key"]).reset_index(drop=True)
FJ["y"] = (FJ.n_y > 0).astype(int)
FJ["r"] = FJ.n_y / FJ.n_line
FJ["st"] = FJ.ur + "|" + size_bins(FJ.n_line)
print(f"commit × ファイル {len(FJ)}(落ちたまま {int(FJ.g.sum())})", flush=True)
nm = "正の対照・e2: ファイル単位の手戻りを受けたか(commit × ファイル)"
record("e2", "ファイル単位の二値(commit × ファイル)", (cmp(FJ, "y", "g", "ur", "user_id", "AAA4", nm, "人×リポジトリの中"),
                                          cmp(FJ, "y", "g", "st", "user_id", "AAA4", nm, "人×リポジトリ×行数")), "commit×ファイル・二値 %")
nm = "正の対照・e3: ファイル単位の手戻りの割合(commit × ファイル 1 票)"
record("e3", "ファイル単位の割合(commit × ファイル 1 票)", (cmp(FJ, "r", "g", "ur", "user_id", "AAA4", nm, "人×リポジトリの中", 1000, "‰"),
                                              cmp(FJ, "r", "g", "st", "user_id", "AAA4", nm, "人×リポジトリ×行数", 1000, "‰")), "commit×ファイル・割合 ‰")

# (2b) 厳しい正の対照: 読んだ例 15 件のうち、本当にテストが落ちていたのは 4 件だけだった(誤検出 6・lint 5)。
#   落ちたまま = 直前のコマンドが lint・型の確かめでなく、出力にテストの失敗の数・印がある commit だけ(通ってから は同じ)。
LINT = re.compile(r"\b(ruff|eslint|flake8|pylint|mypy|pyright|tsc|prettier|biome|clippy|golangci|go vet|black|isort|stylelint|shellcheck|lint)\b", re.I)
STRICT = re.compile(r"(?m)\b[1-9]\d* (failed|failing|fail)\b|^\s*--- FAIL|TEST FAILED|^FAILED |Tests?:\s+[1-9]\d* failed|AssertionError|^\s*panic:|^FAIL\s")
cmd = con.sql(f"""select tool_call_id, min(tool_input_json) j from 'data/swe-chat/conversations.parquet' where turn_type = 'tool_use'
                  and tool_call_id in ({','.join("'" + x + "'" for x in C[C.g == 1].prev_test)}) group by 1""").df().set_index("tool_call_id").j
C["strict"] = [int(g == 1 and not LINT.search(str(cmd.get(t, ""))) and bool(STRICT.search(fc.get(t, "")))) for g, t in zip(C.g, C.prev_test)]
C["g_strict"] = np.where(C.g == 0, 0, np.where(C.strict == 1, 1, np.nan))
print(f"\n========== (2b) 厳しい正の対照: 落ちたまま {len(C[C.g == 1])} のうち本当のテストの失敗 {int(C.strict.sum())} ==========", flush=True)
VARS2 = [v for v in VARS if v[0] in ("元の印", "a1", "a2", "b_del", "c1", "d1", "a1d1", "d2")]
for vname, desc, flag, ls, src, _ in VARS2:
    Jx = J1 if src == "J1" else J2
    a = per_commit(Jx, flag, ls)
    d = C.join(a, on="tool_call_id")
    d = d[d.n_line.notna() & (d.n_line > 0) & d.g_strict.notna()].copy()
    d["y"] = (d.n_y > 0).astype(int)
    d["st"] = d.ur + "|" + size_bins(d.n_line)
    nm = f"厳しい正の対照・{vname}: {desc}"
    record(vname + "(厳しい)", desc, (cmp(d, "y", "g_strict", "ur", "user_id", "AAA4", nm, "人×リポジトリの中"),
                                      cmp(d, "y", "g_strict", "st", "user_id", "AAA4", nm, "人×リポジトリ×行数")), "commit・二値 %")
FJ["g_strict"] = FJ.tool_call_id.map(C.set_index("tool_call_id").g_strict)
nm = "厳しい正の対照・e2: ファイル単位の手戻りを受けたか(commit × ファイル)"
record("e2(厳しい)", "ファイル単位の二値(commit × ファイル)", (cmp(FJ[FJ.g_strict.notna()], "y", "g_strict", "ur", "user_id", "AAA4", nm, "人×リポジトリの中"),
                                              cmp(FJ[FJ.g_strict.notna()], "y", "g_strict", "st", "user_id", "AAA4", nm, "人×リポジトリ×行数")), "commit×ファイル・二値 %")
# 参考: 同じセッションで commit の後の書き直し(file_rework_compare.py の any_wa)が厳しい対照で動くか(対照そのものが働くかの確かめ)
POS0["g_strict"] = POS0.tool_call_id.map(C.set_index("tool_call_id").g_strict)
P = POS0[POS0.g_strict.notna()].sort_values("tool_call_id").copy()
P["st"] = P.ur + "|" + size_bins(P.n_line)
nm = "厳しい正の対照・参考: 同じセッションで commit の後の書き直し"
record("参考 同じセッションの書き直し(厳しい)", "同じセッションで commit の後に commit の行を書き直したか", (cmp(P, "any_wa", "g_strict", "ur", "user_id", "AAA4", nm, "人×リポジトリの中"),
                                                       cmp(P, "any_wa", "g_strict", "st", "user_id", "AAA4", nm, "人×リポジトリ×行数")), "commit・二値 %")

SM = pd.DataFrame(SUM)
print("\n========== 版ごとの一覧(主 = 人×リポジトリ×行数) ==========")
print(SM.drop(columns=["説明"]).round(3).to_string(index=False), flush=True)
PASS = SM[SM.通った].版.tolist()
print("通った版:", PASS if PASS else "なし", flush=True)
SM.to_csv("data/derived/file_rework_validity_summary.csv", index=False)

# ---------------- (3) 通った版: 例を読む・人のやり方の比べ ----------------
VMAP = {v[0]: v for v in VARS}
AUD = []
for vname in PASS:
    if vname not in VMAP or VMAP[vname][2] is None:
        continue
    flag = VMAP[vname][2]
    # 落ちたまま commit の行で、版の印が立った手戻り 15 件
    ex = J1[(J1[flag] == 1) & J1.tool_call_id.isin(set(C[C.g == 1].tool_call_id))].sort_values("item_id")
    ex = ex.sample(min(15, len(ex)), random_state=0).sort_values("item_id")
    it = I.set_index("item_id").loc[ex.item_id]
    ins = call_inputs(list(it.add_call) + list(it.rem_call))
    for iid, r in it.iterrows():
        a, rm = ins.get(r.add_call), ins.get(r.rem_call)
        AUD.append(dict(版=vname, item_id=iid, key=r.key, 行=r.line, 足した=r.add_call, 消した=r.rem_call,
                        日数=round((r.rem_ts - r.add_ts).total_seconds() / 86400, 2),
                        足した時=snippet(a[2], r.line) if a else "", 後の_old=snippet(rm[1], r.line) if rm else "",
                        後の_new=f"[{rm[0]}] " + near(rm[2], r.line) if rm else ""))
JUDGED = {}  # 2026-12-07 に読んだ判断(item_id → (読み, 注))
if AUD:
    A = pd.DataFrame(AUD)
    A["読み"] = A.item_id.map(lambda x: JUDGED.get(x, ("", ""))[0])
    A["注"] = A.item_id.map(lambda x: JUDGED.get(x, ("", ""))[1])
    A.to_csv("data/derived/audit_samples/file_rework_validity_pass_2026-12-07.csv", index=False)
    if JUDGED:
        print("精度:", A.groupby("版").読み.value_counts().to_dict())

for vname in PASS:
    if vname not in VMAP:
        continue
    _, desc, flag, ls, _, _ = VMAP[vname]
    print(f"\n========== (3) 人のやり方の比べ: {vname} {desc} ==========", flush=True)
    Iv = I[(I.kind != "その場の書き直し") & I.session_id.isin(okses)]
    if ls is not None:
        Iv = Iv[Iv[ls]]
    y = Iv.rw if flag is None else Iv.rw * Iv[flag]
    SS = Iv.assign(y=y).groupby("session_id").agg(n_surv_v=("item_id", "size"), n_y=("y", "sum"))
    E0 = S[S.window_ok & S.user_id.notna() & S.repo.notna()].join(SS, on="session_id")
    E0 = E0[E0.n_surv_v > 0].sort_values("session_id").reset_index(drop=True)
    E0["ur"] = E0.user_id + "::" + E0.repo
    E0["one"] = "all"
    E0["y"] = (E0.n_y > 0).astype(int)
    E0["eb"] = size_bins(E0.n_edit, 4)
    E0["lb"] = size_bins(E0.n_surv_v)
    print(f"セッション {len(E0)}(人 {E0.user_id.nunique()})、印あり {E0.y.mean() * 100:.1f}%")
    d = E0[E0.fix | E0.clean].copy()
    d["g"] = d.fix.astype(int)
    d["st"] = d.ur + "|" + d.eb + "|" + d.lb
    nm = f"{vname}・直させた・中断して指示(1)/黙って通した(0)"
    cmp(d, "y", "g", "ur", "user_id", "AAA4-3", nm, "人×リポジトリの中")
    cmp(d, "y", "g", "st", "user_id", "AAA4-3", nm, "人×リポジトリ×作業の大きさ")
    d = E0[E0.modeg.isin(["画面", "auto系"])].copy()
    d["g"] = (d.modeg == "画面").astype(int)
    nm = f"{vname}・確認画面の出うるモード(1)/auto系(0)"
    cmp(d, "y", "g", "user_id", "user_id", "AAA4-3", nm, "同じ人の中")
    cmp(d.assign(st=d.user_id + "|" + d.eb + "|" + d.lb), "y", "g", "st", "user_id", "AAA4-3", nm, "同じ人×作業の大きさ")
    d = E0[E0.mtype.isin(["人が持つ", "任せる"])].copy()
    d["g"] = (d.mtype == "人が持つ").astype(int)
    nm = f"{vname}・merge 人が持つ(1)/任せる(0)"
    cmp(d, "y", "g", "one", "user_id", "AAA4-3", nm, "素")
    cmp(d.assign(st=d.eb + "|" + d.lb), "y", "g", "st", "user_id", "AAA4-3", nm, "編集数×行数の層")

RO = pd.DataFrame(OUT)
RO["要る人数_25"] = np.ceil(RO["人"] * (RO["MDE相対"] / 0.25) ** 2)
RO.to_csv("data/derived/file_rework_validity.csv", index=False)
print("\n書いた: data/derived/file_rework_validity.csv・file_rework_validity_summary.csv")

"""CCC4: 後のセッションの印(次のセッションの最初のテスト失敗・ファイル単位の手戻り・次のセッションの止め)を、確かめた正の対照で測り直す。

背景
  後のセッションの印(次のセッションの最初のテスト・ビルドの失敗 = testfail_outcomes.py・outcome_power.py、ファイル単位の手戻り =
  file_rework*.py)は「テストが落ちたまま commit」の正の対照で差を出さなかった(主張 37・41)。ただしその対照は弱かった(本当のテストの失敗 4/15)。
  within_session_posctrl.py(BBB4)は確かめた厳しいテスト失敗のアンカー(15/15)を作り、セッションの中の印は +20pt の差を出した。
  ここでは同じアンカーをセッションの単位に使い、後のセッションの印が確かめた差を拾うかを見る。

何をしたか
  既存のコードを写さずに使う: testfail_outcomes.py の源を「P = pd.DataFrame(pairs …)」まで exec(呼び出しの並び・テスト・ビルドの結果 T と
    FAIL_RE・ENV_RE・セッションの表 ses(直させた・黙って通した・大きさ)・同じ人×リポジトリの次のセッション S → S' の組)。exec する文字列だけ 2 か所
    置き換えた(tool_result の any_value → min、呼び出しの読み込みに order by)。置き換える前は走らせるたびにアンカーが 1 セッション動いた。
    file_rework_validity.py の reuse(ast で名前の付いた定義だけを取り出す)を ast で取り出し、それで file_rework_compare.py の cmp と
    within_session_posctrl.py の TESTCMD・LINT・SFAIL・SPASS・flat・around を取り出した。
  アンカー(セッション 1 件 1 票): テスト・ビルドのうち、コマンドがテストの実行(TESTCMD、LINT でない)で、出力がはっきりした失敗(SFAIL)= 厳しい失敗、
    FAIL_RE が無くはっきりした成功(SPASS)= 厳しい成功。セッションの最後の厳しいテストで分ける。
    主: 失敗のまま終わった = 最後が厳しい失敗で、その後に通ったテストの実行(TESTCMD・FAIL_RE なし)が無い / 通って終わった = 最後が厳しい成功で、
      その後に失敗したテストの実行が無い。
    厳しい版: 後のテスト・ビルド全部(ビルド・lint も)で同じ条件。ゆるい版: 最後の厳しいテストの結果だけ。
    例を読んで足した決まり: bun のテストの中のログ「[ConcurrencyLimiter] Task 2 failed:」「Item 3 failed」が SFAIL の「N failed」に当たり、全部通った
      テストを失敗にしていた(最初の例の失敗側 15 件中 6 件、1 人の 1 リポジトリ)。「Task・Item・Job・Worker・Attempt・Request・Batch・Chunk + 数 + failed」
      を消してから SFAIL を当てる(TASKLOG)。この 1 人の次のセッションは別のラッパー(rtk)の環境の失敗で始まることが多く、直す前のゆるい版の素の差
      +40pt はほぼこの誤りだった(直した後 +5pt)。
  結果(S の次のセッション S' = 同じ人×リポジトリで S の終わり以降に始まる最初のセッション、testfail と同じ):
    (i) S' の最初のテスト・ビルドの失敗(FAIL_RE、S' にテストがある組)、同・環境の失敗(ENV_RE)を除く、同・S' の最初のテストが S の最後の厳しいテストと
        別のコマンドの組だけ(同じテストをまた走らせた重なりを除く)、S' の最初の厳しいテストが失敗(厳しいテストのある S' だけ。重なりに最も近い)。
    (ii) ファイル単位の手戻り(file_rework_sessions.csv・items.parquet。観測窓あり・生き残った行あり): 後 14 日のセッションの手戻りを受けたか・行の割合、
        S' の手戻りを受けたか・行の割合。
    (iii) S' で直させた・中断して指示(testfail の fix)、S' に拒否・中断・止めがある(clean でない)。outcome_power.py の「問題 M1|M2|M3」は既存 3 本の
        再実行(約 15 分)と呼び出しの単位の組み直しが要るので使っていない。
  比べ: 素 / 人×リポジトリの中 / 人×リポジトリ×大きさ((i)(iii) は S の呼び出し数 3 分位 × テスト回数 1-3・4+、(ii) は file_rework_compare と同じ
    編集数 4 分位 × 生き残った行数 3 分位)。cmp = 層の中の差(重み n1*n0/(n1+n0))、人を単位の bootstrap 2000 回(default_rng(0)、決まった順)、
    MDE = 2.80 × SE。重なりの量: S' の最初のテストのコマンドが S の最後の厳しいテストと同じ割合・同じで失敗の割合(counts.csv)。
  例: 主の版の 失敗のまま 15・通って 15(session_id で並べて random_state=0)。最後の厳しいテストの出力・後の呼び出し・後の人の発話・最後の
    エージェントの文・S' の最初のテストを読み、JUDGED に書いた。

使ったデータ
  data/derived/tool_calls_cond.parquet、veto_labels.parquet、turn_interrupts.parquet、self_merge_prs.csv、data/swe-chat/conversations.parquet・
  sessions.parquet(testfail の前半が読む)、data/derived/file_rework_sessions.csv・file_rework_items.parquet(file_rework.py の出力)

出力
  data/derived/nextsession_posctrl.csv         版 × 結果 × 比べ(cmp の列: もとの率・差・95% 区間・比・MDE・同等の最小幅)
  data/derived/nextsession_posctrl_counts.csv  件数・人と重なりの量
  data/derived/audit_samples/nextsession_posctrl_2026-12-07.csv  アンカーの例 30 件と読んだ判断

再現手順
  docker compose run --rm -T app python analyses/outcome/nextsession_posctrl.py(約 3 分、seed 0)
  前提: testfail_outcomes.py の入力、file_rework.py の出力。4 回流して 2 つの csv と例の csv が同じことを確かめた(置き換えの後)。

結果(2026-12-07、主の版。差は %ポイント、[ ] は人を単位の 95% 区間)
  件数: 厳しいテストのあるセッション 1,401(212 人)、最後が失敗 120・成功 1,281。主の版 失敗のまま 78・通って 1,260、厳しい版 39・1,153。
  アンカーの精度(例 15+15): 通って終わった 15/15 本当に通っていた(ただし後に 140〜1,647 回の呼び出しが続くものもある)。失敗のまま終わった:
    判定の誤り 1(「--- FAIL/ERROR lines ---」の見出し)、本当のテストの失敗 14。そのうち コードの失敗が終わりに残ったとはっきり読める 2、
    環境・調べの失敗(キーチェーン・古い DB・依存の未ビルド・ツールの有無の調べ)5、分類に当たらないテストの実行で後で直った 2、残ったか不明 5。
    → 「本当に落ちていた」は 14/15 だが、「直さずに残した」は 2/15(多く見て 7/15)。BBB4 の呼び出しの単位のアンカーほどきれいでない。
  (i) S' の最初のテストの失敗(45 対 841 組、115 人): 素 24.4% 対 18.0%、+6.5 [−6.3, +20.6](MDE 19)、人×リポジトリの中 −3.4 [−15.8, +9.3](33 対 269、23 人、
      MDE 18)、+大きさ −3.3 [−17.4, +11.6]。環境の失敗を除く・別のコマンドだけ でも同じ形(中 −1.3・−3.7)。
      S' の最初の厳しいテスト: 素 +26.4 [+5.2, +48.2]、中 +14.3 [−9.6, +35.9](22 対 172、16 人、MDE 33)。
  (ii) 手戻り(69 対 1,125 セッション、191 人): 後 14 日 素 +6.7 [−7.6, +20.2]、中 +10.1 [−4.1, +24.4](MDE 20)、+大きさ +12.7 [−8.1, +28.9](MDE 27)。
      S' の手戻り 素 +9.4 [−3.2, +21.8]、中 +9.3 [−4.8, +24.7]。行の割合はどれも区間が広い(MDE 100〜290%)。
  (iii) S' で直させた・中断して指示: 素 +5.0 [−5.3, +15.2]、中 +4.7 [−3.7, +12.5](MDE 12)。S' に拒否・中断: 中 −1.5 [−13.5, +8.4]。
  厳しい版(39 件)・ゆるい版(97〜108 件)も同じ形: どれも区間は 0 をまたぐ(ゆるい版の手戻り 中 +12.0 [+0.1, +24.5]、直させた 中 +9.1 [+0.1, +20.0] が
    ぎりぎり 0 の上。比べは版 3 × 結果 10 × 比べ 3 = 90 本あり、数本が 0 の上に出るのは偶然でありうる)。
  重なり: 失敗のまま終わった組で S' の最初のテストが同じコマンドだったのは 2.2%(1/45)、同じコマンドで失敗 0。S' の最初は多くビルド・lint・別のテスト
    なので、「残った失敗がそのまま次の最初のテストで落ちる」定義上の重なりは (i) の主の印にはほとんど入っていない(除いても +6.9・中 −3.7)。
    重なりが入りうるのは S' の最初の厳しいテストの版(素 +26)で、人×リポジトリの中では +14 [−10, +36] に下がる。
  読み:
    - 後のセッションの印は、確かめたアンカーでも差を出さない。ただし検出力が足りない: 失敗のまま終わったセッションは 78(人×リポジトリの中で比べに
      残るのは 33〜47 件・16〜30 人)で、MDE は 12〜33pt(もとの率の 60〜130%)。セッションの中の正の対照(+20pt、MDE 5〜7)と同じ大きさの差でも
      ここでは見逃しうる。→ 「後のセッションの印が鈍い」とも「対照が弱かっただけ」とも決められない。手戻りは向きが正(+7〜+13pt、比 1.3)、
      次のテストの失敗は人×リポジトリの中で 0 付近(区間の上 +9〜+12 で、素の +6.5 も中では消える)。
    - アンカーそのものが、セッションの単位では「直さずに残した」を 2/15 しか捉えない(環境の失敗・後で直ったものが混ざる)。セッションの終わりの
      テストの状態は、後の負債の強い原因として働く対照になっていない。
    - 直させた 対 黙って通した などの比べの「差なし」(MDE 6.8〜7.4pt)に、この結果で重みは足せない。
  注意: 例の読みは 1 人。セッションの終わりの状態はログに見えるテストの実行だけで決めた(CI・人の手のテストは見えない)。SFAIL の誤りの形(TASKLOG)は
    例から 1 つ足しただけで、残りの誤りの率は読んだ 15 件からしか分からない。
"""
import ast
import re
import warnings

warnings.filterwarnings("ignore", "This pattern is interpreted")

import numpy as np
import pandas as pd

B, SEED = 2000, 0
K_MDE = 1.959964 + 0.841621
pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 500)
pd.set_option("display.max_columns", 40)
pd.set_option("display.max_colwidth", 120)

# ---------------- 既存のスクリプトを写さずに使う ----------------
# (a) testfail_outcomes.py の前半(呼び出しの並び・テストの結果 T・セッションの表 ses・介入の印・S → S' の組 pairs)をそのまま exec
SRC_T = "analyses/outcome/testfail_outcomes.py"
src = open(SRC_T, encoding="utf-8").read()
M_END = 'P = pd.DataFrame(pairs, columns=["s", "s2"])'
assert src.count(M_END) == 1
src = src[:src.index(M_END) + len(M_END)]
# 決まった順にするための置き換え 2 つ(ファイルは書き換えない。exec する文字列だけ): testfail は tool_result が 2 行ある呼び出しで any_value を使い、
# 同じ並びの鍵の行(tool_call_id の重なり)の順を duckdb の読み順に任せるので、走らせるたびにアンカーが 1 セッション動いた(2026-12-07 に確かめた)
REPL = [("any_value(r.content) content", "min(r.content) content"),
        ("""from 'data/derived/tool_calls_cond.parquet' where not is_entireio\"\"\").df()""",
         """from 'data/derived/tool_calls_cond.parquet' where not is_entireio
                   order by session_id, timestamp, turn_number, tool_call_id, action, outcome, perm_mode, file_path, command\"\"\").df()""")]
for a, b in REPL:
    assert src.count(a) == 1, a
    src = src.replace(a, b)
G = {"__name__": "testfail_base"}
exec(compile(src, SRC_T, "exec"), G)
calls, T, ses, P0, con = G["calls"], G["T"], G["ses"], G["P"], G["con"]
FAIL_RE = G["FAIL_RE"]


# (b) file_rework_validity.py の reuse(ast で名前の付いた関数・代入だけを取り出して実行する道具)を ast で取り出す
def _reuse0(path, names):
    tree = ast.parse(open(path, encoding="utf-8").read())
    keep = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in names)
            or (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in n.targets))]
    assert {n.name if isinstance(n, ast.FunctionDef) else n.targets[0].id for n in keep} == set(names), (path, names)
    exec(compile(ast.Module(body=keep, type_ignores=[]), path, "exec"), globals())


_reuse0("analyses/outcome/file_rework_validity.py", ["reuse"])
reuse("analyses/outcome/file_rework_compare.py", ["cmp"])                                      # noqa: F821
reuse("analyses/outcome/within_session_posctrl.py", ["TESTCMD", "LINT", "SFAIL", "SPASS", "flat", "around"])  # noqa: F821
rng = np.random.default_rng(SEED)
OUT = []

# ---------------- アンカー: セッションの最後の厳しいテストの結果 ----------------
WS = re.compile(r"\s+")
T = T.copy()
T["command"], T["content"] = T.command.fillna(""), T.content.fillna("")
T["istest"] = [bool(TESTCMD.search(x)) and not LINT.search(x) for x in T.command]          # noqa: F821
# 例を読んで足した決まり(2026-12-07): bun のテストの中のログ「[ConcurrencyLimiter] Task 2 failed:」が SFAIL の「N failed」に当たり、
# 全部通ったテスト(1309 pass 0 fail)を失敗とした(最初の例 15 件中 6 件、すべて 1 人の 1 リポジトリ。同じ出力に「Item 3 failed」も)。
# 「大文字の語 + 数 + failed」のログの形(Task・Item・Job など)を消してから SFAIL を当てる
TASKLOG = re.compile(r"\b(Task|Item|Job|Worker|Attempt|Request|Batch|Chunk)\s+\d+ failed\b")
T["sfail0"] = T.istest & np.array([bool(SFAIL.search(x)) for x in T.content])                 # noqa: F821  BBB4 の判定のまま
T["sfail"] = T.istest & np.array([bool(SFAIL.search(TASKLOG.sub("", x))) for x in T.content])  # noqa: F821
T["spass"] = T.istest & (T.fail == 0) & np.array([bool(SPASS.search(x)) for x in T.content])  # noqa: F821
T["cmdn"] = [WS.sub(" ", x).strip() for x in T.command]
T = T.sort_values(["session_id", "idx", "tool_call_id"]).reset_index(drop=True)
print(f"テスト・ビルド {len(T)}: テストの実行 {int(T.istest.sum())}、厳しい失敗 {int(T.sfail.sum())}(直す前 {int(T.sfail0.sum())})・厳しい成功 {int(T.spass.sum())}", flush=True)
TC = T[T.sfail | T.spass]
last = TC.groupby("session_id").last()[["idx", "tool_call_id", "sfail", "cmdn", "ts"]].rename(
    columns={"idx": "l_idx", "tool_call_id": "l_tc", "sfail": "l_fail", "cmdn": "l_cmd", "ts": "l_ts"})
Tl = T.merge(last[["l_idx"]], left_on="session_id", right_index=True)
aft = Tl[Tl.idx > Tl.l_idx]
last["later_clean"] = aft[aft.fail == 0].groupby("session_id").size().reindex(last.index).fillna(0) > 0
last["later_fail"] = aft[aft.fail == 1].groupby("session_id").size().reindex(last.index).fillna(0) > 0
last["later_clean_t"] = aft[(aft.fail == 0) & aft.istest].groupby("session_id").size().reindex(last.index).fillna(0) > 0
last["later_fail_t"] = aft[(aft.fail == 1) & aft.istest].groupby("session_id").size().reindex(last.index).fillna(0) > 0
last["n_sfail"] = T[T.sfail].groupby("session_id").size().reindex(last.index).fillna(0)
A = ses.join(last, how="inner")
A = A[A.user_id.notna() & A.repo.notna()].copy()
A["calls_after"] = A.n_call - 1 - A.l_idx
# 主: 失敗のまま終わった = 最後の厳しいテストが失敗で、その後に通ったテストの実行(TESTCMD・FAIL_RE なし)が無い。通って終わった = 最後が成功で、その後に失敗したテストの実行が無い
# 厳しい版: 後のテスト・ビルド(ビルド・lint も含む)全部で同じ条件。ゆるい版: 最後の厳しいテストの結果だけ
A["g_main"] = np.where(A.l_fail & ~A.later_clean_t, 1, np.where(~A.l_fail & ~A.later_fail_t, 0, np.nan))
A["g_strict"] = np.where(A.l_fail & ~A.later_clean, 1, np.where(~A.l_fail & ~A.later_fail, 0, np.nan))
A["g_loose"] = A.l_fail.astype(int)
print(f"最後の厳しいテストがあるセッション {len(A)}(人 {A.user_id.nunique()}): 失敗 {int(A.l_fail.sum())}・成功 {int((~A.l_fail).sum())}; "
      f"主の版 失敗のまま {int((A.g_main == 1).sum())}・通って終わった {int((A.g_main == 0).sum())}; 厳しい版 {int((A.g_strict == 1).sum())}・{int((A.g_strict == 0).sum())}", flush=True)

# ---------------- 組と結果 ----------------
first_any = T.groupby("session_id").first()[["cmdn", "content", "tool_call_id"]].rename(columns={"cmdn": "f_cmd", "content": "f_out", "tool_call_id": "f_tc"})
first_strict = TC.groupby("session_id").first()[["sfail"]].rename(columns={"sfail": "f_sfail"})
P = P0[P0.s.isin(A.index)].copy()
P = P.join(A[["user_id", "repo", "n_call", "n_test", "n_edit", "g_main", "g_strict", "g_loose", "l_cmd", "l_tc", "en"]], on="s")
P = P.join(ses[["st", "n_test", "first_fail", "first_env", "fix", "clean", "n_notok"]].add_suffix("_N"), on="s2")
P = P.join(first_any, on="s2").join(first_strict, on="s2")
P["gap_days"] = (P.st_N - P.en).dt.total_seconds() / 86400
P["ur"] = P.user_id + "::" + P.repo
P = P.sort_values(["user_id", "repo", "s"]).reset_index(drop=True)
P["cb"] = pd.qcut(P.n_call.rank(method="first"), 3, labels=False).astype(str)
P["tb"] = pd.cut(P.n_test, [-1, 0, 3, 1e9], labels=["0", "1-3", "4+"]).astype(str)
P["st_size"] = P.ur + "|" + P.cb + "|" + P.tb
P["one"] = "all"
hasT = P.n_test_N > 0
P["y_first"] = np.where(hasT, P.first_fail_N, np.nan)
P["y_code"] = np.where(hasT, (P.first_fail_N == 1) & (P.first_env_N != 1), np.nan).astype(float)
P["y_strict"] = P.f_sfail.astype(float)  # S' の最初の厳しいテスト(失敗/成功)が失敗。厳しいテストの無い S' は NaN
P["same_cmd"] = np.where(hasT, P.f_cmd == P.l_cmd, np.nan)
P["y_first_diff"] = np.where(hasT & (P.f_cmd != P.l_cmd), P.first_fail_N, np.nan)  # S' の最初のテストが S の最後のテストと別のコマンドの組だけ
P["y_fix"] = P.fix_N.astype(float)
P["y_notclean"] = (~P.clean_N.astype(bool)).astype(float)
print(f"S → S' の組(アンカーあり){len(P)}、S' にテストあり {int(hasT.sum())}", flush=True)

# ファイル単位の手戻り(file_rework.py の出力)
FR = pd.read_csv("data/derived/file_rework_sessions.csv")
for c in ["window_ok", "has_next"]:
    FR[c] = FR[c].astype(bool)
FR = FR[FR.window_ok & (FR.n_surv > 0)][["session_id", "n_edit", "n_surv", "n_rw", "any_rw", "has_next"]].rename(columns={"n_edit": "fr_edit"})
items = pd.read_parquet("data/derived/file_rework_items.parquet", columns=["session_id", "kind", "rem_session"])
rw = items[items.kind == "手戻り"].groupby(["session_id", "rem_session"]).size().rename("n_rw_next").reset_index()
del items
D = A.reset_index().rename(columns={"index": "session_id"}).merge(FR, on="session_id")
D = D.merge(P0.rename(columns={"s": "session_id"}), on="session_id", how="left")
D = D.merge(rw.rename(columns={"rem_session": "s2"}), on=["session_id", "s2"], how="left")
D["n_rw_next"] = D.n_rw_next.fillna(0)
D["any_rw_next"] = np.where(D.s2.notna(), (D.n_rw_next > 0).astype(float), np.nan)
D["ur"] = D.user_id + "::" + D.repo
D = D.sort_values("session_id").reset_index(drop=True)
D["eb"] = pd.qcut(D.fr_edit.rank(method="first"), 4, labels=False).astype(str)
D["lb"] = pd.qcut(D.n_surv.rank(method="first"), 3, labels=False).astype(str)
D["st_size"] = D.ur + "|" + D.eb + "|" + D.lb
D["one"] = "all"
print(f"手戻りの母数(観測窓あり・生き残った行あり・アンカーあり){len(D)}", flush=True)

# ---------------- 比べ ----------------
CMPS = [("素", "one"), ("人×リポジトリの中", "ur"), ("人×リポジトリ×大きさ", "st_size")]
OUTS_P = [("y_first", "(i) 次のセッションの最初のテスト・ビルドの失敗(FAIL_RE)"),
          ("y_code", "(i) 同・環境の失敗(ENV_RE)を除く"),
          ("y_first_diff", "(i) 同・S の最後のテストと別のコマンドの組だけ(重なりを除く)"),
          ("y_strict", "(i) 次のセッションの最初の厳しいテストの失敗"),
          ("y_fix", "(iii) 次のセッションで直させた・中断して指示"),
          ("y_notclean", "(iii) 次のセッションに拒否・中断・止めがある")]
OUTS_D = [("any_rw", None, 100, "%", "(ii) 手戻りを受けたか(後 14 日のセッション)"),
          ("n_rw", "n_surv", 1000, "‰", "(ii) 生き残った行のうち手戻りの割合(後 14 日)"),
          ("any_rw_next", None, 100, "%", "(ii) 次のセッションの手戻りを受けたか"),
          ("n_rw_next", "n_surv", 1000, "‰", "(ii) 生き残った行のうち次のセッションの手戻りの割合")]
CNT = []
for gv, gl in [("g_main", "主(後に通ったテストの実行なし)"), ("g_strict", "厳しい(後に通ったテスト・ビルドなし)"), ("g_loose", "ゆるい(最後の厳しいテストだけ)")]:
    d = P[P[gv].notna()].copy()
    d["g"] = d[gv].astype(int)
    for y, lab in OUTS_P:
        for cn, stc in CMPS:
            cmp(d, y, "g", stc, "user_id", gl, lab, cn)  # noqa: F821
    dd = D[D[gv].notna()].copy()
    dd["g"] = dd[gv].astype(int)
    for y, nc, sc_, u, lab in OUTS_D:
        for cn, stc in CMPS:
            cmp(dd, y, "g", stc, "user_id", gl, lab, cn, sc_, u, nc)  # noqa: F821
    for nm, x in [("組(全部)", d), ("組(S' にテストあり)", d[d.n_test_N > 0]), ("手戻りの母数", dd)]:
        CNT.append(dict(版=gl, 母数=nm, 単位_1=int((x.g == 1).sum()), 単位_0=int((x.g == 0).sum()), 人=x.user_id.nunique(),
                        人_1=x[x.g == 1].user_id.nunique(), 人リポ=x.ur.nunique()))
    # 重なり: 失敗のまま終わった組で、次のセッションの最初のテストが同じコマンドか
    t1 = d[(d.n_test_N > 0)]
    for gg in (1, 0):
        x = t1[t1.g == gg]
        CNT.append(dict(版=gl, 母数=f"重なり g={gg}", 単位_1=len(x), 同じコマンド=float(x.same_cmd.mean()),
                        最初の失敗=float(x.y_first.mean()), 同じコマンドで失敗=float(((x.same_cmd == 1) & (x.y_first == 1)).mean()),
                        日数の中央値=float(x.gap_days.median())))
R = pd.DataFrame(OUT)
R.to_csv("data/derived/nextsession_posctrl.csv", index=False)
C = pd.DataFrame(CNT)
C.to_csv("data/derived/nextsession_posctrl_counts.csv", index=False)
print(C.round(3).to_string(index=False))
print(R[["節", "比べ", "版", "単位_1", "単位_0", "人", "もとの率", "差", "lo95", "hi95", "比", "MDE", "MDE相対"]].round(2).to_string(index=False))

# ---------------- アンカーの例 ----------------
AUD = "data/derived/audit_samples/nextsession_posctrl_2026-12-07.csv"
Am = A[A.g_main.notna()].sort_index()
smp = pd.concat([Am[Am.g_main == 1].sample(15, random_state=0).assign(種類="失敗のまま終わった"),
                 Am[Am.g_main == 0].sample(15, random_state=0).assign(種類="通って終わった")])
sids = sorted(smp.index)
ql = ",".join("'" + s + "'" for s in sids)
txt = con.sql(f"""select session_id, timestamp ts, turn_type, content from 'data/swe-chat/conversations.parquet'
                  where session_id in ({ql}) and turn_type in ('user_prompt', 'assistant_response') and content is not null
                  order by session_id, timestamp, turn_type""").df()
txt["ts"] = pd.to_datetime(txt.ts, utc=True)
TT = T.set_index("tool_call_id")
nxt = P0.set_index("s").s2
arows = []
for sid, x in smp.iterrows():
    out = TT.content[x.l_tc]
    out = out.iloc[0] if isinstance(out, pd.Series) else out
    rx = SFAIL if x.種類 == "失敗のまま終わった" else SPASS  # noqa: F821
    after = calls[(calls.session_id == sid) & (calls.idx > x.l_idx)]
    tt = txt[txt.session_id == sid]
    up = tt[(tt.turn_type == "user_prompt") & (tt.ts > x.l_ts)]
    ar = tt[tt.turn_type == "assistant_response"]
    s2 = nxt.get(sid)
    f2 = T[T.session_id == s2].head(1) if isinstance(s2, str) else T.iloc[:0]
    arows.append(dict(種類=x.種類, session_id=sid, 最後のテスト=x.l_tc, コマンド=flat(x.l_cmd, 200), 出力=around(out, rx),  # noqa: F821
                      後の呼び出し数=int(x.calls_after), 後の行為=" ".join(after.action.astype(str).head(30)),
                      後の人の発話=" || ".join(flat(c, 200) for c in up.content.head(4)),  # noqa: F821
                      最後のエージェントの文=flat(ar.content.iloc[-1] if len(ar) else "", 500),  # noqa: F821
                      次のセッション=s2 if isinstance(s2, str) else "",
                      次の最初のテスト=flat(f2.command.iloc[0], 150) if len(f2) else "",  # noqa: F821
                      次の最初のテストの出力=flat(f2.content.iloc[0][-300:], 300) if len(f2) else "",  # noqa: F821
                      次の最初の失敗=int(f2.fail.iloc[0]) if len(f2) else np.nan))
aud = pd.DataFrame(arows)
# 読んだ判断(2026-12-07、TASKLOG の決まりを足した後の例)。読み = アンカーの判定(失敗/成功)が正しいか + 失敗のまま終わった側は「その失敗がセッションの終わりに残ったか」
_L, _F, _E, _T, _U, _OK, _NG = "正しい・残った", "正しい・後で直った(見落とし)", "正しい・環境/調べの失敗", "正しい・わざと(TDD の RED)", "正しい・残ったか不明", "正しい", "誤り"
JUDGED = {
    # 失敗のまま終わった 15 件: 判定の誤り 1(fc2c23fc)。本当のテストの失敗 14 のうち、コードの失敗が残ったとはっきり読めるのは 3、
    #   環境・調べの失敗 3、わざとの RED 1、後で直った(分類に当たらないテストの実行で)2、残ったか分からない 5
    "a5c572c5-a567-4da7-875e-979922a0eb76": (_L, "go test の FAIL(RLS のマイグレーション版)。後で依存の更新を出し、最後の文で「関係の無いテスト 1 件」と置いた"),
    "fc2c23fc-b044-40fc-ba0f-293993e1ba25": (_NG, "「--- FAIL/ERROR lines ---」という見出しに ^\\s*--- FAIL が当たった。中身は 12 passed, 0 failed"),
    "d8595691-8e54-4f3b-9d3c-e4e6c0e88193": (_U, "go test の FAIL(404 のはずが 422)。後に 419 回の呼び出し(PR・CI の確認・修正の commit)。直ったかはログから分からない"),
    "c0e426ff-e531-4359-804a-2f234e9e87e7": (_U, "node --test で 1 fail。後で編集とテスト・ビルド 2 回(分類に当たらない)の後に commit。直ったか不明"),
    "6f20edb1-052e-41e1-8432-daacda478b82": (_F, "vitest の結合テスト(外の API)の FAIL。後で CI の失敗を直し、最後の文で「All 56 tests pass」"),
    "4f882086-d755-4ab3-9219-f2e12670cc50": (_F, "1 件の panic の直後に編集・テスト・commit。後で release まで済ませた(直した後のテストは grep の出力で分類に当たらない)"),
    "f15b2d84-2270-48d9-8384-6b0f1affefdb": (_E, "結合テストの login がキーチェーンへの保存で失敗(環境)。後で別の e2e の準備に移った"),
    "663ded39-44ae-49ad-b87b-f75916778180": (_E, "「rtk go があるか」の調べのコマンドで build failed。コードの失敗ではない"),
    "9b0c44bf-9cf5-4279-ae93-73914a85f7a0": (_L, "playwright の e2e 8 failed のまま、シェーダーの作業に移って commit。e2e は直していない(サーバーが要るテストかもしれない)"),
    "f585e6e9-7dc1-4135-a4dc-9021adb21c96": (_U, "playwright 1 failed。後に 187 回(読む・編集・run)。最後の文は「All work is done」。直ったか不明"),
    "4fed214b-9670-4f05-90fa-da5cebefe50f": (_U, "vitest のファイル 1 つが読み込みで失敗(lingui の macro)。後で react doctor の直し・テスト・ビルド・commit。直ったか不明"),
    "da5cbc7b-5382-44b2-a9ed-f9d776ee6ca4": (_E, "database-postgres のテスト 2 ファイルが testcontainers の起動で失敗(環境)。後で TS のエラーと CI を直して push"),
    "14a45378-1161-463e-835c-10d1824b6c22": (_L, "go の benchmark の FAIL。直しの途中(編集・テスト)で人が止めてセッションが終わった"),
    "8c43d931-02aa-445e-8934-683d2230614b": (_T, "TDD の RED を書いて終わり(最後の文「TDD red phase is complete」)。次のセッションで同じテストを通した"),
    "8f9fec62-c9b1-437a-bf89-6900771bfbfd": (_U, "vitest 1 failed(ホームの文言)。後で編集・commit・PR・テスト・ビルド(分類に当たらない)。直ったか不明"),
    # 通って終わった 15 件: 15 件とも最後の厳しいテストは本当に通っている。ただし後に呼び出しの多いもの(140・179・443 回)があり、
    #   「セッションの終わりに通った状態」とまでは言えないものがある
    "00ef4afd-87f5-4f84-908b-60302e7f879a": (_OK, "vitest 64 passed。後に 34 回(PR・調べ)"),
    "59294466-bbe3-43a0-8de0-b4a62f17d726": (_OK, "cargo test ok(87 passed)。後に merge まで"),
    "09f8495d-f009-40fc-8117-ba7c7ea23002": (_OK, "cargo test 240 passed。後は commit・push だけ"),
    "c4eaab7c-2442-4244-aea0-55099028299b": (_OK, "playwright 16 passed。後に別の小さな変更と test_build 2 回"),
    "24e065d4-a2a8-48a8-9f9b-d70f276ac800": (_OK, "go test ok。後は git の読みだけ"),
    "0320cd90-509a-4916-8b0b-9d383f27cb89": (_OK, "cargo test 226 passed。後は commit・PR"),
    "435c488a-448a-40e2-bf40-755baf09b76d": (_OK, "mocha 143 passing。最後の呼び出し"),
    "97863513-04a8-47d6-b1ca-9512f2a6c2cc": (_OK, "vitest 339 passed。後に 140 回(読む・計画)"),
    "6f9074ce-3112-4b50-822c-f6f05aef98a1": (_OK, "vitest 155 passed。後は commit"),
    "c9ce9215-d1ba-4965-83fd-eba9b611dad2": (_OK, "go test PASS(grep で絞った出力)。後に 443 回(PR の直し・test_build)"),
    "e91c6ba9-a9cd-4e77-8aa1-f9b8023dcfe4": (_OK, "go test ok。後に 66 回(テーマの切り替えの作業)"),
    "dddd31e6-ea65-46b6-b666-0e092ed18c1c": (_OK, "make test の PASS。後は commit・PR"),
    "b8604598-b535-45ad-bd70-e7cc88f3ed76": (_OK, "cargo test 1 passed。後に 179 回(編集・ビルド・テストの再起動の途中で終わり)"),
    "80bcc7be-ba2a-4ba6-9982-ed61a0f6d010": (_OK, "go test PASS(再現のテスト)。後で直して push"),
    "d7d2b32f-b704-4791-8c78-182de21cc2c6": (_OK, "jest 87 passed。後に 51 回(版の更新・deploy)"),
    # 決まった順に直した後(主の版 78 対 1,260)に例が入れ替わった分を読み足した(2026-12-07)
    "af03813b-aac6-4f96-8512-ae01cc818643": (_U, "go test の FAIL(500 が返る)。後に 104 回、別の作業(データの移し・削除の確認画面)へ。直ったか不明"),
    "5d49dd21-be82-4960-8948-9942c0acbb40": (_F, "vitest 1 failed と型のエラー。後で編集とテスト・ビルド多数、PR が承認された"),
    "dea54a12-b752-4962-914f-6ff2d110bf79": (_E, "結合テストの login がキーチェーンへの保存で失敗(環境、f15b2d84 と同じ失敗)"),
    "f8e3c099-0144-4558-bab6-31a6e2e311d8": (_E, "4 ファイルとも読み込みで失敗(Tests no tests、依存のパッケージが未ビルド)。後で pkg_install・テスト・ビルド"),
    "cc0f3de4-3b06-47d4-bc8e-3752f9786504": (_U, "vitest 1 failed。後に 59 回、prod へ deploy して終わり。直ったか不明"),
    "852e25ce-af5a-40ac-af18-884b375cb3a3": (_E, "playwright の e2e が古い手元の DB で失敗。後で DB を作り直した(環境)"),
    "de507b3e-049a-4080-b779-8c048e657d88": (_E, "結合テストの login がキーチェーンへの保存で失敗(環境)"),
    "0d4c4262-2100-4779-8745-e855e0a78208": (_F, "テストを先に書いて落ちた後に実装。最後の文「full internal/sem suite green」"),
    "c52ee385-5ec5-464a-91ae-a39a0cbdf230": (_U, "cargo test でスキーマのファイルが古いと FAILED。後に 48 回(PR・release)。次のセッションのテストは通った"),
    "63d8909b-820f-49f1-a229-8f5f7e106c70": (_OK, "pytest 323 passed。後に 18 回(PR・編集)"),
    "c4ea0e6d-7955-4a48-8604-dcc7aba6c9a5": (_OK, "vitest 256 passed。後に編集とテスト・ビルド 2 回・PR"),
    "684086c4-e108-4d47-9241-9485eee9b4d1": (_OK, "vitest 324 passed。後に編集・commit・CI 緑"),
    "4ccf92be-c970-463b-8cb3-d5463dd72401": (_OK, "vitest 17 passed。後は push"),
    "747e2120-2b75-48b3-b04c-4522e28a71d9": (_OK, "cargo test ok 15 passed。最後"),
    "7b2777b1-8075-41f4-a62a-cbfc1b76c01b": (_OK, "go test ok。後で commit・push"),
    "e881e63d-9677-4746-ab80-2d6c6e5c6a61": (_OK, "cargo test ok 2 passed。後に編集 7 回(テストされていない)"),
    "b8546e7c-0c8e-402c-b6cc-6720612adcfc": (_OK, "vitest 489 passed。後に 1,647 回(終わりの状態とは言えない)"),
    "5e1505c6-ca65-4ec6-a79d-3341c10333a4": (_OK, "cargo test ok 34 passed。後で commit・PR"),
    "93adcf74-57d9-40da-8528-f684c0bbf6aa": (_OK, "cargo test ok 225 passed。後で push・小さな直し"),
}
aud["読み"] = aud.session_id.map(lambda s: JUDGED.get(s, ("", ""))[0])
aud["注"] = aud.session_id.map(lambda s: JUDGED.get(s, ("", ""))[1])
aud.to_csv(AUD, index=False)
print(f"例 {len(aud)} 件のうち読んだ判断のあるもの {int((aud.読み != '').sum())}", flush=True)
print(aud.groupby("種類").読み.value_counts().to_string())
pd.set_option("display.max_colwidth", 600)
for r in aud.itertuples():
    print(f"\n### [{r.種類}] {r.session_id} | CMD: {r.コマンド}\n  OUT: {r.出力}\n  AFTER({r.後の呼び出し数}): {r.後の行為}\n"
          f"  USER: {r.後の人の発話}\n  LAST: {r.最後のエージェントの文}\n  NEXT: {r.次のセッション} | {r.次の最初のテスト} | fail={r.次の最初の失敗} | {r.次の最初のテストの出力}")

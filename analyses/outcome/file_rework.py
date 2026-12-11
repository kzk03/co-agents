"""UUU3: 気づきに頼らない、もっと細かい結果の印「ファイル単位の手戻り」を作り、人のやり方と後の結果の比べをやり直す。

背景
  practice_vs_debt.py・testfail_outcomes.py・outcome_power.py・required_n.py では、人のやり方(止めて直させた/黙って通した、確認画面のモード/auto、
  merge を人が持つ/任せる)と後の結果(負債 debt_strict、次のセッションの最初のテストの失敗)の差は「決められない」だった。負債の印は commit の件名頼みで
  人の気づきに左右され件数も少ない。テストの失敗は件数が足りない。ここでは、エージェント自身の後の編集で、前にエージェントが足した行が直された・
  消された跡(ファイル単位の手戻り)を結果にする。commit の件名にも人の発話にも頼らない。

何をしたか
  (0) 書き込みの取り出し: tool_calls_cond.parquet の action='file_edit'・outcome='ok'・is_entireio でない呼び出し(Edit・MultiEdit・Write)の
      tool_use の入力(conversations.parquet の tool_input_json。agent='Claude Code')。tool_result が <tool_use_error> で始まるもの(読んでいない・
      置き換え先が無い等で実際には書かれなかった)は除く。呼び出しの順はセッションごとに (timestamp, turn_number, tool_call_id)(testfail と同じ)。
      行の正規化: 空白の並びを 1 つにして両端を切る。10 文字未満・英数字(Unicode の文字・数字)を含まない行は捨てる。
      ファイルの鍵: 人 × リポジトリ(セッションの repo_id の最頻、小文字)× 相対パス。相対パスは .claude/worktrees/<名>/・.worktrees/<名>/・
      <名>.worktrees/<名>/ を落とし、リポジトリ名(repo_id の / の後)と同じディレクトリが道の中にあれば、その最初のものより後ろ。無ければ絶対パスのまま。
      ~/.claude/・/tmp/・/private/tmp/・/var/folders/ の下(計画のメモ・一時ファイル)は除く。文書(.md・.mdx・.txt・.rst・.adoc・.org)と、
      パスに伏せ字 REDACTED を含むもの(別のファイルが同じ名前に潰れうる)も除く(どちらも下の「判定の精度」で読んだ例から足した決まり)。
  (1) 行の出来事: Edit(MultiEdit は edits ごと)で new_string にあって old_string に無い行 = 足した、old_string にあって new_string に無い行 = 消した。
      ただし消した行の空白を全部除いた文字列が、同じ呼び出しの new_string の空白を全部除いた文字列の中にある場合は整形(行の折り返し・結合・字下げ)
      として消したに数えない。Write は content の全行を足した。Write はファイル全体を書くので、それより前にこのファイルに足された行のうち
      content に無い行(空白を除いて content の中にも無い)を「消した」とする(生きていない行の消しは (2) で何もしない)。
  (2) 行の持ち主と行方(鍵 × 行 ごとに時刻の順に状態を追う):
      生きていない行を足す → 新しい「足した行」(持ち主 = そのセッション)。生きている行をまた足す(Write の再掲など)→ 何もしない(持ち主は変えない)。
      生きている行を消す → その足した行の消し。生きていない行を消す(ログより前からあった行・2 つ目の同じ行)→ 何もしない。
      移動の扱い: 消したセッションが、そのセッションの中で同じ行を同じファイルにまた足したら、消しを取り消す(行は生きたまま)。
        同じ人×リポジトリの別のファイルに同じセッションで足していたら、ファイルをまたぐ移動として「移動」に分ける(手戻りに数えない)。
      手戻り(セッションをまたぐ) = 消したのが持ち主と別のセッション S2 で、S2 の始まりが持ち主 S の始まりより後、消しの時刻が S の終わりから 14 日以内。
      その場の書き直し(セッションの中) = 持ち主のセッションが自分で消した(別に数える)。並行のセッション(S2 が S より前に始まった)の消しは別に数える。
  (3) セッションの結果(S を単位): S が足した行のうち S の終わりまで生き残った行(n_surv)、そのうち後のセッションで手戻りになった行(n_rw)、
      手戻りを受けたか(any_rw = n_rw > 0)、その場の書き直し(n_within)。観測窓: S の終わり + 14 日 がデータの最後(2026-09-04)より前のセッションだけ。
      「後がある」セッション = 同じ人×リポジトリで S の後 14 日以内に始まり、ok の Edit がある別のセッションがある(手戻りが起こりうる)。
  (4) 判定の精度: 手戻りに当たった足した行 20 件と、当たらなかった足した行(後 14 日以内に同じファイルを別のセッションが Edit した行に限る)20 件を
      item_id で並べてから random_state=0 で抜き、前後の編集を読んで判断した(JUDGED、data/derived/audit_samples/file_rework_2026-12-07.csv)。
  (5) 人のやり方の比べ(セッション S を単位。outcome_power.py の cmp を写し、件数 n と和 y の行を取れるように広げた):
      印は testfail_outcomes.py と同じ作り方(写した): 直させた = veto_labels の '直させた' か turn_interrupts の「中断して指示」、
      黙って通した = 拒否・中断・veto・turn_interrupts が無い、モード = perm_mode の最頻(default・acceptEdits → 画面、auto・bypassPermissions・dontAsk → auto系)、
      merge の型 = self_merge_prs.csv の PR 6 本以上・前半の human_merged ≥0.8 人が持つ・≤0.2 任せる(セッションの repo か sessions.repo_id で照合)。
      結果 2 つ: (a) 手戻りを受けたか(セッション 1 票、%)、(b) 生き残った行のうち手戻りの割合(行、セッションを人で束ねる、‰)。
      直させた 対 黙って通した: 素 / 人×リポジトリの中 / 人×リポジトリ × 編集数 4 分位 × 生き残った行数 3 分位。
      画面 対 auto系: 両方のモードの人・素 / 同じ人の中 / 人×リポジトリの中。
      merge: 素 / 編集数 4 分位 × 行数 3 分位(merge の型はリポジトリで決まるので人の中の比べはできない)。
      主は全セッション(観測窓あり・生き残った行 ≥1)、感度は「後がある」セッションだけ。
      区間は人を単位の bootstrap 2000 回(numpy default_rng(0)、比べごとに順に引く)。MDE = (1.96 + 0.84) × SE、相対 = MDE / もとの率。
  (6) 正の対照: 通った git_commit を、同じセッションでその前の最後のテスト・ビルドの結果で分ける(失敗のまま 1 / 通ってから 0、テスト無しは除く。
      FAIL_RE は practice_vs_debt.py の写し)。その commit の書き込み = 同じセッションで前の commit(無ければセッションの始まり)の後からこの commit までに
      足され、commit の時点で生きていた行。結果: その行の後のセッションでの手戻り(commit 1 票の二値、行の割合)と、参考に同じセッションの commit の後の書き直し。
      素 と 人×リポジトリの中。
  (7) 前の印との比べ: outcome_power.csv の対応する行(負債・次のセッションのテスト失敗)と並べ、required_n.py と同じ考え方で
      もとの率の 25%・50% の差を検出力 80% で測るのに要る人数(今の人数 × (MDE 相対 / 目標)^2)を出す。

使ったデータ
  data/swe-chat/conversations.parquet(tool_use の tool_input_json、tool_result の先頭)、data/derived/tool_calls_cond.parquet、
  data/derived/veto_labels.parquet、data/derived/turn_interrupts.parquet、data/derived/self_merge_prs.csv、data/swe-chat/sessions.parquet、
  data/derived/outcome_power.csv(前の印の比べ)

出力
  data/derived/file_rework_items.parquet    足した行 1 行 1 件(鍵・行・持ち主・行方)
  data/derived/file_rework_sessions.csv     セッションの結果とやり方の印
  data/derived/file_rework.csv              (5)(6) の比べ(もとの率・差と区間・比・MDE・同等の最小幅)
  data/derived/file_rework_power.csv        (7) 新しい印と前の印の MDE 相対・要る人数の並べ
  data/derived/file_rework_pos.csv          (6) 正の対照の commit 1 行 1 件
  data/derived/audit_samples/file_rework_2026-12-07.csv  (4) 読んだ例と判断

再現手順
  docker compose run --rm -T app python analyses/outcome/file_rework.py(約 4 分)
  docker compose run --rm -T app python analyses/outcome/file_rework_compare.py(約 10 分。(4)〜(7)、2 本目)
  前提: tool_calls_cond・veto_labels・turn_interrupts・self_merge_prs、outcome_power.py の出力。seed 0。

結果(2026-12-07。差の [ ] は人を単位の 95% 区間、MDE は検出力 80%・両側 5%、「同等の最小幅」は 90% 区間が収まる ±幅 ÷ もとの率)
  印の件数: 書き込みの呼び出し 223,699(失敗 6,821 を除く。文書 44,092・一時ファイル等 13,028・伏せ字 666 の呼び出しを除く)、足した行 2,148,201。
    行方: 生きている 1,915,372、その場の書き直し 149,067、セッションをまたぐ手戻り 52,268、移動 22,107、14 日より後 8,385、並行のセッション 1,002。
    観測窓あり・生き残った行のあるセッション 6,993(503 人): 手戻りを受けた 32.0%(後がある 6,304 の中 35.5%)、生き残った行のうち手戻り 27.1‰、
    その場の書き直しがある 53.7%。前の印(負債 debt_strict はもと 3〜5%・数百件、次のセッションのテスト失敗は 3,055 組)に比べ件数は 1 桁多い。
  判定の精度(読んだ例、audit_samples/file_rework_2026-12-07.csv): 決まりを 2 回直した。
    1 回目(文書あり・Write の消しなし): 手戻り 20 件中 5 件が文書(計画の書き換え・TODO のチェック)、当たらなかった 20 件中 3 件は後の Write で
      ファイルごと書き直されて行が消えていた見落とし → 文書を除き、Write の消しを足した。
    2 回目: 手戻り 20 件中 3 件が伏せ字 REDACTED のパス(別のファイルが同じ鍵に潰れる。1 件は明らかな誤り)→ 伏せ字のパスを除いた。他の 17 件は正しい。
    最後(この版): 手戻り 20 件中 正しい 18・不明 2(同じ行がファイルに複数ある・別のファイルへの移動かもしれない)・誤り 0。
      当たらなかった 20 件中 20 件は、後 14 日以内の別のセッションの Edit・Write が行に触れていないか、行を残していた。
      ただしエージェントの Bash(sed など)や人の手による書き換えはログに見えないので、見落としの率はこの読みでは測れない。
  (5) 人のやり方の比べ(全セッション。後があるセッションだけでも同じ形):
    手戻りを受けたか(セッションの二値)はセッションの大きさに強く左右される(足した行が多いほど当たりやすい)。大きさをそろえないと差が出て、そろえると消える。
    直させた 対 黙って通した: 素 +12.7pt [+7.3, +17.9]、人×リポジトリの中 +14.2 [+9.5, +18.7](どちらも直させた方が多い)→ 作業の大きさ(編集数 4 分位 ×
      生き残った行数 3 分位)もそろえると もと 38.6% に +2.8 [−1.8, +7.6]、比 1.07 [0.95, 1.21]、MDE 6.8pt(相対 18%)、同等の最小幅 ±18%(136 人)
      → ±25% の同等性が立つ最初の比べ(前の印では 0/75)。行の割合では もと 25.8‰ に +6.5‰ [−5.7, +16.5]、MDE 61%。
    確認画面 対 auto系(両方のモードの 38 人): 同じ人の中 −7.7pt [−15.2, −0.8](画面の方が少ない)だが、同じ人 × 作業の大きさでは もと 31.8% に
      +4.7 [−5.9, +11.4]、比 1.15 [0.87, 1.50]、MDE 38%(28 人)。行の割合は 同じ人の中 +14.7‰ [−0.2, +29.1](もと 24.0‰、MDE 90%)。
    merge 人が持つ 対 任せる(27 対 14 リポジトリ、59 人、両方を持つ人 0): 素 −19.9pt [−31.8, −4.1] → 編集数×行数の層 −8.8 [−21.2, +7.6]、MDE 50%。
      行の割合 −3.1‰ [−12.4, +9.6](もと 15.2‰、MDE 114%)。
  (6) 正の対照(テストが落ちたまま commit 416 対 通ってから commit 6,168、314 人): 後のセッションの手戻りは 素 −1.0pt [−5.7, +4.1]、
    人×リポジトリの中 +0.1 [−3.8, +3.5](もと 18.4%、比 1.00 [0.79, 1.20]、MDE 28%、同等の最小幅 ±17%)、行の割合 −0.2‰ [−7.0, +7.4]。
    参考の同じセッションの commit の後の書き直しも −0.8 [−6.1, +4.9]。→ この印は正の対照で差を出さない。落ちたまま commit した書き込みが後で
    より多く直される形は見えず(±20% の差まで否定)、この対で差があるという前提か、この印が「質」を拾うという読みのどちらかが成り立たない。
    前の印でも、気づきに頼らない次のセッションのテスト失敗は人×リポジトリの中で 0 だった(outcome_power.py)。
  (7) 前の印との検出力(file_rework_power.csv、MDE 相対、25% の差を測るのに要る人数):
    直させた: 負債 72%(614 人)・次のテスト失敗 35%(215 人)→ 手戻りの二値 23%(170 人)、作業の大きさもそろえて 18%(67 人。今 136 人で足りる)。
    画面: 負債 109%・次のテスト失敗 67〜108%(410〜1,004 人)→ 手戻りの二値 30〜38%(55〜66 人。今 28〜38 人)。
    merge: 負債 190〜303%(1,550〜1,600 人)・次のテスト失敗 93〜97%(650〜700 人)→ 手戻りの二値 47〜50%(200〜230 人。今 59 人)。
    行の割合はどれも MDE 50〜165% で二値より鈍い(少数のセッションの大きな書き直しに引っ張られる)。
  言えること: ファイル単位の手戻り(二値)は件数が多く、前の印より検出できる差(相対 MDE)が 1.5〜6 倍小さい。直させた 対 黙って通した は作業の大きさをそろえると
    ±18% の範囲で差が無い。言えないこと: この印が書き込みの質を測ること(正の対照で差が出ない)。セッションの大きさが印の大半を決めるので、
    大きさをそろえない比べは読めない。エージェントの Bash による書き換えと人の手の編集は数えていない。
"""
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
pd.set_option("display.max_colwidth", 80)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
rng = np.random.default_rng(SEED)

# ---------------- 呼び出しとセッション(testfail_outcomes.py の写し) ----------------
calls = con.sql("""select session_id, user_id, lower(repo_id) repo, timestamp ts, turn_number, tool_call_id, action, outcome, perm_mode, file_path
                   from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
calls = calls.sort_values(["session_id", "ts", "turn_number", "tool_call_id", "action", "outcome"], kind="stable").drop_duplicates("tool_call_id").reset_index(drop=True)
calls["idx"] = calls.groupby("session_id").cumcount()
DATA_END = calls.ts.max()
print(f"呼び出し {len(calls)}、セッション {calls.session_id.nunique()}、データの最後 {DATA_END}", flush=True)

FAIL_RE = (r"(?m)^\s*Exit code [1-9]|\bFAIL(ED|URE)?\b|\b[1-9]\d* (failed|failing|failures?|errors?)\b|error TS\d+|^\s*error(\[\w+\])?:"
           r"|npm ERR!|ERR_PNPM|Traceback \(most recent|BUILD FAILED|_exit=[1-9]|exit (code|status):? [1-9]|^\s*panic:|ERROR task failed")
tb = con.sql("""select t.tool_call_id, min(r.content) content
                from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                  on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
                where t.action = 'test_build' and not t.is_entireio and t.outcome = 'ok' group by 1""").df()
tb["tfail"] = tb.content.fillna("").str.contains(FAIL_RE, regex=True).astype(float)
T = calls[(calls.action == "test_build") & (calls.outcome == "ok")].merge(tb[["tool_call_id", "tfail"]], on="tool_call_id")
T = T.sort_values(["session_id", "idx"]).reset_index(drop=True)
del tb


def mode_or_none(s):
    s = s.dropna()
    s = s[s != ""]
    if len(s) == 0:
        return None
    c = s.value_counts()
    return sorted(c[c == c.max()].index)[0]


ses = calls.groupby("session_id").agg(user_id=("user_id", "first"), st=("ts", "min"), en=("ts", "max"),
                                      n_notok=("outcome", lambda s: int((s != "ok").sum())))
ses["repo"] = calls.groupby("session_id").repo.agg(mode_or_none)
pm = calls[calls.perm_mode.notna() & (calls.perm_mode != "plan")].groupby("session_id").perm_mode.agg(mode_or_none)
ses["mode"] = pm.reindex(ses.index)
ses["modeg"] = np.where(ses["mode"].isin(["default", "acceptEdits"]), "画面",
                        np.where(ses["mode"].isin(["auto", "bypassPermissions", "dontAsk"]), "auto系", None))
fe = calls[calls.action == "file_edit"]
ses["n_edit"] = fe.groupby("session_id").size().reindex(ses.index).fillna(0)
v = con.sql("select session_id, ts, label_k3 from 'data/derived/veto_labels.parquet' where not is_entireio").df()
ti = con.sql("select * from 'data/derived/turn_interrupts.parquet'").df()
INSTR = ["対象の指定", "場所の指定", "文面の指定", "やり方の指定", "誤りの指摘", "不要", "待って・自分で"]
ti["instr"] = ti[INSTR].fillna(False).any(axis=1)
ev = pd.concat([v[v.label_k3 == "直させた"].assign(kind="直させた")[["session_id", "ts", "kind"]],
                ti[ti.instr].assign(kind="中断して指示")[["session_id", "ts", "kind"]]])
noisy = set(ses[ses.n_notok > 0].index) | set(ti.session_id) | set(v.session_id)
ses["fix"] = ses.index.isin(set(ev.session_id))
ses["clean"] = ~ses.index.isin(noisy)
pr = pd.read_csv("data/derived/self_merge_prs.csv")
pr = pr[~pr.unknown.astype(bool)].copy()
pr["merged_at"] = pd.to_datetime(pr.merged_at, utc=True)
pr = pr.sort_values(["repo", "merged_at", "n"], kind="stable")
pr["i"] = pr.groupby("repo").cumcount()
pr["nr"] = pr.groupby("repo").n.transform("size")
q = pr[pr.nr >= 6]
h1 = q[q.i < q.nr / 2].groupby("repo").human_merged.mean()
mtype = pd.Series(np.where(h1 >= 0.8, "人が持つ", np.where(h1 <= 0.2, "任せる", "混ぜる")), index=h1.index.str.lower())
srepo = con.sql("select session_id, lower(repo_id) srepo from 'data/swe-chat/sessions.parquet' where repo_id is not null").df()
ses = ses.join(srepo.drop_duplicates("session_id").set_index("session_id"))
ses["mrepo"] = np.where(ses.repo.isin(mtype.index), ses.repo, np.where(ses.srepo.isin(mtype.index), ses.srepo, None))
ses["mtype"] = ses.mrepo.map(mtype)
print(f"直させた {int(ses.fix.sum())}、黙って通した {int(ses.clean.sum())}、画面 {int((ses.modeg == '画面').sum())}・auto系 {int((ses.modeg == 'auto系').sum())}、"
      f"merge 人が持つ {int((ses.mtype == '人が持つ').sum())}・任せる {int((ses.mtype == '任せる').sum())}", flush=True)

# ---------------- (0) 書き込みの取り出し ----------------
ed = con.sql("""with t as (select tool_call_id from 'data/derived/tool_calls_cond.parquet'
                           where action = 'file_edit' and outcome = 'ok' and not is_entireio),
                u as (select tool_call_id, min(tool_name) tool_name, min(tool_input_json) j
                      from 'data/swe-chat/conversations.parquet'
                      where agent = 'Claude Code' and turn_type = 'tool_use' and tool_name in ('Edit', 'MultiEdit', 'Write')
                        and tool_call_id in (select tool_call_id from t) group by 1),
                r as (select tool_call_id, bool_or(left(content, 16) = '<tool_use_error>') err
                      from 'data/swe-chat/conversations.parquet'
                      where turn_type = 'tool_result' and tool_name in ('Edit', 'MultiEdit', 'Write')
                        and tool_call_id in (select tool_call_id from t) group by 1)
             select u.*, coalesce(r.err, false) err from u left join r using (tool_call_id)""").df()
print(f"書き込みの呼び出し {len(ed)}(うち失敗の結果 {int(ed.err.sum())} を除く)", flush=True)
ed = ed[~ed.err].drop(columns="err")
ed = ed.merge(calls[["tool_call_id", "session_id", "user_id", "ts", "idx"]], on="tool_call_id")
ed = ed.merge(ses[["repo"]], left_on="session_id", right_index=True)
ed = ed[ed.user_id.notna() & ed.repo.notna()].sort_values(["session_id", "idx"]).reset_index(drop=True)

WS = re.compile(r"\s+")
NOWS = re.compile(r"\s")


def norm_lines(s):
    out = []
    for x in (s or "").split("\n"):
        x = WS.sub(" ", x).strip()
        if len(x) >= 10 and any(ch.isalnum() for ch in x):
            out.append(x)
    return out


WT = re.compile(r"/(\.claude/worktrees|\.worktrees|[^/]+\.worktrees|worktrees)/[^/]+/")
SKIP = re.compile(r"(^|/)\.claude/|^/tmp/|^/private/tmp/|^/var/folders/|^/private/var/")
# 文書(計画・TODO・メモ)は除く。2026-12-07 に手戻りの例 20 件を読んだら 5 件が文書(計画の書き換え・TODO のチェック)で、コードの手戻りと意味が違ったため
DOC = re.compile(r"\.(md|mdx|markdown|txt|rst|adoc|org)$", re.I)


def relpath(p, repo):
    if not isinstance(p, str) or not p:
        return None
    if SKIP.search(p) and "/.claude/worktrees/" not in p:
        return None
    if DOC.search(p):
        return ""
    if "REDACTED" in p:
        return "R"  # 伏せ字のパスは別のファイルが同じ名前に潰れうる(2026-12-07 の例で 3/20)ので除く
    q_ = WT.sub("/", p)
    base = repo.split("/")[-1]
    parts = q_.split("/")
    if base in parts:
        return "/".join(parts[parts.index(base) + 1:])
    low = [x.lower() for x in parts]
    if base in low:
        return "/".join(parts[low.index(base) + 1:])
    return q_


rows = []  # (call_i, key, line, typ)  typ 1 = 足した、-1 = 消した
wcalls, wnows = [], {}
n_skip = n_doc = n_red = 0
for ci, (tcid, tn, j, repo, uid) in enumerate(zip(ed.tool_call_id, ed.tool_name, ed.j, ed.repo, ed.user_id)):
    try:
        d = json.loads(j)
    except Exception:
        continue
    rp = relpath(d.get("file_path"), repo)
    if rp is None:
        n_skip += 1
        continue
    if rp == "":
        n_doc += 1
        continue
    if rp == "R":
        n_red += 1
        continue
    key = f"{uid}|{repo}|{rp}"
    if tn == "Write":
        c_ = d.get("content") if isinstance(d.get("content"), str) else ""
        for x in set(norm_lines(c_)):
            rows.append((ci, key, x, 1))
        wcalls.append((ci, key))
        wnows[ci] = NOWS.sub("", c_)
        continue
    pairs = [(d.get("old_string"), d.get("new_string"))] if tn == "Edit" else [(e.get("old_string"), e.get("new_string")) for e in (d.get("edits") or [])]
    for o, n in pairs:
        if not isinstance(o, str) or not isinstance(n, str):
            continue
        so, sn = set(norm_lines(o)), set(norm_lines(n))
        nn = NOWS.sub("", n)
        for x in sn - so:
            rows.append((ci, key, x, 1))
        for x in so - sn:
            if NOWS.sub("", x) not in nn:  # 整形(折り返し・結合)でなく本当に消えた
                rows.append((ci, key, x, -1))
E = pd.DataFrame(rows, columns=["ci", "key", "line", "typ"])
del rows
print(f"除いた書き込み: 計画のメモ・一時ファイル {n_skip}、文書 {n_doc}、伏せ字のパス {n_red}。行の出来事 {len(E)}(足した {int((E.typ == 1).sum())}・消した {int((E.typ == -1).sum())})", flush=True)
# 同じ呼び出しで同じ行が足し・消しの両方(MultiEdit の別の edits)なら打ち消す
E = E.drop_duplicates(["ci", "key", "line", "typ"])
both = E.groupby(["ci", "key", "line"]).typ.transform("nunique") == 2
E = E[~both].reset_index(drop=True)
E = E.join(ed[["tool_call_id", "session_id", "user_id", "repo", "ts", "idx"]], on="ci")
E["kid"] = pd.factorize(E.key)[0]
E["lid"] = pd.factorize(E.line)[0]
E["ur"] = E.user_id + "::" + E.repo
# Write による消し: 後の Write はファイル全体を書くので、それより前にこのファイルに足された行のうち content に無い行を「消した」とする
# (2026-12-07 に当たらなかった例 20 件を読んだら、3 件は後の Write でファイルごと書き直されて行が消えていたのに数えていなかったため)。
# 生きていない行の消しは (2) で何もしないので、前に足された行すべてを候補にしてよい。整形(空白を除いて content の中にある)は除く。
WC = pd.DataFrame(wcalls, columns=["ci", "key"])
WC["kid"] = WC.key.map(dict(zip(E.key, E.kid)))
WC = WC[WC.kid.notna()].copy()
WC["kid"] = WC.kid.astype(int)
WC["wts"] = ed.ts.to_numpy()[WC.ci.to_numpy()]
FA = E[E.typ == 1].groupby(["kid", "lid"]).ts.min().rename("fts").reset_index()
CW = WC[["ci", "kid", "wts"]].merge(FA, on="kid")
CW = CW[CW.fts < CW.wts]
inw = E[E.typ == 1][["ci", "lid"]].drop_duplicates().assign(inw=1)
CW = CW.merge(inw, on=["ci", "lid"], how="left")
CW = CW[CW.inw.isna()][["ci", "kid", "lid"]]
LINES = E.drop_duplicates("lid").set_index("lid").line
CW["line"] = LINES.reindex(CW.lid.to_numpy()).to_numpy()
CW = CW[[NOWS.sub("", x) not in wnows[c] for c, x in zip(CW.ci, CW.line)]]
KEYS = E.drop_duplicates("kid").set_index("kid").key
CW["key"] = KEYS.reindex(CW.kid.to_numpy()).to_numpy()
CW["typ"] = -1
CW = CW.join(ed[["tool_call_id", "session_id", "user_id", "repo", "ts", "idx"]], on="ci")
CW["ur"] = CW.user_id + "::" + CW.repo
print(f"Write による消しの候補 {len(CW)}", flush=True)
E = pd.concat([E, CW[E.columns.drop("sid", errors="ignore")]], ignore_index=True)
del CW, FA, inw, WC
E["sid"] = pd.factorize(E.session_id)[0]

# ---------------- (2) 行の持ち主と行方 ----------------
E = E.sort_values(["kid", "lid", "ts", "idx", "ci"], kind="stable").reset_index(drop=True)
gs = E.groupby(["kid", "lid"]).typ.transform("size").to_numpy()
typ, sid = E.typ.to_numpy(), E.sid.to_numpy()
add_pos, rem_pos = [], []
# 出来事が 1 つだけの組: 足した行なら生きたまま
for p in np.flatnonzero((gs == 1) & (typ == 1)):
    add_pos.append(p)
    rem_pos.append(-1)
mpos = np.flatnonzero(gs > 1)
kk, ll = E.kid.to_numpy()[mpos], E.lid.to_numpy()[mpos]
bounds = np.flatnonzero(np.r_[True, (kk[1:] != kk[:-1]) | (ll[1:] != ll[:-1]), True])
n_revive = 0
for b0, b1 in zip(bounds[:-1], bounds[1:]):
    alive = -1     # 生きている足した行(add_pos の番号)
    last_rm = -1   # 直前に消された足した行
    for p in mpos[b0:b1]:
        if typ[p] == 1:
            if alive >= 0:
                continue  # 生きている行の再掲(Write など)は何もしない
            if last_rm >= 0 and sid[rem_pos[last_rm]] == sid[p]:
                rem_pos[last_rm] = -1  # 消したセッションが同じファイルにまた足した → 移動(消しを取り消す)
                alive, last_rm = last_rm, -1
                n_revive += 1
                continue
            add_pos.append(p)
            rem_pos.append(-1)
            alive, last_rm = len(add_pos) - 1, -1
        else:
            if alive < 0:
                continue  # 生きていない行(ログより前からの行など)の消しは何もしない
            rem_pos[alive] = p
            last_rm, alive = alive, -1
add_pos, rem_pos = np.array(add_pos), np.array(rem_pos)
print(f"足した行 {len(add_pos)}、消された {int((rem_pos >= 0).sum())}、同じファイルの中の移動として消しを取り消した {n_revive}", flush=True)
I = pd.DataFrame({"kid": E.kid.to_numpy()[add_pos], "lid": E.lid.to_numpy()[add_pos], "key": E.key.to_numpy()[add_pos],
                  "line": E.line.to_numpy()[add_pos], "ur": E.ur.to_numpy()[add_pos],
                  "session_id": E.session_id.to_numpy()[add_pos], "user_id": E.user_id.to_numpy()[add_pos], "repo": E.repo.to_numpy()[add_pos],
                  "add_call": E.tool_call_id.to_numpy()[add_pos], "add_ts": E.ts.to_numpy()[add_pos], "add_idx": E.idx.to_numpy()[add_pos]})
hasr = rem_pos >= 0
rp_ = np.where(hasr, rem_pos, 0)
I["rem_session"] = np.where(hasr, E.session_id.to_numpy()[rp_], None)
I["rem_call"] = np.where(hasr, E.tool_call_id.to_numpy()[rp_], None)
I["rem_ts"] = pd.Series(E.ts.to_numpy()[rp_]).where(hasr).to_numpy()
I["rem_idx"] = np.where(hasr, E.idx.to_numpy()[rp_], -1)
I = I.sort_values(["session_id", "add_idx", "key", "line"]).reset_index(drop=True)
I["item_id"] = np.arange(len(I))
# ファイルをまたぐ移動: 消したセッションが、同じ人×リポジトリの別のファイルに同じ行を足していた
A_ = E[E.typ == 1][["ur", "session_id", "lid", "kid"]].drop_duplicates()
R_ = I[I.rem_session.notna()][["item_id", "ur", "rem_session", "lid", "kid"]]
M_ = R_.merge(A_, left_on=["ur", "rem_session", "lid"], right_on=["ur", "session_id", "lid"], suffixes=("", "_o"))
moved = set(M_[M_.kid_o != M_.kid].item_id)
I = I.join(ses[["st", "en"]], on="session_id").join(ses[["st"]].rename(columns={"st": "rem_st"}), on="rem_session")
I["kind"] = np.select(
    [I.rem_session.isna(), I.item_id.isin(moved), I.rem_session == I.session_id,
     I.rem_st <= I.st, (I.rem_ts - I.en) > WIN],
    ["生きている", "移動", "その場の書き直し", "並行のセッション", "14日より後"], "手戻り")
print("足した行の行方:", I.kind.value_counts().to_dict(), flush=True)
I.drop(columns=["kid", "lid"]).to_parquet("data/derived/file_rework_items.parquet", index=False)
del E, A_, R_, M_

# ---------------- (3) セッションの結果 ----------------
I["surv"] = I.kind != "その場の書き直し"
SS = I.groupby("session_id").agg(n_add=("item_id", "size"), n_within=("kind", lambda s: int((s == "その場の書き直し").sum())),
                                 n_surv=("surv", "sum"), n_rw=("kind", lambda s: int((s == "手戻り").sum())),
                                 n_move=("kind", lambda s: int((s == "移動").sum())), n_par=("kind", lambda s: int((s == "並行のセッション").sum())),
                                 n_file=("key", "nunique"))
S = ses.join(SS, how="inner")
S["any_rw"] = (S.n_rw > 0).astype(int)
S["any_within"] = (S.n_within > 0).astype(int)
S["window_ok"] = (S.en + WIN) <= DATA_END
# 「後がある」: 同じ人×リポジトリで S の後 14 日以内に始まり、ok の Edit がある別のセッション
eds = ed.groupby("session_id").size()
X = ses[ses.index.isin(eds.index) & ses.user_id.notna() & ses.repo.notna()][["user_id", "repo", "st"]].reset_index()
X = X.sort_values(["user_id", "repo", "st", "session_id"]).reset_index(drop=True)
nxt = {}
for (u, r), g_ in X.groupby(["user_id", "repo"], sort=True):
    st_ = g_.st.to_numpy()
    for s_, s0 in zip(g_.session_id, st_):
        j_ = np.searchsorted(st_, s0, side="right")
        nxt[s_] = st_[j_] if j_ < len(st_) else pd.NaT
S["next_st"] = pd.to_datetime(pd.Series(nxt)).reindex(S.index)
S["has_next"] = S.next_st.notna() & ((S.next_st - S.en) <= WIN)
S.index.name = "session_id"
S.drop(columns=["srepo"]).to_csv("data/derived/file_rework_sessions.csv")
E0 = S[S.window_ok & (S.n_surv > 0)]
print(f"セッション(足した行あり){len(S)}、観測窓あり・生き残った行あり {len(E0)}(人 {E0.user_id.nunique()})、うち後がある {int(E0.has_next.sum())}")
print(f"  手戻りを受けた {E0.any_rw.mean() * 100:.1f}%(後がある中 {E0[E0.has_next].any_rw.mean() * 100:.1f}%)、"
      f"行の割合 {E0.n_rw.sum() / E0.n_surv.sum() * 1000:.1f}‰、その場の書き直しがある {E0.any_within.mean() * 100:.1f}%"
      f"(行 {E0.n_within.sum() / E0.n_add.sum() * 1000:.1f}‰)")

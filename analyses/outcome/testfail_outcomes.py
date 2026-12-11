"""RRR3: 気づきに頼らない結果の印(エージェント自身が走らせたテスト・ビルドの失敗)で、人のやり方と結果を確かめ直す。

背景
  practice_vs_debt.py・runaway_outcomes.py・screen_commit_debt.py では、人のやり方(merge を人が持つ・止めて直させる・確認画面で通す)と
  後の負債(debt_strict: 14 日以内のバグ修正・取り消し)に、そろえると差が見えなかった。負債の印は commit の件名頼みで、人が気づいて
  直したものしか数えられない(気づきの偏り)。ここでは人が気づかなくても立つ印 = エージェントが走らせたテスト・ビルドの失敗 を結果にする。

失敗の判定(practice_vs_debt.py の FAIL_RE をそのまま写した。変えていない)
  tool_calls_cond.action='test_build'・outcome='ok'(拒否・中断された呼び出しは除く)・is_entireio でない呼び出しの tool_result
  (conversations.parquet の turn_type='tool_result')に失敗の印があるか。精度は practice_vs_debt.py(印あり 35/40、見落とし 3/40)と
  relabel_agreement.py(38/40、見落とし 2/40)。ここでの新しい使い方(次のセッションの最初のテスト)の例を 20+20 件読んだ(結果の節)。

何をしたか
  呼び出しの順番: tool_calls_cond の全呼び出し(is_entireio を除く)をセッションごとに (timestamp, turn_number, tool_call_id) で並べた番号。
  セッションの人・リポジトリ: tool_calls_cond の user_id、repo_id(小文字)の最頻(同数は名前順)。
  セッションの印(practice_vs_debt.py (2) と同じ):
    直させた(介入あり) = veto_labels.label_k3='直させた' または turn_interrupts で中断の後の発話が 対象/場所/文面/やり方の指定・
                          誤りの指摘・不要・待って・自分で のどれか(「中断して指示」)
    黙って通した(対照) = 拒否・中断(outcome<>'ok')が 1 つも無く、turn_interrupts・veto_labels にも 1 つも無いセッション
  (1) 後のセッションの退行
    S ごとに、同じ人・同じリポジトリで S の終わり以降に始まる最初のセッション S'(重なるセッションは飛ばす)を取り、
    結果 = S' の最初のテスト・ビルドが失敗(S' にテスト・ビルドが無ければ除く)。
    S のやり方: (a) 直させた / 黙って通した、(b) モード = S の呼び出しの perm_mode の最頻(空・plan を除く。同数は名前順)が
      default・acceptEdits → 確認画面の出うる、auto・bypassPermissions・dontAsk → auto 系、
      (c) リポジトリの merge の型(practice_vs_debt.py (1) と同じ: self_merge_prs.csv の PR 6 本以上、前半の human_merged ≥0.8 人が持つ・≤0.2 任せる)。
    そろえるもの: S の編集数(file_edit)・編集したファイル数・テスト・ビルドの回数、S' までの日数。
    比べ: 素 / 人×リポジトリの中(層の重み n1*n0/(n1+n0))/ 人×リポジトリ × 編集数 4 分位 × テスト回数(0・1-3・4+)の層 /
      線形確率モデル(人×リポジトリの固定効果 + log1p 編集数・ファイル数・テスト回数・日数)/ 同じに S の最後のテストの結果
      (テスト無し・通った・失敗)も足した版(S の終わりの状態がそのまま持ち越される分を除く)/ 日数 7 日以内だけ。
      merge の型はリポジトリで決まるので人×リポジトリの固定効果は使えない。層は 編集数 × ファイル数 × テスト回数、回帰は固定効果なし。
      両方の型のリポジトリを持つ人がいれば人の中も出す。
  (2) セッションの中
    直させたセッションの最初の印(veto の ts・中断の ts)の位置 p(その時刻より前の呼び出しの数)の前の k 回のテスト・ビルドと
    後の k 回(その時刻より後)の失敗率。前後どちらにも 1 回以上あるセッションだけ。k = 3(主)、1・5。
    対照: 黙って通したセッションで同じ位置 p の前の k 回・後の k 回(前後どちらにも 1 回以上あるセッションだけ)。
    差の差 = (後 − 前)介入 − (後 − 前)同じ p の対照の平均。さらに 前の k 回の失敗の状態(0・一部・全部)でそろえた版
    (失敗が続いた所で人が止めるなら、止めなくても後は下がる = 平均への回帰、を除く)。対照を同じ人の黙って通したセッションに限る版。
  区間: 人を単位の bootstrap 2000 回(numpy default_rng(0)、比べごとに順に引く)。

使ったデータ
  data/derived/tool_calls_cond.parquet、data/swe-chat/conversations.parquet(tool_result)、data/derived/veto_labels.parquet、
  data/derived/turn_interrupts.parquet、data/derived/self_merge_prs.csv、data/swe-chat/sessions.parquet(repo_id の照合)

出力
  data/derived/testfail_outcomes_next.csv     (1) やり方 × 比べ ごとの件数・率・差・区間
  data/derived/testfail_outcomes_within.csv   (2) k × 版 ごとの件数・前後の率・差の差・区間
  data/derived/testfail_outcomes_pairs.csv    (1) の S → S' の組(1 行 1 組)
  data/derived/audit_samples/testfail_outcomes_2026-12-04.csv  次のセッションの最初のテストの例 20+20(seed 0)と読んだ判断

再現手順
  docker compose run --rm -T app python analyses/outcome/testfail_outcomes.py(seed 0、約 2〜3 分)
  前提: pipeline(tool_calls_cond)、veto_labels・turn_interrupts・self_merge の出力。

結果(2026-12-04、差は %ポイント、[ ] は人を単位の 95% 区間。実行 約 12 分(大半は (2) の bootstrap))
  テスト・ビルド(通った呼び出しで結果あり)38,684、失敗の印 19.4%、4,015 セッション。
  例を読んだ(次のセッションの最初のテスト 20+20、audit_samples/testfail_outcomes_2026-12-04.csv):
    印あり 20 件: 実行が失敗した 18(うちコードの失敗 12・環境の失敗 6 = コマンドが無い・依存が入っていない・ラッパーの誤用)、
      誤り 1(1309 pass 0 fail)、不明 1 → 実行の失敗として 90%、コードの失敗として 60%。次のセッションの最初は環境の失敗が多い。
    印なし 20 件: 通った 14、見落とし 2(テストが走っていない・tsc が無い)、不明 4(裏で実行・途中で切った出力)。
    このため感度として「環境の失敗」の印 ENV_RE(command not found・No such file・unrecognized subcommand・ENOENT・127 など)を作った。
      上の印あり 20 件で、環境の失敗 6/6 を拾い、コードの失敗 12 のうち 1(xcodebuild の Error 127、どちらとも読める)を拾った。
      全組の S' の最初の失敗のうち 14.4% に当たった。
  (1) S → S' の組 9,062、S' にテストがある 3,755 組(305 人・人×リポジトリ 359、S' の最初のテストの失敗 24.6%、間の日数の中央値 0.04 日)。
    直させた 405 組 対 黙って通した 2,650 組(279 人): 素 21.2% 対 25.1%(−3.9 [−10.9, +2.6])、人×リポジトリの中 −0.9 [−5.7, +4.2]、
      編集数・テスト回数もそろえた層 −0.3 [−6.3, +5.6]、固定効果の線形確率 −0.5 [−5.5, +4.6]、S の最後のテストの結果も −0.7 [−5.7, +4.2]、
      環境の失敗を除くと 素 −3.6 [−9.1, +1.8]・固定効果 +0.3 [−4.6, +5.2]、7 日以内 +0.6 [−4.6, +6.0]。
    確認画面の出うるモード 226 組 対 auto 系 726 組(139 人。モードの記録があるセッションだけ): 素 19.5% 対 19.8%(−0.4 [−9.2, +9.9])、
      人×リポジトリの中 −1.9 [−12.5, +8.2]、層 −7.8 [−19.7, +3.5]、固定効果 −2.2 [−12.9, +8.0]、環境の失敗を除く −1.3 [−12.8, +8.7]。
    merge 人が持つ 890 組(26 リポジトリ)対 任せる 156 組(13 リポジトリ)、47 人: 素 28.2% 対 18.0%(+10.3 [−1.1, +23.3])、
      作業の大きさの層 +9.8 [−0.7, +21.9]、線形確率 +8.2 [−4.4, +20.8]、S の最後の結果も +7.5 [−4.8, +20.0]、環境の失敗を除く +7.4 [−3.5, +19.6]。
      向きは「人が持つ方が失敗が多い」だが区間は 0 をまたぐ。両方の型のリポジトリを持つ人 0 で、人・リポジトリの違いと分けられない。
  (2) 止めの前後どちらにもテストがある介入セッション 255(119 人。直させた・中断して指示のセッション 1,052 の 24%)、対照の黙って通したセッション 1,953(265 人)。
    k=3: 前 14.2% → 後 16.3%(後−前 +2.0 [−2.0, +6.0])、同じ位置の対照の後−前 −1.4、差の差 +3.6 [−1.0, +8.1]、
      前の k 回の失敗の状態をそろえた対照との差の差 +0.3 [−3.4, +4.4]、同じ人の対照(141 セッション)+3.0 [−4.0, +10.7]。
    k=1: 前 9.4% → 後 18.4%(+9.0 [+3.8, +14.2])、差の差 +5.5 [−0.2, +11.5]、前の状態でそろえると +1.7 [−3.1, +7.1]、同じ人の対照 +9.0 [+0.5, +19.0]。
      止めの直後の 1 回は失敗が多い(人の指示で別の作業・やり直しに入るため、と読める)が、止めの前の状態をそろえると差は 0 をまたぐ。
    k=5 差の差 +4.2 [−0.2, +8.8]・そろえて +1.0 [−2.8, +5.0]。直させたのみ(182)+3.6 [−1.5, +9.2]・そろえて +2.6 [−1.8, +7.6]、
      中断して指示のみ(128)+4.6 [−1.5, +10.2]・そろえて −1.2 [−6.1, +4.2]。
  言えること: 人が止めて直させた・確認画面のモード・merge を人が持つ のどれも、テスト・ビルドの失敗(人が気づかなくても立つ印)で見て、
    そろえた比べで差は見えない(区間は ±5〜13 ポイントで、小さな差は否定できない)。止めた後に失敗が減る形も見えない。
  言えないこと: 効果が無いこと(区間が広い)。merge の型は 39 リポジトリ・47 人で人の中の比べができない。モードの記録のあるセッションは少ない。
    (2) はテストが止めの前後にあるセッションだけ(介入の 24%)。止めた後の作業は前と別のものでありうる。失敗の印は環境の失敗も含む。
"""
import warnings
warnings.filterwarnings("ignore", "This pattern is interpreted")

import os

import duckdb
import numpy as np
import pandas as pd

B = 2000
rng = np.random.default_rng(0)
pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

# practice_vs_debt.py と同じ失敗の印(写し。変えていない)
FAIL_RE = (r"(?m)^\s*Exit code [1-9]|\bFAIL(ED|URE)?\b|\b[1-9]\d* (failed|failing|failures?|errors?)\b|error TS\d+|^\s*error(\[\w+\])?:"
           r"|npm ERR!|ERR_PNPM|Traceback \(most recent|BUILD FAILED|_exit=[1-9]|exit (code|status):? [1-9]|^\s*panic:|ERROR task failed")


# ---------- bootstrap の道具(practice_vs_debt.py の写し) ----------
def strat_diff(n1, s1, n0, s0):
    ok = (n1 > 0) & (n0 > 0)
    if not ok.any():
        return np.nan, 0
    d = s1[ok] / n1[ok] - s0[ok] / n0[ok]
    w = n1[ok] * n0[ok] / (n1[ok] + n0[ok])
    return float((d * w).sum() / w.sum()), int(ok.sum())


def boot_strat(df, cluster, stratum, g, y):
    a = df.groupby([cluster, stratum, g])[y].agg(["size", "sum"]).reset_index()
    ci = pd.factorize(a[cluster])[0]
    si = pd.factorize(a[stratum])[0]
    gi = a[g].astype(int).to_numpy()
    nC, nS = ci.max() + 1, si.max() + 1
    n = a["size"].to_numpy(float)
    s = a["sum"].to_numpy(float)

    def est(wc):
        w = wc[ci]
        out = []
        for k in (1, 0):
            m = gi == k
            out.append(np.bincount(si[m], weights=(n * w)[m], minlength=nS))
            out.append(np.bincount(si[m], weights=(s * w)[m], minlength=nS))
        return strat_diff(*out)

    pt, ns = est(np.ones(nC))
    bs = np.array([est(rng.multinomial(nC, np.ones(nC) / nC).astype(float))[0] for _ in range(B)])
    bs = bs[~np.isnan(bs)]
    return pt, np.percentile(bs, 2.5), np.percentile(bs, 97.5), ns


def boot_fe(df, cluster, fe, y, X):
    """線形確率モデルの第 1 列の係数。fe があれば fe の中で重み付きに中心化(固定効果)。cluster を引き直す bootstrap。"""
    Xm = X.to_numpy(float)
    yv = df[y].to_numpy(float)
    ci = pd.factorize(df[cluster])[0]
    nC = ci.max() + 1
    fi = pd.factorize(df[fe])[0] if fe else None

    def est(wc):
        w = wc[ci]
        Z = np.column_stack([yv, Xm])
        if fi is not None:
            sw = np.bincount(fi, weights=w)
            sw[sw == 0] = 1
            for j in range(Z.shape[1]):
                Z[:, j] = Z[:, j] - (np.bincount(fi, weights=w * Z[:, j]) / sw)[fi]
        else:
            Z = np.column_stack([Z, np.ones(len(Z))])
        sq = np.sqrt(w)
        return np.linalg.lstsq(Z[:, 1:] * sq[:, None], Z[:, 0] * sq, rcond=None)[0][0]

    pt = est(np.ones(nC))
    bs = [est(rng.multinomial(nC, np.ones(nC) / nC).astype(float)) for _ in range(B)]
    return pt, np.percentile(bs, 2.5), np.percentile(bs, 97.5)


# ---------- 呼び出しと順番 ----------
calls = con.sql("""select session_id, user_id, lower(repo_id) repo, timestamp ts, turn_number, tool_call_id, action, outcome, perm_mode, file_path, command
                   from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
calls = calls.sort_values(["session_id", "ts", "turn_number", "tool_call_id"], kind="stable").reset_index(drop=True)
calls["idx"] = calls.groupby("session_id").cumcount()
print(f"呼び出し {len(calls)}、セッション {calls.session_id.nunique()}")

tb = con.sql("""select t.tool_call_id, min(r.content) content
                from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                  on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
                where t.action = 'test_build' and not t.is_entireio and t.outcome = 'ok' group by 1""").df()
tb["fail"] = tb.content.fillna("").str.contains(FAIL_RE, regex=True).astype(int)
T = calls[(calls.action == "test_build") & (calls.outcome == "ok")].merge(tb, on="tool_call_id", how="inner")
T = T.sort_values(["session_id", "idx"]).reset_index(drop=True)
# 環境の失敗(コマンドが無い・依存が入っていない等)の印。(1) の感度でだけ使う。次のセッションの最初のテストの例 20 件で、読んで「環境の失敗」とした 6 件を拾うかを見て決めた
ENV_RE = (r"command not found|not found: |No such file or directory|unrecognized subcommand|node_modules missing|spawn ENOENT"
          r"|Exit code 127|Error 127|ModuleNotFoundError|Cannot find module '[^.]")
T["env"] = (T.fail.astype(bool) & T.content.fillna("").str.contains(ENV_RE, regex=True)).astype(int)
print(f"テスト・ビルド(通った呼び出しで結果あり){len(T)}、失敗の印 {T.fail.mean() * 100:.1f}%、セッション {T.session_id.nunique()}")


def mode_or_none(s):
    s = s.dropna()
    s = s[s != ""]
    if len(s) == 0:
        return None
    c = s.value_counts()
    return sorted(c[c == c.max()].index)[0]


ses = calls.groupby("session_id").agg(user_id=("user_id", "first"), st=("ts", "min"), en=("ts", "max"), n_call=("idx", "size"),
                                      n_notok=("outcome", lambda s: int((s != "ok").sum())))
ses["repo"] = calls.groupby("session_id").repo.agg(mode_or_none)
pm = calls[calls.perm_mode.notna() & (calls.perm_mode != "plan")].groupby("session_id").perm_mode.agg(mode_or_none)
ses["mode"] = pm.reindex(ses.index)
ses["modeg"] = np.where(ses["mode"].isin(["default", "acceptEdits"]), "画面",
                        np.where(ses["mode"].isin(["auto", "bypassPermissions", "dontAsk"]), "auto系", None))
fe = calls[calls.action == "file_edit"]
ses["n_edit"] = fe.groupby("session_id").size().reindex(ses.index).fillna(0)
ses["n_file"] = fe.groupby("session_id").file_path.nunique().reindex(ses.index).fillna(0)
ses["n_test"] = T.groupby("session_id").size().reindex(ses.index).fillna(0)
ses["first_fail"] = T.groupby("session_id").fail.first().reindex(ses.index)
ses["first_env"] = T.groupby("session_id").env.first().reindex(ses.index)
ses["last_fail"] = T.groupby("session_id").fail.last().reindex(ses.index)

# 介入の印
v = con.sql("select session_id, ts, label_k3 from 'data/derived/veto_labels.parquet' where not is_entireio order by session_id, ts, label_k3").df()
ti = con.sql("select * from 'data/derived/turn_interrupts.parquet' order by all").df()
INSTR = ["対象の指定", "場所の指定", "文面の指定", "やり方の指定", "誤りの指摘", "不要", "待って・自分で"]
ti["instr"] = ti[INSTR].fillna(False).any(axis=1)
ev = pd.concat([v[v.label_k3 == "直させた"].assign(kind="直させた")[["session_id", "ts", "kind"]],
                ti[ti.instr].assign(kind="中断して指示")[["session_id", "ts", "kind"]]])
ev["ts"] = pd.to_datetime(ev.ts, utc=True)
ev = ev[ev.session_id.isin(ses.index)].sort_values(["session_id", "ts", "kind"], kind="stable").reset_index(drop=True)
noisy = set(ses[ses.n_notok > 0].index) | set(ti.session_id) | set(v.session_id)
ses["fix"] = ses.index.isin(set(ev.session_id))
ses["clean"] = ~ses.index.isin(noisy)
print(f"直させたセッション {int(ses.fix.sum())}、黙って通したセッション {int(ses.clean.sum())}、"
      f"モード 画面 {int((ses.modeg == '画面').sum())}・auto 系 {int((ses.modeg == 'auto系').sum())}")

# merge の型(practice_vs_debt.py (1) と同じ)
pr = pd.read_csv("data/derived/self_merge_prs.csv")
pr = pr[~pr.unknown.astype(bool)].copy()
pr["merged_at"] = pd.to_datetime(pr.merged_at, utc=True)
pr = pr.sort_values(["repo", "merged_at", "n"], kind="stable")
pr["i"] = pr.groupby("repo").cumcount()
pr["nr"] = pr.groupby("repo").n.transform("size")
q = pr[pr.nr >= 6]
h1 = q[q.i < q.nr / 2].groupby("repo").human_merged.mean()
mtype = pd.Series(np.where(h1 >= 0.8, "人が持つ", np.where(h1 <= 0.2, "任せる", "混ぜる")), index=h1.index.str.lower())
srepo = con.sql("select session_id, lower(repo_id) srepo from 'data/swe-chat/sessions.parquet' where repo_id is not null order by session_id, srepo").df()
ses = ses.join(srepo.drop_duplicates("session_id").set_index("session_id"))
ses["mrepo"] = np.where(ses.repo.isin(mtype.index), ses.repo, np.where(ses.srepo.isin(mtype.index), ses.srepo, None))
ses["mtype"] = ses.mrepo.map(mtype)

# ======================================================================
# (1) 後のセッションの退行
# ======================================================================
print("\n========== (1) 次のセッションの最初のテスト・ビルド ==========")
S = ses[ses.user_id.notna() & ses.repo.notna()].reset_index().sort_values(["user_id", "repo", "st", "session_id"]).reset_index(drop=True)
pairs = []
for (u, r), g in S.groupby(["user_id", "repo"], sort=True):
    st = g.st.to_numpy()
    for i in range(len(g)):
        j = np.searchsorted(st, g.en.iloc[i], side="left")  # S の終わり以降に始まる最初のセッション
        j = max(j, i + 1)
        if j < len(g):
            pairs.append((g.session_id.iloc[i], g.session_id.iloc[j]))
P = pd.DataFrame(pairs, columns=["s", "s2"])
P = P.join(ses.add_suffix("_S"), on="s").join(ses[["st", "n_test", "first_fail", "first_env"]].add_suffix("_N"), on="s2")
P["gap_days"] = (P.st_N - P.en_S).dt.total_seconds() / 86400
P["ur"] = P.user_id_S + "::" + P.repo_S
print(f"S → S' の組 {len(P)}、S' にテスト・ビルドあり {int((P.n_test_N > 0).sum())}")
P = P[P.n_test_N > 0].copy()
P["y"] = P.first_fail_N.astype(int)
P["y_code"] = (P.first_fail_N.astype(bool) & (P.first_env_N != 1)).astype(int)
print(f"S' の最初のテストの失敗のうち環境の失敗の印 {P[P.y == 1].first_env_N.mean() * 100:.1f}%")
P["eb"] = pd.qcut(P.n_edit_S.rank(method="first"), 4, labels=False).astype(str)
P["fb"] = pd.qcut(P.n_file_S.rank(method="first"), 3, labels=False).astype(str)
P["tb"] = pd.cut(P.n_test_S, [-1, 0, 3, 1e9], labels=["0", "1-3", "4+"]).astype(str)
P["lastS"] = np.where(P.n_test_S == 0, "なし", np.where(P.last_fail_S == 1, "失敗", "通った"))
print(f"使う組 {len(P)}(人 {P.user_id_S.nunique()}・人×リポジトリ {P.ur.nunique()})、S' の最初のテストの失敗 {P.y.mean() * 100:.1f}%、"
      f"日数の中央値 {P.gap_days.median():.2f}")
P[["s", "s2", "user_id_S", "repo_S", "gap_days", "n_edit_S", "n_file_S", "n_test_S", "lastS", "fix_S", "clean_S", "modeg_S", "mtype_S", "y"]].to_csv(
    "data/derived/testfail_outcomes_pairs.csv", index=False)

rows1 = []


def add1(practice, name, d, pt, lo, hi, ns, note=""):
    g1, g0 = d[d.g == 1], d[d.g == 0]
    rows1.append(dict(やり方=practice, 比べ=name, 組_1=len(g1), 組_0=len(g0), 人=d.user_id_S.nunique(), 人リポ=d.ur.nunique(),
                      率_1=g1.y.mean() * 100, 率_0=g0.y.mean() * 100, 差=pt * 100, lo=lo * 100, hi=hi * 100, 層=ns, 注=note))


def covs(d, last=False):
    X = pd.DataFrame({"g": d.g, "le": np.log1p(d.n_edit_S), "lf": np.log1p(d.n_file_S), "lt": np.log1p(d.n_test_S),
                      "lg": np.log1p(d.gap_days.clip(lower=0))}, index=d.index)
    if last:
        X["l_fail"] = (d.lastS == "失敗").astype(float)
        X["l_none"] = (d.lastS == "なし").astype(float)
    return X


PRACT = [("直させた(1)/黙って通した(0)", "fix_S", "clean_S"),
         ("画面の出うるモード(1)/auto系(0)", None, None),
         ("merge 人が持つ(1)/任せる(0)", None, None)]
for name, c1, c0 in PRACT:
    if name.startswith("直させた"):
        d = P[P.fix_S | P.clean_S].copy()
        d["g"] = d.fix_S.astype(int)
    elif name.startswith("画面"):
        d = P[P.modeg_S.isin(["画面", "auto系"])].copy()
        d["g"] = (d.modeg_S == "画面").astype(int)
    else:
        d = P[P.mtype_S.isin(["人が持つ", "任せる"])].copy()
        d["g"] = (d.mtype_S == "人が持つ").astype(int)
    d["one"] = "all"
    print(f"{name}: 組 {len(d)}(1: {int(d.g.sum())}、0: {int((1 - d.g).sum())})")
    add1(name, "素", d, *boot_strat(d, "user_id_S", "one", "g", "y"))
    if not name.startswith("merge"):
        add1(name, "人×リポジトリの中", d, *boot_strat(d, "user_id_S", "ur", "g", "y"))
        d["st"] = d.ur + "|" + d.eb + "|" + d.tb
        add1(name, "人×リポジトリ × 編集数4分位 × テスト回数", d, *boot_strat(d, "user_id_S", "st", "g", "y"))
        add1(name, "線形確率(人×リポジトリ固定効果 + 編集数・ファイル数・テスト回数・日数)", d,
             *boot_fe(d, "user_id_S", "ur", "y", covs(d)), np.nan)
        add1(name, "同上 + S の最後のテストの結果", d, *boot_fe(d, "user_id_S", "ur", "y", covs(d, True)), np.nan)
        dc = d.assign(y=d.y_code)
        add1(name, "環境の失敗を除いた失敗・素", dc, *boot_strat(dc, "user_id_S", "one", "g", "y"))
        add1(name, "環境の失敗を除いた失敗・線形確率(固定効果 + 共変量)", dc, *boot_fe(dc, "user_id_S", "ur", "y", covs(dc)), np.nan)
        d7 = d[d.gap_days <= 7]
        add1(name, "日数 7 日以内・線形確率(固定効果 + 共変量)", d7, *boot_fe(d7, "user_id_S", "ur", "y", covs(d7)), np.nan)
    else:
        d["st"] = d.eb + "|" + d.fb + "|" + d.tb
        add1(name, "編集数4分位 × ファイル数3分位 × テスト回数 の層", d, *boot_strat(d, "user_id_S", "st", "g", "y"))
        add1(name, "線形確率(固定効果なし、編集数・ファイル数・テスト回数・日数)", d, *boot_fe(d, "user_id_S", None, "y", covs(d)), np.nan)
        add1(name, "同上 + S の最後のテストの結果", d, *boot_fe(d, "user_id_S", None, "y", covs(d, True)), np.nan)
        dc = d.assign(y=d.y_code)
        add1(name, "環境の失敗を除いた失敗・素", dc, *boot_strat(dc, "user_id_S", "one", "g", "y"))
        add1(name, "環境の失敗を除いた失敗・線形確率(固定効果なし + 共変量)", dc, *boot_fe(dc, "user_id_S", None, "y", covs(dc)), np.nan)
        both = d.groupby("user_id_S").g.nunique()
        nb = int((both == 2).sum())
        if nb >= 5:
            dd = d[d.user_id_S.isin(both[both == 2].index)]
            add1(name, "同じ人の中", dd, *boot_strat(dd, "user_id_S", "user_id_S", "g", "y"), note=f"人 {nb}")
        else:
            add1(name, "同じ人の中", d.iloc[:0], np.nan, np.nan, np.nan, 0, f"両方の型のリポジトリを持つ人 {nb}(足りない)")
        add1(name, "参考: リポジトリ数", d, np.nan, np.nan, np.nan, 0,
             f"人が持つ {d[d.g == 1].mrepo_S.nunique() if 'mrepo_S' in d else d[d.g == 1].repo_S.nunique()}・任せる {d[d.g == 0].repo_S.nunique()}")
R1 = pd.DataFrame(rows1)
R1.to_csv("data/derived/testfail_outcomes_next.csv", index=False)
print(R1.round(2).to_string(index=False))

# 確認用の例: S' の最初のテスト(seed 0、20+20)
smp = pd.concat([P[P.y == 1].sample(20, random_state=0).assign(判定="失敗"), P[P.y == 0].sample(20, random_state=0).assign(判定="失敗でない")])
ft = T.groupby("session_id").first()
smp = smp.join(ft[["command", "content"]], on="s2")
smp["content"] = smp.content.fillna("").str[-700:]
os.makedirs("data/derived/audit_samples", exist_ok=True)
AUD = "data/derived/audit_samples/testfail_outcomes_2026-12-04.csv"
if not os.path.exists(AUD):  # 読んだ判断(読み)を手で書き足すので、あれば上書きしない
    smp[["判定", "s2", "command", "content"]].assign(読み="", 注="").to_csv(AUD, index=False)

# ======================================================================
# (2) セッションの中: 止めの前と後
# ======================================================================
print("\n========== (2) セッションの中: 直させた印の前と後 ==========")
tpos = {s: (g.idx.to_numpy(), g.fail.to_numpy(float)) for s, g in T.groupby("session_id")}
cts = {s: g.ts.dt.tz_convert(None).to_numpy() for s, g in calls.groupby("session_id")}


def window(idx, f, p_lo, p_hi, k):
    """idx < p_lo の最後の k 回、idx >= p_hi の最初の k 回の失敗率(無ければ nan)、前の回数・後の回数。"""
    nb = np.searchsorted(idx, p_lo, "left")
    na = np.searchsorted(idx, p_hi, "left")
    b = f[max(0, nb - k):nb]
    a = f[na:na + k]
    return (b.mean() if len(b) else np.nan), (a.mean() if len(a) else np.nan)


def bstate(x):
    return np.where(np.isnan(x), "", np.where(x == 0, "0", np.where(x == 1, "全部", "一部")))


fev_all = ev.groupby("session_id").first()
ctrl = ses[ses.clean & ses.index.isin(tpos.keys())]
ctrl_ids = ctrl.index.to_numpy()
ctrl_user = ctrl.user_id.to_numpy()
rows2 = []
for kinds_name, kinds in [("直させた or 中断して指示", ["直させた", "中断して指示"]), ("直させたのみ", ["直させた"]), ("中断して指示のみ", ["中断して指示"])]:
    fev = ev[ev.kind.isin(kinds)].groupby("session_id").first()
    fev = fev[fev.index.isin(tpos.keys())]
    for k in [3, 1, 5]:
        if kinds_name != "直させた or 中断して指示" and k != 3:
            continue
        tr = []
        for s, r in fev.iterrows():
            tsn = cts[s]
            evts = r.ts.tz_convert(None).to_datetime64()
            p_lo = int(np.searchsorted(tsn, evts, "left"))
            p_hi = int(np.searchsorted(tsn, evts, "right"))
            idx, f = tpos[s]
            b, a = window(idx, f, p_lo, p_hi, k)
            tr.append((s, ses.at[s, "user_id"], p_lo, b, a))
        TR = pd.DataFrame(tr, columns=["s", "user_id", "p", "b", "a"])
        TR = TR[TR.b.notna() & TR.a.notna() & TR.user_id.notna()].reset_index(drop=True)
        # 対照: 同じ位置 p の黙って通したセッション
        Pu = np.unique(TR.p.to_numpy())
        CB = np.full((len(ctrl_ids), len(Pu)), np.nan)
        CA = np.full((len(ctrl_ids), len(Pu)), np.nan)
        for i, s in enumerate(ctrl_ids):
            idx, f = tpos[s]
            for j, p in enumerate(Pu):
                if p > idx[-1] or p <= idx[0]:
                    continue
                CB[i, j], CA[i, j] = window(idx, f, p, p + 1, k)
        pj = np.searchsorted(Pu, TR.p.to_numpy())
        CBt, CAt = CB[:, pj], CA[:, pj]  # 対照 × 介入の出来事
        E = ~np.isnan(CBt) & ~np.isnan(CAt)
        D0 = np.where(E, CAt - CBt, 0.0)
        # 前の状態でそろえる版: 対照の前の状態が介入と同じものだけ
        tst = bstate(TR.b.to_numpy())
        cst = np.where(E, bstate(np.where(E, CBt, np.nan)), "")
        Es = E & (cst == tst[None, :])
        D0s = np.where(Es, CAt - CBt, 0.0)
        A0s = np.where(Es, CAt, 0.0)
        same_user = ctrl_user[:, None] == TR.user_id.to_numpy()[None, :]
        Eu = E & same_user
        D0u = np.where(Eu, CAt - CBt, 0.0)
        users = np.array(sorted(set(TR.user_id) | set(ctrl_user[~pd.isna(ctrl_user)])))
        uix = {u: i for i, u in enumerate(users)}
        tu = np.array([uix[u] for u in TR.user_id])
        cu = np.array([uix.get(u, -1) for u in ctrl_user])
        td = (TR.a - TR.b).to_numpy()
        ta = TR.a.to_numpy()

        def est(wu):
            wt = wu[tu]
            wc = np.where(cu >= 0, wu[cu], 0.0)
            out = {}
            out["前"] = (wt * TR.b.to_numpy()).sum() / wt.sum()
            out["後"] = (wt * ta).sum() / wt.sum()
            out["後−前"] = (wt * td).sum() / wt.sum()
            for nm, EE, DD in [("差の差(全対照)", E, D0), ("差の差(前の状態でそろえた対照)", Es, D0s), ("差の差(同じ人の対照)", Eu, D0u)]:
                den = wc @ EE
                ok = den > 0
                cd = np.where(ok, (wc @ DD) / np.where(ok, den, 1), np.nan)
                out[nm] = ((wt * (td - cd))[ok]).sum() / wt[ok].sum() if (wt[ok]).sum() > 0 else np.nan
                if nm == "差の差(全対照)":
                    out["対照の後−前"] = ((wt * cd)[ok]).sum() / wt[ok].sum()
                if nm == "差の差(前の状態でそろえた対照)":
                    ca = np.where(ok, (wc @ A0s) / np.where(ok, den, 1), np.nan)
                    out["後の差(前の状態でそろえた対照)"] = ((wt * (ta - ca))[ok]).sum() / wt[ok].sum()
                out["n_" + nm] = int(ok.sum())
            return out

        pt = est(np.ones(len(users)))
        bs = [est(rng.multinomial(len(users), np.ones(len(users)) / len(users)).astype(float)) for _ in range(B)]
        nE = E.any(axis=0)
        for key in ["前", "後", "後−前", "対照の後−前", "差の差(全対照)", "差の差(前の状態でそろえた対照)", "後の差(前の状態でそろえた対照)", "差の差(同じ人の対照)"]:
            vals = np.array([x[key] for x in bs], float)
            vals = vals[~np.isnan(vals)]
            nn = {"差の差(全対照)": pt["n_差の差(全対照)"], "差の差(前の状態でそろえた対照)": pt["n_差の差(前の状態でそろえた対照)"],
                  "後の差(前の状態でそろえた対照)": pt["n_差の差(前の状態でそろえた対照)"],
                  "差の差(同じ人の対照)": pt["n_差の差(同じ人の対照)"]}.get(key, len(TR))
            rows2.append(dict(介入=kinds_name, k=k, 量=key, 値=pt[key] * 100, lo=np.percentile(vals, 2.5) * 100 if len(vals) else np.nan,
                              hi=np.percentile(vals, 97.5) * 100 if len(vals) else np.nan, 介入セッション=nn, 介入の人=TR.user_id.nunique(),
                              対照セッション=int(E.any(axis=1).sum()), 対照の人=len(set(ctrl_user[E.any(axis=1)]))))
        print(f"{kinds_name} k={k}: 介入セッション {len(TR)}(人 {TR.user_id.nunique()})、前 {pt['前'] * 100:.1f}% 後 {pt['後'] * 100:.1f}%、"
              f"差の差 {pt['差の差(全対照)'] * 100:.1f}、前の状態でそろえた {pt['差の差(前の状態でそろえた対照)'] * 100:.1f}、"
              f"前の状態の内訳 {pd.Series(tst).value_counts().to_dict()}")
R2 = pd.DataFrame(rows2)
R2.to_csv("data/derived/testfail_outcomes_within.csv", index=False)
print(R2.round(2).to_string(index=False))

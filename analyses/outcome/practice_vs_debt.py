"""MMM3: 人のやり方と、その後の結果(負債)を結びつける。人の判定・アンケートは使わず、行動の跡だけで。

問い
  (1) merge(PR の取り込み)を人が持つリポジトリと任せるリポジトリで、エージェントの書いたコードが後でバグ修正・取り消しされる率は違うか。
  (2) 人がエージェントを止めて直させた(または中断して指示した)セッションと、黙って通したセッションで、
      そのセッションでエージェントが書いたコードの後の負債は違うか。

やったこと
  共通: 書き込み単位 W = data/derived/debt_churn.parquet の 1 行(commit × ファイル、観測窓 14 日あり)。主に attr='agent_only'
        (エージェントだけが書いた)を見る。結果は debt_strict(14 日以内の別セッションのバグ修正・取り消しが W の行を消した)、
        参考に debt_any(書き直し churn を含む)と churn。
        W → セッション: commits.parquet(status='ok')の checkpoint_pk → checkpoints.session_pks(同じ sha の行は和)。
        セッションの人・編集数: tool_calls_cond.parquet(is_entireio を除く)。W の人 = 結びつくセッションの人の最頻。
  (1) リポジトリの型: self_merge_prs.csv(unknown を除く)を repo ごとに merge の時刻で並べ、PR 6 本以上のリポジトリを前半・後半に分け、
        前半の human_merged の平均 ≥ 0.8 → 人が持つ、≤ 0.2 → 任せる、間 → 混ぜる(familiarity.py の末尾と同じ)。
      名前の照合: debt_churn の repo_id を小文字にして self_merge の代表名と照合。合わなければ、その W の commit に結びつくセッションの
        sessions.repo_id(小文字)で照合する(self_merge が改名をまとめたのと同じ手がかり)。照合できた・できない数を表示。
      比べ: (a) 素の W 単位の率、リポジトリ 1 票の平均。(b) 時期の前後: 型を決めた前半より後(後半の最初の PR の merge 以降)の W だけ。
        (c) そろえた比べ: リポジトリの規模(書き込み単位の数)・期間(最初〜最後の W の日数)・エージェントの割合(agent_only の W / 全 W)
            をそれぞれ中央値で 2 つに、言語(最も多いソースの拡張子: ts/js 系・py・他)で 3 つに分けた層の中での差(層の重み n1*n0/(n1+n0))。
            と、W 単位の線形確率モデル(型 + log 規模 + log 期間 + エージェントの割合 + 言語 + ファイルの種類 + log 追加行)。
        (d) 同じ人の中: リポジトリの人(self_merge の user_id の最頻)が、人が持つリポジトリと任せるリポジトリの両方を持つ場合の人の中の差。
        (e) 型が前半と後半で変わったリポジトリの数(少なければ前後の比べはしない)。
        区間はリポジトリを単位(d は人を単位)にした bootstrap(2000 回、seed 0)。
  (2) セッションの印(どれも既存の判定を使う。新しい正規表現は作っていない):
        直させた   : veto_labels.label_k3 = '直させた'(確認画面で拒否し、その後に別のやり方で同じことをさせた)
        やめさせた : veto_labels.label_k3 = 'やめさせた'
        中断して指示: turn_interrupts で中断の後の発話が 対象/場所/文面/やり方の指定・誤りの指摘・不要・待って・自分で のどれか
        介入あり(主) = 直させた か 中断して指示。参考に「止めた(やめさせた も含む)」。
        黙って通した(対照) = tool_calls_cond に拒否・中断(outcome != 'ok')が 1 つも無く、turn_interrupts にも 1 つも無いセッション。
      W の扱い: 結びつくセッションのどれかが介入ありなら介入あり。全部が黙って通したなら対照。それ以外(印の付かない拒否だけ等)は除く。
        感度: 介入がその commit より前に起きたものだけを介入ありにする版。
      作業の大きさ: そのセッション(群)のファイル編集の数(tool_calls_cond.action='file_edit')と、その commit の W の足した行の合計。
      比べ: (a) 素の W 単位の率。(b) 人×リポジトリの中: 人×リポジトリを層にした差(層の重み n1*n0/(n1+n0)。固定効果の回帰と同じ重み)。
        (c) さらに作業の大きさ(編集数の 4 分位 × commit の行数の 3 分位)をそろえた層の中の差。
        (d) セッション 1 票(セッションの W の負債率の平均)で (b)(c) と同じ。
        区間は人を単位にした bootstrap(2000 回、seed 0)。

使うデータ
  data/derived/debt_churn.parquet(analyses/understanding/debt_churn.py)、data/derived/self_merge_prs.csv(analyses/humanmd/self_merge.py)、
  data/derived/veto_labels.parquet、data/derived/turn_interrupts.parquet、data/derived/tool_calls_cond.parquet、
  data/swe-chat/commits.parquet、checkpoints.parquet、sessions.parquet

出力
  data/derived/practice_vs_debt_merge.csv  (1) の比べ(素・時期・そろえた・人の中)
  data/derived/practice_vs_debt_stop.csv   (2) の比べ(素・人×リポジトリの中・作業の大きさもそろえた)
  data/derived/practice_vs_debt_repos.csv  (1) のリポジトリごとの型・共変量
  data/derived/practice_vs_debt_notice.csv (1) の気づきの偏りの確かめ(下の「追加」)
  data/derived/practice_vs_debt_testfail_samples.csv テスト・ビルド失敗の印の確認用の例(40+40 件)

再現
  docker compose run --rm -T app python analyses/outcome/practice_vs_debt.py
  (前提: debt_churn.py と self_merge.py の出力があること。seed 0、約 1〜2 分)

追加(2026-12-04、気づきの偏りの確かめ): debt_strict は誰かが気づいて直さないと立たないので、(1) の型ごとに
  (a) 気づかなくても立つ印: churn と、エージェントが走らせたテスト・ビルド(tool_calls_cond.action='test_build'・outcome='ok')の結果
      (conversations の tool_result)に失敗の印(FAIL_RE: Exit code ≥1、FAIL/FAILED、"N failed/errors"、error TS、行頭 error:、npm ERR!、
      Traceback、BUILD FAILED、panic: など)がある割合。精度(2026-12-04、seed 0 の 40+40 件を読んだ): 印ありの 40 件中 正しい失敗 35、
      誤り 3(前半の出力に失敗語があり最終的には通った等)・不明 2 → 約 88%。印なしの 40 件中 見落とし 3(Swift の "failed after"、
      Go の型エラー、rustfmt の差分)→ 見落とし 約 8%。例は data/derived/practice_vs_debt_testfail_samples.csv。
  (b) 誰が気づいたか: debt_strict のうち人の発話でバグ・取り消しを言ったもの(bug_prompt・revert_prompt)の割合。
      (b') 修正 commit の書き手(data/derived/file_attr.parquet の 修正 commit × 同じ path の attr)が human_only・mixed の割合。
  (c) 書いてから修正 commit(commits.parquet の commit_date)までの日数。
  出力: data/derived/practice_vs_debt_notice.csv

結果(2026-12-04、agent_only、区間は 95% bootstrap)
  (1) PR 6 本以上 50 リポジトリ(人が持つ 28・任せる 15・混ぜる 7)、debt_churn と照合できたのは 33(人が持つ 17・任せる 11 で W 3,462)。
      前半⇔後半で型が入れ替わったリポジトリ 0、両方の型のリポジトリを持つ人 0 → リポジトリの中の前後・人の中の比べはできない。
      debt_strict 素 人が持つ 6.1% / 任せる 3.4%(差 +2.7 [−0.5, +8.2])、リポジトリ 1 票 +3.0 [−0.1, +6.3]、
      型を決めた後の W だけ 1.5% / 2.1%(−0.7 [−2.2, +1.7])、規模・期間・割合・言語の層 −0.2 [−3.7, +6.5]、線形確率 +0.8 [−2.9, +8.6]。
      気づき: churn 8.9 / 5.6(+3.3 [−4.0, +14.1])、テスト・ビルド失敗 23.3 / 19.7(+3.6 [−1.9, +9.9])、人の発話で報告された修正はどちらもほぼ 0
      (88 件中 1・68 件中 0)、修正 commit に人の手 47% / 31%(+16 [−12, +59])、修正まで中央値 2.2 日 / 4.3 日(3 日以内 65% / 44%)。
  (2) agent_only の W 12,858(人 179)。直させた or 中断して指示 の W 4,561(507 セッション)対 黙って通した 4,832(1,029 セッション)。
      debt_strict 素 4.0% / 4.9%(−0.9 [−3.5, +1.4])、人×リポジトリの中 +0.1 [−2.2, +2.6](74 人)、作業の大きさもそろえて +0.3 [−1.8, +3.3]。
      churn 素 4.1 / 7.9(−3.8 [−6.4, −1.5])→ 人×リポジトリの中 −2.7 [−6.1, +1.1]、作業の大きさもそろえて −1.3 [−4.3, +2.1]。
      介入が commit より前のものだけ・直させたのみ・中断のみ・やめさせたも含む の版も同じ形(素では churn が低いが、そろえると区間が 0 をまたぐ。
      例外: 直させたのみの churn は人×リポジトリの中で −3.9 [−7.9, −0.2]、作業の大きさもそろえると −2.3 [−6.4, +0.9])。debt_strict はどの版も差なし。
"""
import json
import warnings
warnings.filterwarnings("ignore", "This pattern is interpreted")

import duckdb
import numpy as np
import pandas as pd

B = 2000
rng = np.random.default_rng(0)
pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 30)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")


# ---------- bootstrap の道具 ----------
def strat_diff(n1, s1, n0, s0, weight="treated"):
    """層ごとの (n, 負債数) から、両側がある層だけで差の重み付き平均。n*, s* は 層 の配列。"""
    ok = (n1 > 0) & (n0 > 0)
    if not ok.any():
        return np.nan, 0
    d = s1[ok] / n1[ok] - s0[ok] / n0[ok]
    # 2026-12-04: 介入側の W 数で重むと対照の少ない層が効きすぎて振れたため、層の重みを n1*n0/(n1+n0)(固定効果の回帰と同じ重み)にした
    w = n1[ok] * n0[ok] / (n1[ok] + n0[ok]) if weight == "treated" else np.ones(ok.sum())
    return float((d * w).sum() / w.sum()), int(ok.sum())


def boot_strat(df, cluster, stratum, g, y, weight="treated"):
    """df の行(W)を cluster ごとの (stratum, g) の件数・負債数にまとめ、cluster を引き直して strat_diff を再計算。"""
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
        return strat_diff(out[0], out[1], out[2], out[3], weight)

    pt, ns = est(np.ones(nC))
    bs = [est(rng.multinomial(nC, np.ones(nC) / nC).astype(float))[0] for _ in range(B)]
    bs = np.array(bs)
    bs = bs[~np.isnan(bs)]
    return pt, np.percentile(bs, 2.5), np.percentile(bs, 97.5), ns


def boot_ols(df, cluster, y, X):
    """W 単位の線形確率モデルの第 1 列の係数。cluster を引き直す bootstrap。"""
    Xm = X.to_numpy(float)
    yv = df[y].to_numpy(float)
    ci = pd.factorize(df[cluster])[0]
    nC = ci.max() + 1

    def est(wc):
        w = np.sqrt(wc[ci])
        return np.linalg.lstsq(Xm * w[:, None], yv * w, rcond=None)[0][0]

    pt = est(np.ones(nC))
    bs = [est(rng.multinomial(nC, np.ones(nC) / nC).astype(float)) for _ in range(B)]
    return pt, np.percentile(bs, 2.5), np.percentile(bs, 97.5)


# ---------- 共通: W とセッション ----------
D = con.sql("select * from 'data/derived/debt_churn.parquet'").df()
D["date"] = pd.to_datetime(D.date, utc=True)
print(f"書き込み単位 W {len(D)}(agent_only {int((D.attr == 'agent_only').sum())}、mixed {int((D.attr == 'mixed').sum())})、リポジトリ {D.repo_id.nunique()}")

cm = con.sql("""select distinct c.commit_sha sha, u.sid session_id from 'data/swe-chat/commits.parquet' c
                join 'data/swe-chat/checkpoints.parquet' k on k.checkpoint_pk = c.checkpoint_pk,
                unnest(from_json(k.session_pks, '["VARCHAR"]')) u(sid) where c.status = 'ok'""").df()
cm = cm[cm.sha.isin(set(D.sha))]
ses = con.sql("""select session_id, any_value(user_id) user_id, min(timestamp) st, sum((action = 'file_edit')::int) n_edit,
                        sum((outcome <> 'ok')::int) n_notok
                 from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1""").df()
srepo = con.sql("select session_id, lower(repo_id) srepo from 'data/swe-chat/sessions.parquet' where repo_id is not null").df()

# ======================================================================
# (1) merge の持ち主とリポジトリの負債
# ======================================================================
print("\n========== (1) merge を人が持つリポジトリ / 任せるリポジトリ ==========")
pr = pd.read_csv("data/derived/self_merge_prs.csv")
pr = pr[~pr.unknown.astype(bool)].copy()
pr["merged_at"] = pd.to_datetime(pr.merged_at, utc=True)
pr = pr.sort_values(["repo", "merged_at", "n"], kind="stable")
pr["i"] = pr.groupby("repo").cumcount()
pr["nr"] = pr.groupby("repo").n.transform("size")
q = pr[pr.nr >= 6].copy()
q["h"] = np.where(q.i < q.nr / 2, "h1", "h2")
hh = q.groupby(["repo", "h"]).human_merged.mean().unstack()
hh["t_mid"] = q[q.h == "h2"].groupby("repo").merged_at.min()
hh["n_pr"] = q.groupby("repo").size()
hh["type"] = np.where(hh.h1 >= 0.8, "人が持つ", np.where(hh.h1 <= 0.2, "任せる", "混ぜる"))
hh["type2"] = np.where(hh.h2 >= 0.8, "人が持つ", np.where(hh.h2 <= 0.2, "任せる", "混ぜる"))
uu = pr[pr.user_id.notna()].groupby("repo").user_id.agg(lambda s: s.mode().iloc[0])
hh["owner"] = uu.reindex(hh.index)
print(f"PR 6 本以上のリポジトリ {len(hh)}: {hh.type.value_counts().to_dict()}")
changed = hh[(hh.type != hh.type2) & hh.type.isin(["人が持つ", "任せる"]) & hh.type2.isin(["人が持つ", "任せる"])]
print(f"前半と後半で 人が持つ ⇔ 任せる が入れ替わったリポジトリ {len(changed)}(混ぜるを挟む変化も含めると {int((hh.type != hh.type2).sum())})"
      " → 入れ替わりが少ないので、リポジトリの中の前後の比べはしない")

# 名前の照合
prset = set(hh.index)
allpr = set(pr.repo.str.lower())
dr = pd.DataFrame({"repo_id": D.repo_id.unique()})
dr["lc"] = dr.repo_id.str.lower()
via = (D[["repo_id", "sha"]].drop_duplicates().merge(cm, on="sha").merge(srepo, on="session_id")
       .groupby("repo_id").srepo.agg(lambda s: sorted(set(s))))
def match(r):
    if r.lc in allpr:
        return r.lc, "名前"
    for c in via.get(r.repo_id, []):
        if c in allpr:
            return c, "セッション"
    return None, None
dr[["prrepo", "how"]] = dr.apply(lambda r: pd.Series(match(r)), axis=1)
print(f"debt_churn のリポジトリ {len(dr)}: self_merge の PR があるリポジトリと照合できた {int(dr.prrepo.notna().sum())}"
      f"(名前 {int((dr.how == '名前').sum())}・セッション経由 {int((dr.how == 'セッション').sum())})、"
      f"PR 6 本以上のリポジトリに当たった {int(dr.prrepo.isin(prset).sum())}")
nomatch = prset - set(dr.prrepo.dropna())
print(f"PR 6 本以上のリポジトリのうち debt_churn に W が無い(照合できない)もの {len(nomatch)}/{len(prset)}")

# リポジトリの共変量
def lang_of(kinds):
    src = kinds[kinds.str.startswith("ソース.")]
    if len(src) == 0:
        return "他"
    k = src.mode().iloc[0].split(".")[1]
    return "ts/js" if k in ("ts", "tsx", "js", "jsx", "mjs") else ("py" if k == "py" else "他")
rc = D.groupby("repo_id").agg(nW=("sha", "size"), d0=("date", "min"), d1=("date", "max"),
                              agent_share=("attr", lambda s: (s == "agent_only").mean()), lang=("kind", lang_of))
rc["span"] = (rc.d1 - rc.d0).dt.total_seconds() / 86400 + 1
rc = rc.join(dr.set_index("repo_id")[["prrepo"]])
rc = rc.join(hh[["type", "h1", "h2", "t_mid", "n_pr", "owner"]], on="prrepo")

A = D[D.attr == "agent_only"].join(rc[["prrepo", "type", "t_mid", "owner", "nW", "span", "agent_share", "lang"]], on="repo_id")
A = A[A.type.isin(["人が持つ", "任せる"])].copy()
A["g"] = (A.type == "人が持つ").astype(int)
A["kg"] = np.where(A.kind.str.startswith("ソース"), "ソース", A.kind)
A["late"] = A.date >= A.t_mid
print(f"比べに使う agent_only の W {len(A)}(人が持つ {int(A.g.sum())}・任せる {int((1 - A.g).sum())})、"
      f"リポジトリ 人が持つ {A[A.g == 1].prrepo.nunique()}・任せる {A[A.g == 0].prrepo.nunique()}")

rows1 = []
def add1(name, df, est, pt, lo, hi, ns, note=""):
    g1, g0 = df[df.g == 1], df[df.g == 0]
    rows1.append(dict(比べ=name, 結果=est, W_持つ=len(g1), W_任せる=len(g0), repo_持つ=g1.prrepo.nunique(), repo_任せる=g0.prrepo.nunique(),
                      率_持つ=g1[est].mean() * 100 if len(g1) else np.nan, 率_任せる=g0[est].mean() * 100 if len(g0) else np.nan,
                      差=pt * 100, lo=lo * 100, hi=hi * 100, 層=ns, 注=note))

for y in ["debt_strict", "debt_any", "churn"]:
    A["one"] = "all"
    add1("素(W 単位)", A, y, *boot_strat(A, "prrepo", "one", "g", y))
    # リポジトリ 1 票
    A["rw"] = 1 / A.groupby("prrepo").sha.transform("size")
    r1 = A.groupby("prrepo").agg(g=("g", "first"), m=(y, "mean"))
    pt = r1[r1.g == 1].m.mean() - r1[r1.g == 0].m.mean()
    bs = []
    idx = r1.index.to_numpy()
    for _ in range(B):
        s = r1.loc[rng.choice(idx, len(idx))]
        bs.append(s[s.g == 1].m.mean() - s[s.g == 0].m.mean())
    add1("リポジトリ 1 票", A, y, pt, np.nanpercentile(bs, 2.5), np.nanpercentile(bs, 97.5), len(r1), "率はW単位、差はリポジトリ平均の差")
    L = A[A.late]
    add1("時期: 型を決めた前半より後の W だけ", L, y, *boot_strat(L, "prrepo", "one", "g", y))
    # そろえた層
    R = rc.loc[A.repo_id.unique()]
    A["st"] = (A.nW > R.nW.median()).astype(str) + (A.span > R.span.median()).astype(str) + \
        (A.agent_share > R.agent_share.median()).astype(str) + A.lang
    add1("そろえた(規模・期間・エージェント割合・言語の層)", A, y, *boot_strat(A, "prrepo", "st", "g", y))
    A["st2"] = A.st + A.kg
    add1("そろえた(上の層 × ファイルの種類)", A, y, *boot_strat(A, "prrepo", "st2", "g", y))
    X = pd.concat([A.g, np.log(A.nW), np.log(A.span), A.agent_share, np.log(A.n_add),
                   pd.get_dummies(A.lang, drop_first=True), pd.get_dummies(A.kg, drop_first=True)], axis=1).assign(c=1.0)
    pt, lo, hi = boot_ols(A, "prrepo", y, X)
    add1("そろえた(線形確率モデル)", A, y, pt, lo, hi, np.nan, "型+log規模+log期間+エージェント割合+言語+種類+log追加行")
    # 同じ人の中
    U = A[A.owner.notna()]
    both = U.groupby("owner").g.nunique()
    U = U[U.owner.isin(both[both == 2].index)]
    if len(U):
        add1("同じ人の中(両方の型のリポジトリを持つ人)", U, y, *boot_strat(U, "owner", "owner", "g", y),
             note=f"人 {U.owner.nunique()}")
    else:
        add1("同じ人の中(両方の型のリポジトリを持つ人)", U, y, np.nan, np.nan, np.nan, 0, "該当する人 0")

R1 = pd.DataFrame(rows1)
R1.to_csv("data/derived/practice_vs_debt_merge.csv", index=False)
print(R1.round(2).to_string(index=False))
rc.reset_index().to_csv("data/derived/practice_vs_debt_repos.csv", index=False)
# 参考: 混ぜる、PR をほぼ使わない(PR 6 本未満・照合なし)のリポジトリの率
ag = D[D.attr == "agent_only"].join(rc[["type"]], on="repo_id")
ag["type"] = ag.type.fillna("PR 6 本未満・PR なし")
print("参考 agent_only の負債率(%):", (ag.groupby("type")[["debt_strict", "debt_any"]].mean() * 100).round(1).assign(
    W=ag.groupby("type").size(), repo=ag.groupby("type").repo_id.nunique()).to_dict("index"))
print("人が持つ/任せる の型の人(owner)で両方を持つ人:", int((A[A.owner.notna()].groupby("owner").g.nunique() == 2).sum()),
      " 型ごとの人の数:", A.groupby("g").owner.nunique().to_dict())

# ---------- (1') 気づきの偏りの確かめ(2026-12-04 追加) ----------
# debt_strict は誰かが気づいて直さないと立たない。任せるリポジトリで少ないのが「気づかれていない」だけかを、
# (a) 気づかなくても立つ印(churn、エージェントが走らせたテスト・ビルドの失敗率)、(b) 誰が気づいたか、(c) 修正までの日数 で見る。
rowsN = []
def addN(name, df, y, note=""):
    pt, lo, hi, ns = boot_strat(df.assign(one="all"), "repo_c", "one", "g", y)
    g1, g0 = df[df.g == 1], df[df.g == 0]
    rowsN.append(dict(比べ=name, 件数_持つ=len(g1), 件数_任せる=len(g0), repo_持つ=g1.repo_c.nunique(), repo_任せる=g0.repo_c.nunique(),
                      率_持つ=g1[y].mean() * 100, 率_任せる=g0[y].mean() * 100, 差=pt * 100, lo=lo * 100, hi=hi * 100, 注=note))

A["repo_c"] = A.prrepo
addN("(a) churn(別セッションの書き直し、W 単位)", A, "churn")
# (a) テスト・ビルドの失敗率。tool_calls_cond の action='test_build'・outcome='ok' の結果(conversations の tool_result)に失敗の印。
FAIL_RE = (r"(?m)^\s*Exit code [1-9]|\bFAIL(ED|URE)?\b|\b[1-9]\d* (failed|failing|failures?|errors?)\b|error TS\d+|^\s*error(\[\w+\])?:"
           r"|npm ERR!|ERR_PNPM|Traceback \(most recent|BUILD FAILED|_exit=[1-9]|exit (code|status):? [1-9]|^\s*panic:|ERROR task failed")
tb = con.sql(f"""select t.tool_call_id, any_value(t.session_id) session_id, any_value(lower(t.repo_id)) lrepo, any_value(t.command) command,
                        any_value(r.content) content
                 from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                   on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
                 where t.action = 'test_build' and not t.is_entireio and t.outcome = 'ok' group by 1""").df()
tb["fail"] = tb.content.fillna("").str.contains(FAIL_RE, regex=True)
tb = tb.merge(srepo, on="session_id", how="left")
tb["repo_c"] = np.where(tb.lrepo.isin(prset), tb.lrepo, np.where(tb.srepo.isin(prset), tb.srepo, None))
tb = tb.join(hh[["type"]], on="repo_c")
print(f"テスト・ビルドの呼び出し(通ったもの){len(tb)}、失敗の印 {tb.fail.mean() * 100:.1f}%、PR 6 本以上のリポジトリに結びつく {int(tb.repo_c.notna().sum())}")
smp = pd.concat([tb[tb.fail].sample(40, random_state=0).assign(判定="失敗"), tb[~tb.fail].sample(40, random_state=0).assign(判定="失敗でない")])
smp["content"] = smp.content.fillna("").str[-600:]
smp[["判定", "command", "content"]].to_csv("data/derived/practice_vs_debt_testfail_samples.csv", index=False)
T = tb[tb.type.isin(["人が持つ", "任せる"])].copy()
T["g"] = (T.type == "人が持つ").astype(int)
T["fail"] = T.fail.astype(int)
addN("(a) エージェントのテスト・ビルドの失敗率(呼び出し単位)", T, "fail", f"セッション 持つ {T[T.g == 1].session_id.nunique()}・任せる {T[T.g == 0].session_id.nunique()}")
# (b) 誰が気づいたか
A["hum"] = (A.bug_prompt | A.revert_prompt).astype(int)
A["selfag"] = ((A.bug_msg | A.revert_msg) & ~(A.bug_prompt | A.revert_prompt)).astype(int)
S = A[A.debt_strict]
addN("(b) 修正のうち人の発話で報告されたもの(bug_prompt・revert_prompt)の割合", S, "hum")
addN("(b) 人が報告した修正の率(全 W あたり)", A, "hum")
addN("(b) メッセージだけの修正(人の発話なし)の率(全 W あたり)", A, "selfag")
# (b') 修正の commit の書き手(file_attr.parquet の、修正 commit × 同じ path の attr)。bug_msg はメッセージの語なので誰が気づいたかは分からない。
#      修正を書いたのがエージェントだけ(agent_only)か、人が入っているか(human_only・mixed)を代わりに見る。
fa = con.sql("select distinct commit_sha fsha, path, attr fattr from 'data/derived/file_attr.parquet'").df()
S = A[A.debt_strict].copy()
S["fsha"] = [next((r[c] for c in ["bug_prompt_sha", "revert_prompt_sha", "bug_msg_sha", "revert_msg_sha"] if isinstance(r[c], str) and r[c]), None)
             for _, r in S.iterrows()]
S = S.merge(fa, on=["fsha", "path"], how="left")
S["fix_human"] = S.fattr.isin(["human_only", "mixed"]).astype(int)
print("(b') 修正 commit の書き手:", S.groupby("g").fattr.value_counts(dropna=False).to_dict())
addN("(b') 修正 commit に人の手が入っている(human_only・mixed)割合", S[S.fattr.notna()], "fix_human")
# (c) 修正までの日数
cd_ = con.sql("select commit_sha sha, min(commit_date) d from 'data/swe-chat/commits.parquet' where status = 'ok' group by 1").df()
CD = dict(zip(cd_.sha, pd.to_datetime(cd_.d, utc=True)))
def fixday(r):
    ds = [CD.get(r[c]) for c in ["bug_msg_sha", "bug_prompt_sha", "revert_msg_sha", "revert_prompt_sha"] if isinstance(r[c], str) and r[c]]
    ds = [x for x in ds if x is not None]
    return (min(ds) - r.date).total_seconds() / 86400 if ds else np.nan
S = A[A.debt_strict].copy()
S["days"] = S.apply(fixday, axis=1)
for k, nm in [(1, "人が持つ"), (0, "任せる")]:
    x = S[S.g == k].days.dropna()
    print(f"(c) 修正までの日数 {nm}: W {len(x)}、中央値 {x.median():.1f} 日、平均 {x.mean():.1f}、3 日以内 {(x <= 3).mean() * 100:.0f}%")
S["d3"] = (S.days <= 3).astype(int)
S = S[S.days.notna()]
addN("(c) 修正が 3 日以内だった割合(debt_strict の W)", S, "d3",
     f"中央値 持つ {S[S.g == 1].days.median():.1f} 日・任せる {S[S.g == 0].days.median():.1f} 日")
RN = pd.DataFrame(rowsN)
RN.to_csv("data/derived/practice_vs_debt_notice.csv", index=False)
print(RN.round(2).to_string(index=False))

# ======================================================================
# (2) 止めて直させた・中断して指示したセッション
# ======================================================================
print("\n========== (2) 止め・中断のあったセッション / 黙って通したセッション ==========")
v = con.sql("select session_id, ts, label_k3 from 'data/derived/veto_labels.parquet' where not is_entireio").df()
ti = con.sql("select * from 'data/derived/turn_interrupts.parquet'").df()
INSTR = ["対象の指定", "場所の指定", "文面の指定", "やり方の指定", "誤りの指摘", "不要", "待って・自分で"]
ti["instr"] = ti[INSTR].fillna(False).any(axis=1)
ev = pd.concat([v[v.label_k3 == "直させた"].assign(kind="直させた")[["session_id", "ts", "kind"]],
                v[v.label_k3 == "やめさせた"].assign(kind="やめさせた")[["session_id", "ts", "kind"]],
                ti[ti.instr].assign(kind="中断して指示")[["session_id", "ts", "kind"]]])
ev["ts"] = pd.to_datetime(ev.ts, utc=True)
print("印の数(セッション):", ev.groupby("kind").session_id.nunique().to_dict())
noisy = set(ses[ses.n_notok > 0].session_id) | set(ti.session_id) | set(v.session_id)
clean = set(ses.session_id) - noisy
print(f"セッション(tool_calls_cond)の数 {len(ses)}、黙って通した {len(clean)}")

W2 = D[D.attr == "agent_only"][["repo_id", "sha", "date", "n_add", "debt_strict", "debt_any", "churn"]].copy()
sh = cm.merge(ses[["session_id", "user_id", "n_edit"]], on="session_id")
W2 = W2[W2.sha.isin(set(sh.sha))]
csize = D.groupby("sha").n_add.sum()
cdate = D.groupby("sha").date.first()
shs = sh.groupby("sha").agg(user_id=("user_id", lambda s: s.mode().iloc[0]), n_edit=("n_edit", "sum"),
                            sids=("session_id", lambda s: set(s)))
evs = ev.groupby(["session_id", "kind"]).ts.min().unstack()


def flag(sids, kinds, before=None):
    for s in sids:
        if s in evs.index:
            for k in kinds:
                t = evs.at[s, k] if k in evs.columns else pd.NaT
                if pd.notna(t) and (before is None or t <= before):
                    return True
    return False


shs["clean"] = shs.sids.map(lambda x: all(s in clean for s in x))
shs["fix_or_instr"] = shs.sids.map(lambda x: flag(x, ["直させた", "中断して指示"]))
shs["stop_any"] = shs.sids.map(lambda x: flag(x, ["直させた", "やめさせた", "中断して指示"]))
shs["fix"] = shs.sids.map(lambda x: flag(x, ["直させた"]))
shs["instr"] = shs.sids.map(lambda x: flag(x, ["中断して指示"]))
shs["fix_or_instr_before"] = [flag(x, ["直させた", "中断して指示"], cdate[s] + pd.Timedelta(minutes=5)) for s, x in zip(shs.index, shs.sids)]
shs["csize"] = csize.reindex(shs.index)
shs["sess"] = shs.sids.map(lambda x: "|".join(sorted(x)))
W2 = W2.join(shs.drop(columns="sids"), on="sha")
W2["ur"] = W2.user_id + "::" + W2.repo_id
W2["eb"] = pd.qcut(W2.n_edit.rank(method="first"), 4, labels=False).astype(str)
W2["cb"] = pd.qcut(W2.csize.rank(method="first"), 3, labels=False).astype(str)
print(f"agent_only の W のうちセッションに結びつく {len(W2)}(人 {W2.user_id.nunique()}・リポジトリ {W2.repo_id.nunique()})")

rows2 = []
for treat in ["fix_or_instr", "fix_or_instr_before", "fix", "instr", "stop_any"]:
    d = W2[W2[treat] | W2.clean].copy()
    if treat == "fix_or_instr_before":  # commit より後にだけ介入があった W は除く(対照にも入れない)
        d = d[~(W2.fix_or_instr & ~W2.fix_or_instr_before).reindex(d.index)]
    d["g"] = d[treat].astype(int)
    for y in ["debt_strict", "debt_any", "churn"]:
        def add2(name, dd, stratum, weight="treated"):
            pt, lo, hi, ns = boot_strat(dd, "user_id", stratum, "g", y, weight)
            g1, g0 = dd[dd.g == 1], dd[dd.g == 0]
            if stratum != "one":
                ss = dd.groupby(stratum).g.nunique()
                inb = dd[dd[stratum].isin(ss[ss == 2].index)]
            else:
                inb = dd
            i1, i0 = inb[inb.g == 1], inb[inb.g == 0]
            rows2.append(dict(介入=treat, 結果=y, 比べ=name, W_介入=len(g1), W_対照=len(g0),
                              層に入ったW_介入=len(i1), 層に入ったW_対照=len(i0), セッション_介入=i1.sess.nunique(), セッション_対照=i0.sess.nunique(),
                              人=inb.user_id.nunique(), 率_介入=i1[y].mean() * 100, 率_対照=i0[y].mean() * 100,
                              差=pt * 100, lo=lo * 100, hi=hi * 100, 層=ns))
        d["one"] = "all"
        add2("素(W 単位)", d, "one")
        add2("人×リポジトリの中", d, "ur")
        d["st"] = d.ur + "|" + d.eb + "|" + d.cb
        add2("人×リポジトリ × 作業の大きさ(編集数4分位×commit行数3分位)", d, "st")
        d["st3"] = d.ur + "|" + d.eb
        add2("人×リポジトリ × 編集数4分位", d, "st3")
        # セッション 1 票
        s1 = d.groupby("sess").agg(user_id=("user_id", "first"), ur=("ur", "first"), eb=("eb", "first"), cb=("cb", "first"),
                                   g=("g", "first"), y=(y, "mean"), sess_=("sess", "first"))
        s1 = s1.rename(columns={"y": y, "sess_": "sess"})
        s1["one"] = "all"
        add2("セッション 1 票・素", s1, "one")
        add2("セッション 1 票・人×リポジトリの中", s1, "ur")
R2 = pd.DataFrame(rows2)
R2.to_csv("data/derived/practice_vs_debt_stop.csv", index=False)
print(R2.round(2).to_string(index=False))

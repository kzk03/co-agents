"""査読 2 回目の指摘 (2) への対応(2026-12-04): merge を人が持つリポジトリの方が素の負債(6.1% 対 3.4%)もテスト失敗(+8.2pt)も悪い向き。
「難しい・危ないリポジトリほど人が merge を持つ」という逆向きの説明が立つかを、型が決まる前(または決まる間)のデータで確かめる。

何をしたか
  リポジトリの型: practice_vs_debt.py (1) と同じ(コードを写した)。self_merge_prs.csv(unknown を除く)を repo ごとに (merged_at, n) で並べ、
    PR 6 本以上のリポジトリを前半・後半に分け、前半の human_merged の平均 ≥ 0.8 → 人が持つ、≤ 0.2 → 任せる(混ぜるは比べから外す)。
  期間(リポジトリごとの切れ目より前):
    前0 = 最初の PR の merge より前(型の材料になる merge がまだ 1 本も無い)
    前3 = 3 本目の PR の merge より前
    前半 = 後半の最初の PR の merge より前(型を決めた期間。型と同時なので逆向きの確かめとしては弱い。参考)
  セッションのリポジトリ: tool_calls_cond の repo_id の最頻(同数は名前順)を小文字に。型のあるリポジトリに当たらなければ
    sessions.parquet の repo_id(小文字)で照合(testfail_outcomes.py と同じ)。セッションは開始時刻が切れ目より前なら期間に入れる。
  リポジトリの難しさ・危なさの変数(期間の中、リポジトリごと):
    テスト・ビルドの失敗率: practice_vs_debt.py の FAIL_RE と同じ判定(tool_calls_cond.action='test_build'・outcome='ok'・is_entireio でない
      呼び出しの tool_result)。呼び出しの時刻が切れ目より前のもの。リポジトリ 1 票は 5 回以上のリポジトリだけ。
    編集の大きさ: セッションあたりのファイル編集の数(action='file_edit')、debt_churn の書き込み単位(commit × ファイル)の足した行の平均(log1p)、
      commit あたりのファイル数(debt_churn の date が切れ目より前)。
    ファイルの数: セッションあたりの編集したファイルの数(file_edit の file_path の種類)、期間の中で編集したファイルの種類の数。
    言語: 期間の中で編集したファイルの拡張子の最頻(ts/js 系・py・他)。
    コントリビュータの数: 期間の中のセッションの人の数(user_id の種類)。参考に merge_rule_written.csv の pr_authors(全期間)。
    セッションの長さ: セッションの最初から最後の呼び出しまでの分(リポジトリの中央値)、セッションあたりの呼び出しの数。
    止めの率: 呼び出しのうち拒否・中断(outcome<>'ok')の割合、止め(拒否・中断)のあるセッションの割合。
    セッションの数。
  比べ: 人が持つ − 任せる のリポジトリ 1 票の平均の差、リポジトリを単位の bootstrap 95% 区間(numpy default_rng(0)、2000 回)。
    テスト失敗は呼び出し単位(まとめた率)の差も。
  そろえた比べ(差のありそうな変数があれば、なくても主なものは出す):
    結果 (i) debt_strict(practice_vs_debt.py と同じ agent_only の W、全期間と後半の W)、
         (ii) 次のセッションの最初のテスト・ビルドの失敗(testfail_outcomes_pairs.csv。+8.2pt の元。S の編集数・ファイル数・テスト回数・日数の共変量)、
         (iii) 後半(後半の最初の PR の merge 以降)のテスト・ビルドの失敗率(呼び出し単位)。
    方法: 単位(W・組・呼び出し)の線形確率モデルに、型 + 期間のリポジトリの変数(1 つずつ、と 前のテスト失敗率 + 編集の大きさ + 止めの率 を同時に)
      を入れた型の係数。区間はリポジトリを単位の bootstrap(2000 回)。変数の無いリポジトリを落とすので、同じ標本の素の差も並べる。
      変数の値の無いリポジトリ(期間にテストが無い等)は落とす。
  乱数の前に表は名前・時刻で並べた。

使ったデータ
  data/derived/self_merge_prs.csv、data/derived/merge_rule_written.csv、data/derived/tool_calls_cond.parquet、data/derived/debt_churn.parquet、
  data/derived/testfail_outcomes_pairs.csv(testfail_outcomes.py の出力)、data/swe-chat/conversations.parquet・sessions.parquet・commits.parquet・
  checkpoints.parquet

出力
  data/derived/merge_reverse_repos.csv   リポジトリ × 期間 の変数(型つき)
  data/derived/merge_reverse.csv         期間 × 変数 ごとの 2 群の平均・差・区間
  data/derived/merge_reverse_adj.csv     結果 × 期間 × そろえた変数 ごとの型の係数(素と並べて)

再現(リポジトリ直下で。practice_vs_debt.py・testfail_outcomes.py の前提と出力があること)
  docker compose run --rm -T app python analyses/outcome/merge_reverse.py

結果(2026-12-04、約 5 分。[ ] はリポジトリを単位の bootstrap 95%)
  型のあるリポジトリ 43(人が持つ 28・任せる 15)、結びつくセッション 2,324、テスト・ビルド 11,948(失敗の印 22.2%)。
  型が決まる前(前0 = 最初の PR より前)の 2 群(人が持つ − 任せる、リポジトリ 1 票):
    テスト失敗率 20.1% 対 17.0%(+3.1 [−10.5, +17.0]、5 回以上の 17・9 リポジトリ)、呼び出しでまとめると 18.8% 対 23.5%(−4.6 [−12.0, +12.6])。
    ファイル数/セッション 13 対 32(−18.6 [−35.4, −2.3])、編集数/セッション 52 対 91(−40 [−104, +35])、セッションの長さ中央値 518 分 対 2,828 分
    (−2,310 [−5,330, +20])、止めのあるセッション 21% 対 38%(−17 [−42, +5])、コントリビュータ 1.1 対 1.1、ts/js 31% 対 13%(+17 [−9, +42])。
    前3(3 本目の PR より前)も同じ形(足した行/W だけ 人が持つ方が小さい −0.36 [−0.70, −0.03])。
    → 人が持つリポジトリが「前から難しい・危ない」印は無い。差のある変数(セッションの大きさ・長さ)はむしろ任せるリポジトリの方が大きい。
  そろえた比べ(型の係数、pt): debt_strict(全期間、素 +2.7 [−0.4, +8.1])は 1 変数ずつそろえて +0.4〜+3.6(どれも区間は 0 付近をまたぐ。
    止めの率(前3)だけ +3.2 [+0.5, +7.8])。3 変数同時は −1.9〜−3.6(残るリポジトリ 14〜21 で不安定)。
    次のセッションの最初のテスト失敗(素 +8.2 [−4.8, +21.1])は セッションの長さでそろえると +0.5〜+1.8、ほかの 1 変数では +3〜+14、3 変数同時で −18〜−20。
    後半のテスト・ビルド失敗(呼び出し、素 +4.9 [−2.2, +12.6])は +2.7〜+7.2。どれも区間が広く、向きはそろえ方で変わる。
"""
import warnings

import duckdb
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", "This pattern is interpreted")
B = 2000
rng = np.random.default_rng(0)
pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

# ---- リポジトリの型(practice_vs_debt.py (1) と同じ)----
pr = pd.read_csv("data/derived/self_merge_prs.csv")
pr = pr[~pr.unknown.astype(bool)].copy()
pr["merged_at"] = pd.to_datetime(pr.merged_at, utc=True)
pr = pr.sort_values(["repo", "merged_at", "n"], kind="stable")
pr["i"] = pr.groupby("repo").cumcount()
pr["nr"] = pr.groupby("repo").n.transform("size")
q = pr[pr.nr >= 6].copy()
q["h"] = np.where(q.i < q.nr / 2, "h1", "h2")
hh = q.groupby(["repo", "h"]).human_merged.mean().unstack()
hh["type"] = np.where(hh.h1 >= 0.8, "人が持つ", np.where(hh.h1 <= 0.2, "任せる", "混ぜる"))
hh["t_mid"] = q[q.h == "h2"].groupby("repo").merged_at.min()
hh["t0"] = q.groupby("repo").merged_at.min()
hh["t3"] = q[q.i == 2].groupby("repo").merged_at.min()
hh.index = hh.index.str.lower()
hh = hh[hh.type.isin(["人が持つ", "任せる"])].sort_index()
prset = set(hh.index)
print(f"PR 6 本以上で型のあるリポジトリ: {hh.type.value_counts().to_dict()}")
WIN = {"前0(最初の PR より前)": "t0", "前3(3 本目の PR より前)": "t3", "前半(型を決めた期間、参考)": "t_mid"}

# ---- セッション ----
ses = con.sql("""select session_id, any_value(user_id) user_id, min(timestamp) st, max(timestamp) en, count(*) n_call,
                        sum((action = 'file_edit')::int) n_edit, count(distinct case when action = 'file_edit' then file_path end) n_file,
                        sum((outcome <> 'ok')::int) n_notok
                 from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1""").df()
rp = con.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio and repo_id is not null group by 1, 2)
                select session_id, lower(repo_id) repo from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
srepo = con.sql("select session_id, lower(repo_id) srepo from 'data/swe-chat/sessions.parquet' where repo_id is not null").df()
ses = ses.merge(rp, on="session_id", how="left").merge(srepo, on="session_id", how="left")
ses["rc"] = np.where(ses.repo.isin(prset), ses.repo, np.where(ses.srepo.isin(prset), ses.srepo, None))
ses = ses[ses.rc.notna()].sort_values(["rc", "st", "session_id"]).reset_index(drop=True)
ses["st"], ses["en"] = pd.to_datetime(ses.st, utc=True), pd.to_datetime(ses.en, utc=True)
ses["len_min"] = (ses.en - ses.st).dt.total_seconds() / 60
print(f"型のあるリポジトリに結びつくセッション {len(ses)}(リポジトリ {ses.rc.nunique()})")
rc_of = dict(zip(ses.session_id, ses.rc))

ed = con.sql("""select session_id, timestamp ts, file_path from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio and action = 'file_edit' and file_path is not null""").df()
ed = ed[ed.session_id.isin(rc_of)].copy()
ed["rc"] = ed.session_id.map(rc_of)
ed["ts"] = pd.to_datetime(ed.ts, utc=True)
ext = ed.file_path.str.extract(r"\.([A-Za-z0-9]+)$")[0].str.lower()
ed["lang"] = np.where(ext.isin(["ts", "tsx", "js", "jsx", "mjs", "cjs"]), "ts/js", np.where(ext == "py", "py", np.where(ext.isna(), None, "他")))

FAIL_RE = (r"(?m)^\s*Exit code [1-9]|\bFAIL(ED|URE)?\b|\b[1-9]\d* (failed|failing|failures?|errors?)\b|error TS\d+|^\s*error(\[\w+\])?:"
           r"|npm ERR!|ERR_PNPM|Traceback \(most recent|BUILD FAILED|_exit=[1-9]|exit (code|status):? [1-9]|^\s*panic:|ERROR task failed")
tb = con.sql("""select t.tool_call_id, any_value(t.session_id) session_id, min(t.timestamp) ts, any_value(r.content) content
                from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                  on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
                where t.action = 'test_build' and not t.is_entireio and t.outcome = 'ok' group by 1""").df()
tb["fail"] = tb.content.fillna("").str.contains(FAIL_RE, regex=True).astype(int)
tb = tb.drop(columns="content")
tb["rc"] = tb.session_id.map(rc_of)
tb = tb[tb.rc.notna()].sort_values(["rc", "ts", "tool_call_id"]).reset_index(drop=True)
tb["ts"] = pd.to_datetime(tb.ts, utc=True)
print(f"型のあるリポジトリのテスト・ビルド {len(tb)}、失敗の印 {tb.fail.mean() * 100:.1f}%")

# debt_churn(W)とリポジトリの照合(practice_vs_debt.py と同じ)
D = con.sql("select * from 'data/derived/debt_churn.parquet'").df()
D["date"] = pd.to_datetime(D.date, utc=True)
cm = con.sql("""select distinct c.commit_sha sha, u.sid session_id from 'data/swe-chat/commits.parquet' c
                join 'data/swe-chat/checkpoints.parquet' k on k.checkpoint_pk = c.checkpoint_pk,
                unnest(from_json(k.session_pks, '["VARCHAR"]')) u(sid) where c.status = 'ok'""").df()
cm = cm[cm.sha.isin(set(D.sha))]
allpr = set(pr.repo.str.lower())
via = (D[["repo_id", "sha"]].drop_duplicates().merge(cm, on="sha").merge(srepo, on="session_id")
       .groupby("repo_id").srepo.agg(lambda s: sorted(set(s))))


def match(r):
    lc = r.lower()
    if lc in allpr:
        return lc
    for c in via.get(r, []):
        if c in allpr:
            return c
    return None


rmap = {r: match(r) for r in sorted(D.repo_id.unique())}
D["rc"] = D.repo_id.map(rmap)
D = D[D.rc.isin(prset)].sort_values(["rc", "date", "sha", "path"]).reset_index(drop=True)

# ---- 期間ごとのリポジトリの変数 ----
users_all = pd.read_csv("data/derived/merge_rule_written.csv")
users_all["repo"] = users_all.repo.str.lower()
pra = users_all.set_index("repo").pr_authors


def lang_mode(s):
    s = s.dropna()
    return s.value_counts().sort_index().idxmax() if len(s) else None  # 同数は名前順


VARS = ["セッション数", "テスト失敗率", "テスト回数", "編集数/セッション", "ファイル数/セッション", "編集したファイルの種類", "足した行/W(log1p)",
        "ファイル/commit", "コントリビュータ数", "セッションの長さ(分、中央値)", "呼び出し/セッション", "止めの率(呼び出し)", "止めのあるセッションの割合"]
R = []
for wn, col in WIN.items():
    for repo, r in hh.iterrows():
        cut = r[col]
        s = ses[(ses.rc == repo) & (ses.st < cut)]
        t_ = tb[(tb.rc == repo) & (tb.ts < cut)]
        e = ed[(ed.rc == repo) & (ed.ts < cut)]
        w = D[(D.rc == repo) & (D.date < cut)]
        R.append({"期間": wn, "repo": repo, "type": r.type, "g": int(r.type == "人が持つ"), "セッション数": len(s),
                  "テスト失敗率": t_.fail.mean() if len(t_) >= 5 else np.nan, "テスト回数": len(t_),
                  "編集数/セッション": s.n_edit.mean() if len(s) else np.nan, "ファイル数/セッション": s.n_file.mean() if len(s) else np.nan,
                  "編集したファイルの種類": e.file_path.nunique() if len(s) else np.nan,
                  "足した行/W(log1p)": np.log1p(w.n_add).mean() if len(w) else np.nan,
                  "ファイル/commit": w.groupby("sha").size().mean() if len(w) else np.nan,
                  "コントリビュータ数": s.user_id.nunique() if len(s) else np.nan,
                  "セッションの長さ(分、中央値)": s.len_min.median() if len(s) else np.nan,
                  "呼び出し/セッション": s.n_call.mean() if len(s) else np.nan,
                  "止めの率(呼び出し)": s.n_notok.sum() / s.n_call.sum() if len(s) else np.nan,
                  "止めのあるセッションの割合": (s.n_notok > 0).mean() if len(s) else np.nan,
                  "言語": lang_mode(e.lang), "pr_authors(全期間)": pra.get(repo, np.nan),
                  "テスト呼び出し_n": len(t_), "テスト失敗_n": int(t_.fail.sum())})
R = pd.DataFrame(R)
R.to_csv("data/derived/merge_reverse_repos.csv", index=False)


def boot_mean_diff(x, g):
    x, g = np.asarray(x, float), np.asarray(g, int)
    ok = ~np.isnan(x)
    x, g = x[ok], g[ok]
    if (g == 1).sum() < 2 or (g == 0).sum() < 2:
        return np.nan, np.nan, np.nan, np.nan, np.nan, 0, 0
    pt = x[g == 1].mean() - x[g == 0].mean()
    bs = []
    for _ in range(B):
        ix = rng.integers(0, len(x), len(x))
        xx, gg = x[ix], g[ix]
        if (gg == 1).any() and (gg == 0).any():
            bs.append(xx[gg == 1].mean() - xx[gg == 0].mean())
    return x[g == 1].mean(), x[g == 0].mean(), pt, np.percentile(bs, 2.5), np.percentile(bs, 97.5), int((g == 1).sum()), int((g == 0).sum())


rows = []
for wn in WIN:
    Rw = R[R.期間 == wn]
    for vname in VARS + ["pr_authors(全期間)", "言語=ts/js", "言語=py", "言語=他"]:
        if vname.startswith("言語="):
            has = Rw.言語.notna()
            x = np.where(has, (Rw.言語 == vname.split("=")[1]).astype(float), np.nan)
        else:
            x = Rw[vname].to_numpy(float)
            if vname != "セッション数" and vname != "テスト回数":
                x = np.where(Rw.セッション数.to_numpy() > 0, x, np.nan)
        m1, m0, pt, lo, hi, n1, n0 = boot_mean_diff(x, Rw.g)
        rows.append(dict(期間=wn, 変数=vname, 単位="リポジトリ 1 票", 人が持つ=m1, 任せる=m0, 差=pt, lo=lo, hi=hi, repo_持つ=n1, repo_任せる=n0))
    # テスト失敗の呼び出し単位(まとめた率)
    Rt = Rw[Rw.テスト呼び出し_n > 0].reset_index(drop=True)
    n_, f_, g_ = Rt.テスト呼び出し_n.to_numpy(float), Rt.テスト失敗_n.to_numpy(float), Rt.g.to_numpy()

    def pooled(wt):
        a = (wt * f_ * g_).sum() / (wt * n_ * g_).sum()
        b = (wt * f_ * (1 - g_)).sum() / (wt * n_ * (1 - g_)).sum()
        return a, b
    a, b = pooled(np.ones(len(Rt)))
    bs = [np.subtract(*pooled(np.bincount(rng.integers(0, len(Rt), len(Rt)), minlength=len(Rt)).astype(float))) for _ in range(B)]
    rows.append(dict(期間=wn, 変数="テスト失敗率", 単位="呼び出し(まとめた率)", 人が持つ=a, 任せる=b, 差=a - b, lo=np.nanpercentile(bs, 2.5),
                     hi=np.nanpercentile(bs, 97.5), repo_持つ=int(g_.sum()), repo_任せる=int((1 - g_).sum()),
                     注=f"呼び出し 持つ {int((n_ * g_).sum())}・任せる {int((n_ * (1 - g_)).sum())}"))
C = pd.DataFrame(rows)
C.to_csv("data/derived/merge_reverse.csv", index=False)
print("\n期間ごとのリポジトリの難しさ・危なさ(人が持つ − 任せる、リポジトリを単位の bootstrap 95%):")
print(C.round(3).to_string(index=False))


# ---- そろえた比べ ----
def boot_ols(df, cluster, y, X):
    """線形確率モデルの第 1 列(型)の係数。cluster を引き直す bootstrap(cluster ごとの X'X・X'y を回数で重みづけて足す)。"""
    Xm = X.to_numpy(float)
    yv = df[y].to_numpy(float)
    ci = pd.factorize(df[cluster])[0]
    nC = ci.max() + 1
    p = Xm.shape[1]
    xtx = np.zeros((nC, p, p))
    xty = np.zeros((nC, p))
    np.add.at(xtx, ci, Xm[:, :, None] * Xm[:, None, :])
    np.add.at(xty, ci, Xm * yv[:, None])

    def est(wc):
        return np.linalg.lstsq(np.tensordot(wc, xtx, 1), np.tensordot(wc, xty, 1), rcond=None)[0][0]
    pt = est(np.ones(nC))
    bs = [est(rng.multinomial(nC, np.ones(nC) / nC).astype(float)) for _ in range(B)]
    return pt, np.percentile(bs, 2.5), np.percentile(bs, 97.5)


ADJ = {"前のテスト失敗率": ["テスト失敗率"], "編集の大きさ": ["編集数/セッション", "足した行/W(log1p)"], "ファイルの数": ["ファイル数/セッション"],
       "コントリビュータ数": ["コントリビュータ数"], "セッションの長さ": ["セッションの長さ(分、中央値)"], "止めの率": ["止めの率(呼び出し)"],
       "言語": ["言語"], "前のテスト失敗率+編集の大きさ+止めの率": ["テスト失敗率", "編集数/セッション", "足した行/W(log1p)", "止めの率(呼び出し)"]}

# 結果 (i) debt_strict(agent_only W)
A = D[D.attr == "agent_only"].copy()
A = A.join(hh[["type", "t_mid"]], on="rc")
A["g"] = (A.type == "人が持つ").astype(int)
A["y"] = A.debt_strict.astype(float)
# 結果 (ii) 次のセッションの最初のテスト(testfail_outcomes_pairs.csv)
P = pd.read_csv("data/derived/testfail_outcomes_pairs.csv")
P = P[P.mtype_S.isin(["人が持つ", "任せる"])].copy()
P["rc"] = P.s.map(rc_of)
P = P[P.rc.isin(prset)].sort_values(["rc", "s"]).reset_index(drop=True)
P["g"] = (P.mtype_S == "人が持つ").astype(int)
P["y"] = P.y.astype(float)
P["ts"] = P.s.map(dict(zip(ses.session_id, ses.st)))
P = P.join(hh[["t_mid"]], on="rc")
# 結果 (iii) 後半のテスト失敗(呼び出し)
T = tb.join(hh[["type", "t_mid"]], on="rc")
T["g"] = (T.type == "人が持つ").astype(int)
T["y"] = T.fail.astype(float)
OUT = {"(i) debt_strict(agent_only W、全期間)": (A, None, "date"),
       "(i') debt_strict(agent_only W、後半)": (A, "late", "date"),
       "(ii) 次のセッションの最初のテスト失敗(+8.2pt の元、全期間)": (P, None, "ts"),
       "(ii') 同、後半": (P, "late", "ts"),
       "(iii) 後半のテスト・ビルドの失敗(呼び出し)": (T, "late", "ts")}


def base_cov(d, oname):
    if "n_edit_S" in d:
        return pd.DataFrame({"le": np.log1p(d.n_edit_S), "lf": np.log1p(d.n_file_S), "lt": np.log1p(d.n_test_S),
                             "lg": np.log1p(d.gap_days.clip(lower=0))}, index=d.index)
    return pd.DataFrame(index=d.index)


rows = []
for oname, (d0, per, tcol) in OUT.items():
    d0 = d0[d0[tcol] >= d0.t_mid] if per == "late" else d0
    for wn in ["前0(最初の PR より前)", "前3(3 本目の PR より前)", "前半(型を決めた期間、参考)"]:
        Rw = R[R.期間 == wn].set_index("repo")
        for an, cols in ADJ.items():
            d = d0.join(Rw[cols], on="rc")
            if cols == ["言語"]:
                d = d[d.言語.notna()]
                Xc = pd.get_dummies(d.言語, drop_first=True, dtype=float)
            else:
                d = d.dropna(subset=cols)
                Xc = d[cols].astype(float)
            d = d.reset_index(drop=True)
            Xc = Xc.reset_index(drop=True)
            if d.g.nunique() < 2 or d.rc.nunique() < 6:
                continue
            bc = base_cov(d, oname).reset_index(drop=True)
            X0 = pd.concat([d.g.astype(float), bc], axis=1).assign(c=1.0)
            X1 = pd.concat([d.g.astype(float), bc, Xc], axis=1).assign(c=1.0)
            p0, l0, h0 = boot_ols(d, "rc", "y", X0)
            p1, l1, h1 = boot_ols(d, "rc", "y", X1)
            rows.append(dict(結果=oname, 期間=wn, そろえた=an, 単位=len(d), repo_持つ=d[d.g == 1].rc.nunique(), repo_任せる=d[d.g == 0].rc.nunique(),
                             率_持つ=d[d.g == 1].y.mean() * 100, 率_任せる=d[d.g == 0].y.mean() * 100,
                             差_同じ標本=p0 * 100, lo0=l0 * 100, hi0=h0 * 100, 差_そろえた=p1 * 100, lo=l1 * 100, hi=h1 * 100))
J = pd.DataFrame(rows)
J.to_csv("data/derived/merge_reverse_adj.csv", index=False)
print("\nそろえた比べ(型の係数、pt、リポジトリを単位の bootstrap 95%。差_同じ標本 = そろえる変数の無いリポジトリを落とした同じ標本での素(+ (ii) は S の共変量)):")
print(J.round(1).to_string(index=False))

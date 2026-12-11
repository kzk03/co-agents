"""NNN2: 行動は「人」で決まるか「リポジトリ(プロジェクト)」で決まるか(一般化できるか、プロジェクト次第か)。

何をしたか
  5 つの行動それぞれについて、行動の差のうち「人の違い」で説明される分と「リポジトリの違い」で説明される分を分けた。
  (1) 人が自分で commit した(commit が起きたセッションごとに 0/1。lib/self_commit.py の sessions())
  (2) 人が自分で push した(push が起きたセッションごとに 0/1。analyses/humanmd/self_push.py と同じ判定をここで作り直す)
  (3) 重い行為の前にエージェントが聞いた(ask_units の機会ごとに 0/1。strict かつ cell != '除外'。権限モード(mode_group)を固定効果に入れる)
  (4) 重い行為を止めた(重い行為の呼び出しごとに 0/1。outcome が rejected / interrupted。perm_mode が default / acceptEdits のものだけ、perm_mode を固定効果に入れる)
      重い行為 = git_commit, git_push, gh_pr_create, gh_pr_merge, deploy, publish, delete, pkg_install(analyses/trends/trends.py と同じ)
  (5) 人が push した commit が main / master 上か(人が push したセッションごとに 0/1。commits.branch が 'main' か 'master' の commit が 1 つ以上)

  対象の単位(セル)= 人 × リポジトリ。セッションが 3 以上(行動 (3)(4) は機会・呼び出しのあるセッションが 3 以上)のセルだけ使う。
  「複数リポジトリの人」= そのようなセルを 2 つ以上持つ人、「複数人のリポジトリ」= そのようなセルを 2 つ以上持つリポジトリ。

方法 A(分散の分解): 0/1 の結果に、人とリポジトリの「ランダム切片」を同時に入れた線形混合モデル(statsmodels MixedLM、REML)。
  人とリポジトリは交差している(同じ人が複数リポジトリ、同じリポジトリに複数の人)。人とリポジトリを結んだグラフの連結成分を
  group にし、その中で人・リポジトリを分散成分(vc_formula)にする(連結成分をまたいだ相関は無いので結果は同じで、計算が速い)。
  人の割合 = σ人² /(σ人² + σリポ² + σ残り²)、リポジトリの割合 = σリポ² / 同、
  「人とリポジトリの差のうち人の分」= σ人² /(σ人² + σリポ²)。
  人とリポジトリを分けられるのは、複数リポジトリの人と複数人のリポジトリがあるからなので、そのどちらかに属するセルだけで当てる(主)。
  全セルで当てた値も出す(感度)。
  95% CI: 人とリポジトリの連結成分を復元抽出するブートストラップ(複製した成分の人・リポジトリは別として扱う)、200 回、seed 0。
  感度: user_inferred(user_id をリポジトリの持ち主から推定)のセッションを除いて当て直す(点推定のみ)。
  確かめ: ロジスティック版(statsmodels BinomialBayesMixedGLM、変分ベイズ)で潜在尺度の割合(残り = π²/3)。

方法 B(組の一致、説明しやすい版): セルごとの割合を作り、
  同じ人・別リポジトリの組 / 同じリポジトリ・別の人の組 / 人もリポジトリも別の組(基準)で、型の一致と割合の差(絶対値)を比べる。
  型: (1)(2)(5) は ほぼ自分で(80% 以上)/ 混ぜる / ほぼ任せる(20% 以下)(5 は main 80% 以上 / 混ぜる / 20% 以下)。
      (3)(4) は割合が小さいので、全セルの中央値より上 / 以下 の 2 型。
  並べ替え検定: セルの割合はそのままで人(またはリポジトリ)のラベルを並べ替え(2000 回、seed 0)、同じ人(リポジトリ)の組の差が
  偶然でこれだけ小さくなる確率(片側 p)。

使ったデータ
  data/derived/tool_calls_cond.parquet: session_id, user_id, repo_id, user_inferred, action, outcome, perm_mode, is_entireio
    (is_entireio を除く。セッションの repo_id は 1 つ)
  data/swe-chat/checkpoints.parquet(checkpoint_pk, session_pks, commit_count)、data/swe-chat/commits.parquet(checkpoint_pk, status, branch, author_name, commit_message)
  data/derived/ask_units.parquet: session_id, user_id, asked, strict, cell, mode_group
  件数は実行時に出力し、data/derived/person_vs_repo_counts.csv に書く。

出力
  data/derived/person_vs_repo.csv       方法 A(行動ごとの割合と CI、感度、ロジスティック版)
  data/derived/person_vs_repo_pairs.csv 方法 B(組の種類ごとの一致・差・p)
  data/derived/person_vs_repo_counts.csv 件数(セル、人、リポジトリ、複数リポジトリの人とそのうち user_inferred の人など)

再現
  前提: data/derived/tool_calls_cond.parquet と data/derived/ask_units.parquet ができていること(既存のパイプラインが作る)。
  docker compose run --rm -T app python analyses/generalize/person_vs_repo.py
  乱数: ブートストラップと並べ替えは numpy default_rng(0)。正規表現は lib/self_commit.py の BOT(既存・検証済み)以外使わない。
"""
import itertools
import sys
import warnings

import duckdb
import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
import statsmodels.formula.api as smf
from statsmodels.genmod.bayes_mixed_glm import BinomialBayesMixedGLM

sys.path.insert(0, "lib")
from self_commit import sessions  # noqa: E402

warnings.filterwarnings("ignore")
pd.set_option("display.width", 250)
MIN_S = 3
NBOOT = int(__import__("os").environ.get("NBOOT", 200))
NPERM = int(__import__("os").environ.get("NPERM", 2000))
HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "deploy", "publish", "delete", "pkg_install")
con = duckdb.connect()
sinfo = con.sql("""select session_id, any_value(repo_id) repo_id, bool_or(user_inferred) inferred
                   from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1""").df()

# ---------- 行動ごとの行(0/1)を作る ----------
data = {}
# (1) 人が自分で commit
c = sessions(con).merge(sinfo, on="session_id")
data["1 自分で commit"] = (c.assign(y=c.self.astype(float))[["session_id", "user_id", "repo_id", "y"]], None, "keeper")

# (2) 人が自分で push(analyses/humanmd/self_push.py と同じ判定)
s = con.sql("""select session_id, any_value(user_id) user_id, sum((action = 'git_push' and outcome = 'ok')::int) ok
               from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1""").df()
pushed = con.sql("select distinct checkpoint_pk from 'data/swe-chat/commits.parquet' where status = 'ok'").df().checkpoint_pk
cp = con.sql("""select checkpoint_pk, unnest(from_json(session_pks, '["VARCHAR"]')) session_id
                from 'data/swe-chat/checkpoints.parquet' where commit_count > 0""").df()
cp = cp[cp.checkpoint_pk.isin(pushed)].merge(s[["session_id", "ok"]], on="session_id", how="left")
g = cp.groupby("checkpoint_pk").agg(unknown=("ok", lambda x: x.isna().any()), agent=("ok", lambda x: (x.fillna(0) > 0).any()))
human = g[~g.unknown & ~g.agent].index
hs = set(cp[cp.checkpoint_pk.isin(human)].session_id)
s["human_cp"] = s.session_id.isin(hs)
s = s[s.human_cp | (s.ok > 0)].copy()
s["y"] = (s.human_cp & (s.ok == 0)).astype(float)
s = s.merge(sinfo, on="session_id")
data["2 自分で push"] = (s[["session_id", "user_id", "repo_id", "y"]], None, "keeper")

# (5) 人が push した commit が main / master 上か(人が push したセッションだけ)
mainck = set(con.sql("""select distinct checkpoint_pk from 'data/swe-chat/commits.parquet'
                        where status = 'ok' and branch in ('main', 'master')""").df().checkpoint_pk)
hp = cp[cp.checkpoint_pk.isin(human)].copy()
hp["main"] = hp.checkpoint_pk.isin(mainck)
m = hp.groupby("session_id").main.any().astype(float).rename("y").reset_index()
m = m[m.session_id.isin(s[s.y == 1].session_id)].merge(s[["session_id", "user_id", "repo_id"]], on="session_id")
data["5 人の push が main 上"] = (m[["session_id", "user_id", "repo_id", "y"]], None, "keeper")

# (3) 重い行為の前に聞いた
a = pd.read_parquet("data/derived/ask_units.parquet", columns=["session_id", "user_id", "asked", "strict", "cell", "mode_group"])
a = a[a.strict.astype(bool) & (a.cell != "除外")].drop(columns="user_id").merge(sinfo, on="session_id")  # merge で entireio が落ちる
uid = con.sql("select session_id, any_value(user_id) user_id from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1").df()
a = a.merge(uid, on="session_id")
a["y"] = a.asked.astype(float)
a["mode"] = a.mode_group.fillna("記録なし")
data["3 重い行為の前に聞いた"] = (a[["session_id", "user_id", "repo_id", "y", "mode"]], "C(mode)", "median")

# (4) 重い行為を止めた(default / acceptEdits のみ)
st = con.sql(f"""select session_id, user_id, repo_id, perm_mode mode, (outcome in ('rejected','interrupted'))::double y
                 from 'data/derived/tool_calls_cond.parquet'
                 where not is_entireio and action in {HEAVY} and perm_mode in ('default', 'acceptEdits')""").df()
data["4 重い行為を止めた(default/acceptEdits)"] = (st, "C(mode)", "median")


# ---------- 共通の道具 ----------
def eligible(d):
    """セッション 3 以上のセルだけ残し、複数リポジトリの人・複数人のリポジトリの印を付ける"""
    ns = d.groupby(["user_id", "repo_id"]).session_id.nunique().rename("ns").reset_index()
    ns = ns[ns.ns >= MIN_S]
    d = d.merge(ns[["user_id", "repo_id"]], on=["user_id", "repo_id"])
    mu = ns.groupby("user_id").size()
    mr = ns.groupby("repo_id").size()
    d["mu"] = d.user_id.map(mu) >= 2
    d["mr"] = d.repo_id.map(mr) >= 2
    return d


def comp(d):
    u = pd.factorize(d.user_id)[0]
    r = pd.factorize(d.repo_id)[0]
    nu = u.max() + 1
    n = nu + r.max() + 1
    gph = coo_matrix((np.ones(len(d)), (u, nu + r)), shape=(n, n))
    return connected_components(gph, directed=False)[1][u]


def fit(d, fe):
    d = d.copy()
    d["grp"] = comp(d)
    f = "y ~ 1" + (" + " + fe if fe else "")
    md = smf.mixedlm(f, d, groups="grp", re_formula="0",
                     vc_formula={"person": "0 + C(user_id)", "repo": "0 + C(repo_id)"})
    r = md.fit(reml=True, method=["lbfgs"])
    names = md.exog_vc.names
    vc = dict(zip(names, r.vcomp))
    vp, vr, ve = vc["person"], vc["repo"], r.scale
    tot = vp + vr + ve
    return vp / tot, vr / tot, vp / (vp + vr) if vp + vr > 0 else np.nan


def boot(d, fe, rng):
    """連結成分(人とリポジトリでつながったかたまり)を復元抽出する。かたまり同士は独立なので、
    人だけを抽出して同じリポジトリに複製の人を作る(=見かけの「複数人のリポジトリ」が増える)ゆがみが出ない。"""
    d = d.assign(grp=comp(d))
    gs = d.grp.unique()
    by = dict(tuple(d.groupby("grp")))
    out = []
    for b in range(NBOOT):
        pick = rng.choice(gs, size=len(gs), replace=True)
        bd = pd.concat([by[g].assign(user_id=by[g].user_id + f"#{i}", repo_id=by[g].repo_id + f"#{i}") for i, g in enumerate(pick)],
                       ignore_index=True)
        try:
            out.append(fit(bd, fe))
        except Exception:
            pass
    return np.array(out)


def logit_vb(d, fe):
    f = "y ~ 1" + (" + " + fe if fe else "")
    md = BinomialBayesMixedGLM.from_formula(f, {"person": "0 + C(user_id)", "repo": "0 + C(repo_id)"}, d)
    r = md.fit_vb()
    sd = np.exp(r.vcp_mean)  # vcp は log SD
    names = md.vcp_names
    v = dict(zip(names, sd ** 2))
    tot = v["person"] + v["repo"] + np.pi ** 2 / 3
    return v["person"] / tot, v["repo"] / tot, v["person"] / (v["person"] + v["repo"])


def pairs(d, kind, rng):
    cell = d.groupby(["user_id", "repo_id"]).y.mean().rename("h").reset_index()
    if kind == "keeper":
        cell["型"] = pd.cut(cell.h, [-0.01, 0.2, 0.8, 1.0], labels=["低", "混", "高"]).astype(str)
    else:
        med = cell.h.median()
        cell["型"] = np.where(cell.h > med, "高", "低")
    U = cell.user_id.to_numpy()
    R = cell.repo_id.to_numpy()
    H = cell.h.to_numpy()
    T = cell["型"].to_numpy()
    i, j = np.triu_indices(len(cell), 1)
    su, sr = U[i] == U[j], R[i] == R[j]
    dh = np.abs(H[i] - H[j])
    eq = T[i] == T[j]
    rows = []
    for name, msk in [("同じ人・別リポジトリ", su & ~sr), ("同じリポジトリ・別の人", sr & ~su), ("人もリポジトリも別(基準)", ~su & ~sr)]:
        rows.append(dict(組=name, 組の数=int(msk.sum()), 型の一致=round(100 * eq[msk].mean(), 1) if msk.any() else np.nan,
                         割合の差=round(100 * dh[msk].mean(), 1) if msk.any() else np.nan))
    # 並べ替え検定(同じ人の組の差、同じリポジトリの組の差が偶然でこれだけ小さくなるか)
    for lab, X, msk0 in [("同じ人・別リポジトリ", U, su & ~sr), ("同じリポジトリ・別の人", R, sr & ~su)]:
        if not msk0.any():
            continue
        obs = dh[msk0].mean()
        cnt = 0
        for _ in range(NPERM):
            Xp = rng.permutation(X)
            same = Xp[i] == Xp[j]
            if lab.startswith("同じ人"):
                mk = same & ~sr
            else:
                mk = same & ~su
            if mk.any() and dh[mk].mean() <= obs:
                cnt += 1
        for rw in rows:
            if rw["組"] == lab:
                rw["並べ替えp"] = round((cnt + 1) / (NPERM + 1), 4)
    return rows


rng = np.random.default_rng(0)
res, prs, cnts = [], [], []
for name, (d, fe, kind) in data.items():
    d0 = d.dropna(subset=["user_id", "repo_id"])
    e = eligible(d0)
    conn = e[e.mu | e.mr]
    cells = e.groupby(["user_id", "repo_id"]).size()
    mu_users = e[e.mu].user_id.unique()
    inf_mu = e[e.mu][["session_id", "user_id"]].drop_duplicates().merge(sinfo[["session_id", "inferred"]], on="session_id").groupby("user_id").inferred.any()
    cnt = dict(行動=name, 行=len(d0), セッション=d0.session_id.nunique(), 人=d0.user_id.nunique(), リポジトリ=d0.repo_id.nunique(),
               セル3以上=len(cells), セル3以上の行=len(e), 複数リポジトリの人=len(mu_users),
               うちuser_inferred=int(inf_mu.sum()), 複数人のリポジトリ=e[e.mr].repo_id.nunique(),
               分けに使う行=len(conn), 分けに使うセル=conn.groupby(["user_id", "repo_id"]).ngroups, 平均=round(d0.y.mean(), 4))
    cs = pd.Series(comp(conn)).value_counts()
    cnt.update(連結成分=len(cs), 最大成分の行=int(cs.max()), 最大成分の人=conn.assign(g=comp(conn)).query("g == @cs.index[0]").user_id.nunique())
    cnts.append(cnt)
    print(f"\n== {name}\n", cnt)
    p_conn = fit(conn, fe)
    p_all = fit(e, fe)
    # 感度: user_id がリポジトリの持ち主から推定されたセッションを除く
    ninf = set(sinfo[~sinfo.inferred.fillna(False).astype(bool)].session_id)
    e2 = eligible(d0[d0.session_id.isin(ninf)])
    c2 = e2[e2.mu | e2.mr]
    try:
        p_ninf = fit(c2, fe)
    except Exception:
        p_ninf = (np.nan,) * 3
    bs = boot(conn, fe, rng)
    lo, hi = np.nanpercentile(bs, 2.5, axis=0), np.nanpercentile(bs, 97.5, axis=0)
    try:
        lg = logit_vb(conn, fe)
    except Exception as ex:
        print("logit failed", ex)
        lg = (np.nan,) * 3
    row = dict(行動=name, 固定効果=fe or "", 行=len(conn),
               人の割合=round(100 * p_conn[0], 1), 人CI=f"{100 * lo[0]:.1f}-{100 * hi[0]:.1f}",
               リポの割合=round(100 * p_conn[1], 1), リポCI=f"{100 * lo[1]:.1f}-{100 * hi[1]:.1f}",
               差のうち人=round(100 * p_conn[2], 1), 差のうち人CI=f"{100 * lo[2]:.1f}-{100 * hi[2]:.1f}",
               ブート成功=len(bs),
               全セル_人=round(100 * p_all[0], 1), 全セル_リポ=round(100 * p_all[1], 1), 全セル_差のうち人=round(100 * p_all[2], 1),
               logit_人=round(100 * lg[0], 1), logit_リポ=round(100 * lg[1], 1), logit_差のうち人=round(100 * lg[2], 1),
               推定ID除く_複数リポの人=c2[c2.mu].user_id.nunique(), 推定ID除く_複数人のリポ=c2[c2.mr].repo_id.nunique(),
               推定ID除く_人=round(100 * p_ninf[0], 1), 推定ID除く_リポ=round(100 * p_ninf[1], 1), 推定ID除く_差のうち人=round(100 * p_ninf[2], 1))
    res.append(row)
    print(row)
    for rw in pairs(e, kind, rng):
        rw["行動"] = name
        prs.append(rw)
        print(rw)

pd.DataFrame(res).to_csv("data/derived/person_vs_repo.csv", index=False)
pd.DataFrame(prs)[["行動", "組", "組の数", "型の一致", "割合の差", "並べ替えp"]].to_csv("data/derived/person_vs_repo_pairs.csv", index=False)
pd.DataFrame(cnts).to_csv("data/derived/person_vs_repo_counts.csv", index=False)
print("\n", pd.DataFrame(cnts).to_string(index=False))
print("\n", pd.DataFrame(res).to_string(index=False))
print("\n", pd.DataFrame(prs)[["行動", "組", "組の数", "型の一致", "割合の差", "並べ替えp"]].to_string(index=False))

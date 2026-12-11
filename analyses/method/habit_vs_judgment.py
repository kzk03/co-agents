"""査読への対応(2026-12-04): 「commit・push は習慣、merge は判断」を同じ単位・同じ指標で測り直す(1)と、
「持ち運べない」(cross_repo_items.py)と主張 25(person_vs_repo.py の方法 B)の食い違いを同じ標本で並べる(2)。

何をしたか
  共通: humanmd_method.load() の t(セッション × 行為)。セッションのリポジトリは tool_calls_cond の repo_id の最頻(同数は名前順、
    familiarity.py と同じ)を小文字にしたもの。人×リポジトリ(組)の中でセッションを開始時刻順に並べ、セッション目 k(最初 = 1)。
  (1) 単位をそろえる
    場面: commit・push = セッション × 行為(y = owned: 自分でやった・止めた・聞かれて人が決めた。感度で y = self: 自分でやった のみ)。
          merge = data/derived/self_merge_prs.csv の squash した PR(unknown を除き user_id のあるもの)。y = human_merged。
          merge の PR の k = その PR の merge の時刻までに始まった、その人×リポジトリのセッションの数(merge の時刻をセッションの並びに落とす)。
          0 になる PR(最初のセッションより前の merge)は 1 にする。感度で k = 人×リポジトリの中の PR 本目。
    「持つ」の定義の違いは残る: commit・push の owned は止め・聞かれて決めたを含み、merge の human_merged は「ログにエージェントの merge が無い」
    (人が自分でやった、に近い)。そのため commit・push の self 版も並べる。
    (a) 慣れ: 始め k ≤ 3、慣れた後 k ≥ 10。行為ごとに両方に場面のある組で、組ごとの割合の差(慣れた後 − 始め)の組 1 票の平均。
        行為×慣れの交互作用 = merge の差 − commit の差 / − push の差 / − commit・push の平均。人を単位の bootstrap(行為をまたいで同じ人を引く)。
    (b) 1 つのモデル: 3 行為の場面を積み、y ~ late×行為 + 組×行為の固定効果(+ 暦の月の固定効果の版)の線形確率モデル。
        重み = 1 / (組×行為×時期の場面数)(組 1 票、主)と 重み 1(場面 1 票、感度)。交互作用は late×merge − late×commit などの係数の差。
        区間は人を単位の bootstrap(familiarity.py の fe_parts/solve と同じく、人ごとの X'WX・X'Wy を回数で重みづけて足す)。
    (c) 同等性: merge の差と交互作用について、bootstrap の 90% 区間(= 有意水準 5% の TOST)が ±5pt・±10pt に収まるか。
        非劣性の片側 p(bootstrap で差 ≤ −δ の割合)も出す。
    (d) 持ち越し(同じ形): 組ごと(と人ごと)に場面を時刻順に並べ、真ん中で前半・後半に分ける(各半分 3 場面以上)。
        前半に人が持つ(h1 ≥ 0.8)組のうち後半も持つ(h2 ≥ 0.8)割合、基準(全体で h2 ≥ 0.8 の割合)、前半に持たない組での割合、
        前半に任せる(h1 ≤ 0.2)組が後半も任せる割合、順位相関。項目の当たり(同じ決まりを 3 行為に): 前半 5 場面以上で
        h1 ≥ 0.8 → 人がやる(当たり h2 ≥ 0.8)、h1 ≤ 0.2 → 任せる(h2 ≤ 0.2)、0.5 ≤ h1 < 0.8 かつ持った場面 2 以上 → 聞いてから(h2 ≥ 0.5)。
  (2) 持ち運びと主張 25 を同じ標本で
    標本: 行為(commit・push)の起きたセッションが 3 以上の組を 2 つ以上持つ人(主張 25 と同じ条件)。組の型 = 自分で(≥0.8)/ 混ぜる / 任せる(≤0.2)。
    指標を 1 つずつ変えて並べる:
      A 主張 25 の形: 同じ人の組のすべての対で型の一致。基準 = 別の人の対(全部の対)。さらに多数派の基準(全組の最多の型を当てる率)。
      B 向きをつける: いちばん後に始めた組(新しいリポジトリ)の型を、それより前に始めた組の型(前の組をまとめた割合から)で当てる。基準 = 多数派の型。
      C B で新しいリポジトリの始め(k ≤ 3)を除く。
      D 項目の当たり(cross_repo_items.py の決まり: 前のリポジトリの場面から behavior_items、当たりは humanmd_eval と同じ閾値)を同じ人に。
        基準 = 多数派(cross_repo_items.py と同じ)。D' は新しいリポジトリの始め(k ≤ 3)を除く。
      それぞれ y = self(主張 25)と y = owned(持ち運び)。人の平均と、人を単位の bootstrap 95% 区間。
使ったデータ
  humanmd_method.load() の入力(data/derived/tool_calls_cond.parquet、veto_labels.parquet、ask_units.parquet、requested_v2.parquet、
  data/swe-chat/checkpoints.parquet・commits.parquet)、data/derived/self_merge_prs.csv(self_merge.py の出力)。
出力
  data/derived/habit_vs_judgment_fam.csv     (1a)(1c) 行為ごとの慣れの差・交互作用・同等性(版ごと)
  data/derived/habit_vs_judgment_model.csv   (1b)(1c) 1 つのモデルの係数・交互作用・同等性
  data/derived/habit_vs_judgment_keep.csv    (1d) 持ち越し(組ごと・人ごと)と項目の当たり
  data/derived/habit_vs_judgment_port.csv    (2) 持ち運びと主張 25 の並べ
再現(リポジトリ直下で。humanmd_method.py・self_merge.py の前提がそろっていること)
  docker compose run --rm -T app python analyses/method/habit_vs_judgment.py
  乱数は numpy default_rng(0)、bootstrap は人を単位に 2000 回。
結果(2026-12-04)
  場面 commit 7158・push 6912・merge 1992 PR(結びつかない PR 7)。
  (1a) 慣れた後 − 始め(組 1 票、pt [95%]): commit −6.3 [−12.1, −0.8]、push −11.2 [−17.0, −5.3]、
       merge(セッション目)−0.7 [−20.7, +18.8](両方の時期がある組 22 だけ)。交互作用 merge − commit・push 平均 +8.0 [−13.2, +28.6]。
       merge の 90% 区間 [−17.6, +16.0] は ±5・±10 に収まらず同等性は言えない。非劣性(−10pt 以上は下がらない)の p = 0.18。
       merge を PR 本目にすると(組 39)+4.2 [−6.3, +13.0]、90% [−4.1, +11.7]: ±10 の同等性は上側で外れるが非劣性 −10 は p = 0.005、
       交互作用 +12.9 [+1.9, +23.0]。commit の下がりは最初のセッションを除くと −2.8 [−8.9, +3.1](±10 で同等)、push は −11.5 のまま。
  (1b) 1 つのモデル(組×行為の FE、組 1 票、暦の月あり): late×commit −6.5、late×push −11.6、late×merge −1.6 [−23.8, +17.3]、
       交互作用 merge − commit・push 平均 +7.4 [−14.7, +27.1]。場面 1 票では +13.7 [−5.4, +27.3]。どの版も 95% 区間が 0 をまたぐ。
  (1d) 持ち越し(人×リポジトリ、各半分 3 場面以上): 前半に持つ組が後半も持つ commit 58% [44, 73](基準 16%)、push 62% [52, 71](30%)、
       merge 27/27 = 100%(57%)。前半に持たない組で後半に持つのは 7%・10%・5%、順位相関 0.6・0.7・0.8。人ごとでも commit 65%・push 64%・merge 26/26。
       同じ決まりの項目の当たり: commit 56%・push 57%・merge 83% [74, 92](self 版の commit 83%・push 70%)。
  (2) 同じ標本(行為の起きたセッション 3 以上の組を 2 つ以上持つ人、commit 45 人・push 47 人): 自分で commit の型の一致は同じ人 74% 対
       別の人 64%(主張 25 の比べ)だが、多数派の型(任せる、78%)には届かない(差 −3 [−13, +9])。前の組 → 新しい組でも 69% 対 80%。
       新しい組の始め(k ≤ 3)を除いても 67% 対 77% で変わらない。自分で push は同じ人 58% 対 別の人 37% 対 多数派 28%、前 → 新 58% 対 31%
       (+28 [+3, +53])で持ち運べる。主張 25 の「89%」は人+リポジトリの差の中の比で、全体の分散では人 42%・リポジトリ 5%・残り 53%。
"""
import itertools
import sys

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

sys.path.insert(0, "analyses/method")
from humanmd_method import behavior_items, load  # noqa: E402

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)
NB = 2000
ACTS3 = ["commit", "push", "merge"]

ses, t, v = load()
rp = duckdb.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and repo_id is not null group by 1, 2)
                   select session_id, lower(repo_id) repo from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
ses = ses.merge(rp, on="session_id").sort_values(["user_id", "repo", "st", "session_id"], kind="stable")
ses["k"] = ses.groupby(["user_id", "repo"]).cumcount() + 1
ses["st"] = pd.to_datetime(ses.st, utc=True)
t = t.drop(columns="st").merge(ses[["session_id", "repo", "k", "st"]], on="session_id")

# ---- 場面の表(3 行為)----
cp = t[t.A.isin(["commit", "push"])][["user_id", "repo", "session_id", "A", "k", "st", "owned", "self"]].copy()
cp["y_owned"], cp["y_self"] = cp.owned.astype(float), cp.self.astype(float)
cp["kp"] = cp.k  # PR 本目の版では commit・push はセッション目のまま
pr = pd.read_csv("data/derived/self_merge_prs.csv")
pr = pr[~pr.unknown.astype(bool) & pr.user_id.notna()].copy()
pr["st"] = pd.to_datetime(pr.merged_at, utc=True)
pr["repo"] = pr.repo.str.lower()
sess_st = ses.groupby(["user_id", "repo"]).st.apply(lambda s: np.sort(s.dt.tz_convert(None).to_numpy().astype("datetime64[ns]")))
ks = []
for r in pr.itertuples():
    a = sess_st.get((r.user_id, r.repo))
    ks.append(np.nan if a is None else np.searchsorted(a, np.datetime64(r.st.tz_convert(None), "ns"), side="right"))
pr["k"] = ks
n_nomatch, n_zero = int(pr.k.isna().sum()), int((pr.k == 0).sum())
pr = pr[pr.k.notna()].copy()
pr["k"] = pr.k.clip(lower=1).astype(int)
pr = pr.sort_values(["user_id", "repo", "st", "n"], kind="stable")
pr["kp"] = pr.groupby(["user_id", "repo"]).cumcount() + 1
mg = pd.DataFrame(dict(user_id=pr.user_id, repo=pr.repo, session_id="PR" + pr.n.astype(str), A="merge", k=pr.k, kp=pr.kp, st=pr.st,
                       y_owned=pr.human_merged.astype(float), y_self=pr.human_merged.astype(float)))
S = pd.concat([cp.drop(columns=["owned", "self"]), mg], ignore_index=True)
S["pair"] = S.user_id + "|" + S.repo
print(f"場面: commit {int((S.A == 'commit').sum())}・push {int((S.A == 'push').sum())}・merge(PR){int((S.A == 'merge').sum())}"
      f"(人×リポジトリに結びつかない PR {n_nomatch}、最初のセッションより前の merge で k=1 にした PR {n_zero})")
rng = np.random.default_rng(0)


def ci(b, lv=95):
    a = (100 - lv) / 2
    return np.percentile(b, a), np.percentile(b, 100 - a)


# ---- (1a)(1c) 組 1 票の差と交互作用 ----
def fam_table(S, ycp, kcol="k", e_max=3, l_min=10, k_min=1):
    d = S[(S[kcol] >= k_min) & ((S[kcol] <= e_max) | (S[kcol] >= l_min))].copy()
    d["y"] = np.where(d.A == "merge", d.y_owned, d[ycp])
    d["ph"] = np.where(d[kcol] <= e_max, "e", "l")
    g = d.groupby(["A", "user_id", "repo", "ph"]).y.mean().unstack().dropna()
    g["diff"] = g["l"] - g["e"]
    g = g.reset_index()
    users = np.sort(g.user_id.unique())
    # 人 × 行為 の差の合計と組の数(bootstrap を速く)
    sm = g.pivot_table(index="user_id", columns="A", values="diff", aggfunc="sum").reindex(users).fillna(0)[ACTS3].to_numpy()
    ct = g.pivot_table(index="user_id", columns="A", values="diff", aggfunc="size").reindex(users).fillna(0)[ACTS3].to_numpy()

    def stat(w):
        m = (w @ sm) / (w @ ct)
        return np.r_[m, m[2] - m[0], m[2] - m[1], m[2] - (m[0] + m[1]) / 2]
    est = stat(np.ones(len(users)))
    bs = np.array([stat(np.bincount(rng.integers(0, len(users), len(users)), minlength=len(users)).astype(float)) for _ in range(NB)])
    names = ["commit", "push", "merge", "merge − commit", "merge − push", "merge − commit・push 平均"]
    rows = []
    for i, nm in enumerate(names):
        lo95, hi95 = ci(bs[:, i], 95)
        lo90, hi90 = ci(bs[:, i], 90)
        r = dict(量=nm, pt=est[i] * 100, lo95=lo95 * 100, hi95=hi95 * 100, lo90=lo90 * 100, hi90=hi90 * 100)
        if i < 3:
            gi = g[g.A == nm]
            r.update(組=len(gi), 人=gi.user_id.nunique(), 始め=gi.e.mean() * 100, 慣れた後=gi.l.mean() * 100)
        for dl in (5, 10):
            r[f"同等±{dl}"] = bool(lo90 > -dl / 100 and hi90 < dl / 100)
            r[f"非劣性p_{dl}"] = float((bs[:, i] <= -dl / 100).mean())
        rows.append(r)
    return pd.DataFrame(rows)


F = []
for name, kw in [("主: セッション目、commit・push は owned", dict(ycp="y_owned")),
                 ("commit・push は self(自分でやった)のみ", dict(ycp="y_self")),
                 ("merge は PR 本目(人×リポジトリの中)", dict(ycp="y_owned", kcol="kp")),
                 ("最初のセッションを除く(始め = 2〜3)", dict(ycp="y_owned", k_min=2)),
                 ("最初のセッションを除く・self", dict(ycp="y_self", k_min=2)),
                 ("境目 始め ≤ 3・慣れた後 ≥ 5", dict(ycp="y_owned", l_min=5)),
                 ("境目 始め ≤ 5・慣れた後 ≥ 20", dict(ycp="y_owned", e_max=5, l_min=20))]:
    F.append(fam_table(S, **kw).assign(版=name))
F = pd.concat(F, ignore_index=True)
F.to_csv("data/derived/habit_vs_judgment_fam.csv", index=False)
print("\n(1a) 慣れた後 − 始め(pt、組 1 票)と交互作用。95% 区間、90% 区間(TOST)、同等性 ±5/±10、非劣性 p:")
print(F[["版", "量", "組", "人", "始め", "慣れた後", "pt", "lo95", "hi95", "lo90", "hi90", "同等±5", "同等±10", "非劣性p_5", "非劣性p_10"]].round(1).assign(非劣性p_5=F.非劣性p_5.round(3), 非劣性p_10=F.非劣性p_10.round(3)).to_string(index=False))


# ---- (1b) 1 つのモデル(組×行為の固定効果、late×行為、暦の月)----
def model(S, ycp, weight, month, k_min=1):
    d = S[(S.k >= k_min) & ((S.k <= 3) | (S.k >= 10))].copy()
    d["y"] = np.where(d.A == "merge", d.y_owned, d[ycp])
    d["late"] = (d.k >= 10).astype(float)
    d["g"] = d.pair + "|" + d.A
    ok = d.groupby("g").late.transform(lambda s: s.nunique() == 2)
    d = d[ok].reset_index(drop=True)
    d["w"] = 1.0 / d.groupby(["g", "late"]).y.transform("size") if weight == "組 1 票" else 1.0
    X = pd.DataFrame({f"late×{a}": d.late * (d.A == a) for a in ACTS3})
    if month:
        X = pd.concat([X, pd.get_dummies(d.st.dt.strftime("%Y-%m"), drop_first=True, dtype=float)], axis=1)
    Z = pd.concat([X, d[["y"]]], axis=1).mul(d.w, axis=0)
    gm = Z.groupby(d.g.values).transform("sum").div(d.groupby("g").w.transform("sum").values, axis=0)
    Z = pd.concat([X, d[["y"]]], axis=1) - gm
    Xm, ym, w = Z.drop(columns="y").to_numpy(), Z.y.to_numpy(), d.w.to_numpy()
    us = np.sort(d.user_id.unique())
    uid = d.user_id.to_numpy()
    xtx = np.stack([(Xm[uid == u] * w[uid == u, None]).T @ Xm[uid == u] for u in us])
    xty = np.stack([(Xm[uid == u] * w[uid == u, None]).T @ ym[uid == u] for u in us])

    def sol(wt):
        b = np.linalg.lstsq(np.tensordot(wt, xtx, 1), np.tensordot(wt, xty, 1), rcond=None)[0][:3]
        return np.r_[b, b[2] - b[0], b[2] - b[1], b[2] - (b[0] + b[1]) / 2]
    est = sol(np.ones(len(us)))
    bs = np.array([sol(np.bincount(rng.integers(0, len(us), len(us)), minlength=len(us)).astype(float)) for _ in range(NB)])
    rows = []
    for i, nm in enumerate(["late×commit", "late×push", "late×merge", "交互作用 merge − commit", "交互作用 merge − push", "交互作用 merge − commit・push 平均"]):
        lo95, hi95 = ci(bs[:, i], 95)
        lo90, hi90 = ci(bs[:, i], 90)
        r = dict(量=nm, pt=est[i] * 100, lo95=lo95 * 100, hi95=hi95 * 100, lo90=lo90 * 100, hi90=hi90 * 100, 場面=len(d), 人=len(us))
        for dl in (5, 10):
            r[f"同等±{dl}"] = bool(lo90 > -dl / 100 and hi90 < dl / 100)
            r[f"非劣性p_{dl}"] = float((bs[:, i] <= -dl / 100).mean())
        rows.append(r)
    return pd.DataFrame(rows)


M = []
for ycp in ["y_owned", "y_self"]:
    for weight in ["組 1 票", "場面 1 票"]:
        for month in [False, True]:
            M.append(model(S, ycp, weight, month).assign(commit_push=ycp[2:], 重み=weight, 暦の月=month))
M.append(model(S, "y_owned", "組 1 票", True, k_min=2).assign(commit_push="owned", 重み="組 1 票", 暦の月=True, 備考="最初のセッションを除く"))
M = pd.concat(M, ignore_index=True)
M.to_csv("data/derived/habit_vs_judgment_model.csv", index=False)
print("\n(1b) 1 つのモデル(組×行為の固定効果、late×行為、[暦の月])の係数と交互作用(pt):")
print(M[["commit_push", "重み", "暦の月", "備考", "量", "場面", "人", "pt", "lo95", "hi95", "lo90", "hi90", "同等±5", "同等±10", "非劣性p_10"]].round(1).assign(非劣性p_10=M.非劣性p_10.round(3)).to_string(index=False))


# ---- (1d) 持ち越しを同じ形で ----
def keep(S, ycp, unit, mn=3):
    rows = []
    for a in ACTS3:
        d = S[S.A == a].copy()
        d["y"] = d.y_owned if a == "merge" else d[ycp]
        key = ["user_id"] if unit == "人" else ["user_id", "repo"]
        d = d.sort_values(key + ["st", "session_id"], kind="stable")
        d["i"] = d.groupby(key).cumcount()
        d["nn"] = d.groupby(key).y.transform("size")
        d["h"] = np.where(d.i < d.nn / 2, "h1", "h2")
        c = d.groupby(key + ["h"]).y.agg(["mean", "size", "sum"]).unstack()
        c = c[(c[("size", "h1")] >= mn) & (c[("size", "h2")] >= mn)]
        h1, h2 = c[("mean", "h1")], c[("mean", "h2")]
        uid = c.index.get_level_values(0).to_numpy()
        k = (h1 >= 0.8).to_numpy()
        kk = (h2 >= 0.8).to_numpy()
        dl, dd = (h1 <= 0.2).to_numpy(), (h2 <= 0.2).to_numpy()
        # 項目の当たり(同じ決まり)
        n1, s1 = c[("size", "h1")].to_numpy(), c[("sum", "h1")].to_numpy()
        h1v, h2v = h1.to_numpy(), h2.to_numpy()
        item = np.where(n1 < 5, "", np.where(h1v >= 0.8, "人がやる", np.where(h1v <= 0.2, "任せる", np.where((h1v >= 0.5) & (s1 >= 2), "聞いてから", ""))))
        hit = np.where(item == "人がやる", h2v >= 0.8, np.where(item == "任せる", h2v <= 0.2, h2v >= 0.5))
        has = item != ""
        uu = np.unique(uid)
        idx = {u: np.flatnonzero(uid == u) for u in uu}

        def st(ix):
            r = [kk[ix][k[ix]].mean() if k[ix].any() else np.nan, kk[ix].mean(), dd[ix][dl[ix]].mean() if dl[ix].any() else np.nan]
            hh = has[ix]
            # 項目の当たりは人の平均(人の中で項目をまとめる)
            pu = pd.Series(hit[ix][hh]).groupby(uid[ix][hh]).mean()
            return r + [pu.mean() if len(pu) else np.nan]
        est = st(np.arange(len(uid)))
        bs = np.array([st(np.concatenate([idx[u] for u in rng.choice(uu, len(uu))])) for _ in range(NB)])
        lo, hi = np.nanpercentile(bs, 2.5, axis=0), np.nanpercentile(bs, 97.5, axis=0)
        rows.append(dict(単位=unit, 行為=a, commit_push=ycp[2:], 単位の数=len(c), 人=len(uu), 前半に持つ=int(k.sum()),
                         後半も持つ=est[0] * 100, lo=lo[0] * 100, hi=hi[0] * 100, 基準=est[1] * 100,
                         前半に持たない組で=kk[~k].mean() * 100 if (~k).any() else np.nan,
                         前半に任せる=int(dl.sum()), 後半も任せる=est[2] * 100, 順位相関=spearmanr(h1v, h2v).correlation,
                         項目=int(has.sum()), 項目の人=len(set(uid[has])), 項目の当たり=est[3] * 100, 当たりlo=lo[3] * 100, 当たりhi=hi[3] * 100))
    return rows


K = pd.DataFrame([r for ycp in ["y_owned", "y_self"] for unit in ["人×リポジトリ", "人"] for r in keep(S, ycp, unit)])
K.to_csv("data/derived/habit_vs_judgment_keep.csv", index=False)
print("\n(1d) 持ち越し(前半・後半、各 3 場面以上、閾値 0.8)と項目の当たり(%):")
print(K.round(1).to_string(index=False))

# ---- (2) 持ち運び と 主張 25 を同じ標本で ----
TYPE = lambda h: np.where(h >= 0.8, "自分で", np.where(h <= 0.2, "任せる", "混ぜる"))  # noqa: E731
THR = {"人がやる": ("ge", 0.8), "聞いてから": ("ge", 0.5), "任せる": ("le", 0.2)}


def boot_mean(pu):
    pu = np.asarray(pu, float)
    b = [rng.choice(pu, len(pu)).mean() for _ in range(NB)]
    return pu.mean() * 100, np.percentile(b, 2.5) * 100, np.percentile(b, 97.5) * 100


def paired(a, b):
    """人ごとの (値, 多数派の基準) の差の平均と人を単位の 95% 区間。"""
    m, lo, hi = boot_mean(np.asarray(a, float) - np.asarray(b, float))
    return dict(差_多数派=m, 差lo=lo, 差hi=hi)


P = []
for act in ["commit", "push"]:
    for ycol in ["y_self", "y_owned"]:
        d = S[S.A == act].copy()
        d["y"] = d[ycol]
        cell = d.groupby(["user_id", "repo"]).agg(n=("y", "size"), h=("y", "mean"), first=("st", "min")).reset_index()
        cell = cell[cell.n >= 3]
        multi = cell.groupby("user_id").filter(lambda g: len(g) >= 2).copy()
        multi["型"] = TYPE(multi.h)
        allc = cell.copy()
        allc["型"] = TYPE(allc.h)
        maj = allc["型"].value_counts().idxmax()
        base = dict(行為=act, y=ycol[2:], 人=multi.user_id.nunique(), 組=len(multi), 多数派の型=maj)
        # A: 主張 25 の形(対称、すべての対)
        pu = multi.groupby("user_id").apply(lambda g: np.mean([a == b for a, b in itertools.combinations(g["型"], 2)]))
        T = multi["型"].to_numpy()
        U = multi.user_id.to_numpy()
        i, j = np.triu_indices(len(multi), 1)
        diffp = U[i] != U[j]
        m, lo, hi = boot_mean(pu)
        pm = (multi["型"] == maj).groupby(multi.user_id).mean().reindex(pu.index)
        P.append(dict(base, 指標="A 型の一致(同じ人の全部の対)", 値=m, lo=lo, hi=hi,
                      基準_別の人=(T[i] == T[j])[diffp].mean() * 100, 基準_多数派=(multi["型"] == maj).mean() * 100, **paired(pu, pm)))
        # B: 向き(前の組をまとめた割合の型 → いちばん後の組の型)
        rowsB, rowsC = [], []
        for u, g in multi.sort_values(["user_id", "first", "repo"]).groupby("user_id"):
            new = g.iloc[-1]
            prev = d[(d.user_id == u) & (d.repo != new.repo) & (d.st < new["first"])]
            if len(prev) < 3:
                continue
            pt = TYPE(np.array([prev.y.mean()]))[0]
            rowsB.append((u, pt == new["型"], new["型"] == maj))
            te = d[(d.user_id == u) & (d.repo == new.repo) & (d.k > 3)]
            if len(te) >= 3:
                nt = TYPE(np.array([te.y.mean()]))[0]
                rowsC.append((u, pt == nt, nt == maj))
        for nm, rr in [("B 前の組 → 新しい組の型", rowsB), ("C B で新しい組の始め(k≤3)を除く", rowsC)]:
            if len(rr) < 5:
                continue
            x = pd.DataFrame(rr, columns=["u", "hit", "maj"])
            m, lo, hi = boot_mean(x.hit)
            P.append(dict(base, 指標=nm, 人=len(x), 値=m, lo=lo, hi=hi, 基準_多数派=x.maj.mean() * 100, **paired(x.hit, x.maj)))
        # D: 項目の当たり(cross_repo_items.py の決まり)。y = owned/self を行為の owned に入れて behavior_items に渡す
        tt = d.rename(columns={"y": "owned_y"}).assign(owned=lambda z: z.owned_y.astype(bool), main=False)
        for nm, kmin in [("D 項目の当たり(前のリポジトリ → 新しいリポジトリ)", 1), ("D' D で新しいリポジトリの始め(k≤3)を除く", 4)]:
            hits, bh = [], []
            mh = None
            for u, g in multi.sort_values(["user_id", "first", "repo"]).groupby("user_id"):
                new = g.iloc[-1]
                tu = tt[tt.user_id == u]
                tr = tu[(tu.repo != new.repo) & (tu.st < new["first"])]
                te = tu[(tu.repo == new.repo) & (tu.k >= kmin)]
                if len(te) == 0:
                    continue
                it = behavior_items(tr)
                for r in it.itertuples():
                    h2 = te.owned.mean()
                    op, th = THR[r.どう確認するか]
                    hits.append((u, (h2 >= th) if op == "ge" else (h2 <= th)))
                    bh.append((u, te.owned.mean()))
            if len(hits) < 5:
                continue
            x = pd.DataFrame(hits, columns=["u", "hit"])
            majh = tt.owned.mean()  # 全員の場面の人が持つ割合(cross_repo_items.py は作る側の全員、ここでは標本の全場面)
            bq = "聞いてから" if majh >= 0.5 else "任せる"
            op, th = THR[bq]
            xb = pd.DataFrame(bh, columns=["u", "h2"]).assign(hit=lambda z: (z.h2 >= th) if op == "ge" else (z.h2 <= th))
            pu_, pb_ = x.groupby("u").hit.mean(), xb.groupby("u").hit.mean()
            m, lo, hi = boot_mean(pu_)
            P.append(dict(base, 指標=nm, 人=x.u.nunique(), 値=m, lo=lo, hi=hi, 基準_多数派=pb_.mean() * 100, **paired(pu_, pb_.reindex(pu_.index)),
                          備考=f"項目 {len(x)}、多数派の項目 = {bq}"))
Pt = pd.DataFrame(P)
Pt.to_csv("data/derived/habit_vs_judgment_port.csv", index=False)
print("\n(2) 持ち運び と 主張 25 を同じ標本で(%、人の平均と人を単位の 95% 区間):")
print(Pt.round(1).to_string(index=False))

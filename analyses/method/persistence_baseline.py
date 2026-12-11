"""査読 2 回目の指摘 (1) への対応(2026-12-04): 「merge は前半に人が持てば後半も崩れない(27/27)、commit 58%・push 62%」の違いが
もとの率・件数・定義の違いで説明できてしまわないかを確かめる。

何をしたか
  場面の作り方は habit_vs_judgment.py と同じ(コードを写した。habit_vs_judgment.py は書き換えていない):
    commit・push = humanmd_method.load() のセッション × 行為。y = owned(自分でやった・止めた・聞かれて人が決めた)、(c) では y = self(自分でやった)のみ。
    merge = data/derived/self_merge_prs.csv の PR(unknown を除き user_id のあるもの)を人×リポジトリに結びつけたもの。y = human_merged。
    セッションのリポジトリ = tool_calls_cond の repo_id の最頻(同数は名前順)を小文字に。
  組 = 人×リポジトリ。組の中で場面を (st, session_id) で並べ、真ん中で前半・後半に分ける(i < n/2 が前半)。各半分 3 場面以上の組だけ。
  型: 率 ≥ 0.8 = 持つ(自分で)、≤ 0.2 = 任せる、ほか = 混ぜる。habit_vs_judgment_keep.csv の数(27/27・58%・62%)をここで再現して確かめた。
  (a) もとの率を補った持ち越しの指標(行為ごと、と merge − commit / merge − push の差):
      持ち越し率 P(後半持つ | 前半持つ)と基準 P(後半持つ)、差 P(後半持つ | 前半持つ) − P(後半持つ | 前半持たない)、
      κ2 = 「持つ」かどうか(≥0.8)の前半・後半の一致の Cohen の κ、κ3 = 3 つの型の一致の κ、
      オッズ比 = 前半に持つ × 後半に持つ の 2×2 のオッズ比(どのセルにも 0.5 を足す。merge の 0 のセル対策)の log、
      回帰の傾き = 組ごとに 後半の持った数 / 後半の場面数 を 前半の率(0〜1)で予測するロジスティック回帰(二項、つまり後半の場面数で重み)の傾き
        (前半の率 0 → 1 での後半の log オッズの変化)。感度で組 1 票(重み 1/後半の場面数)の版。
      区間: 組を単位の bootstrap(numpy default_rng(0)、2000 回)。3 行為の組の和集合(人|リポジトリ)から引き直し、同じ組は 3 行為で同じ回数
        (行為の間の差の区間のため)。
  (b) 件数をそろえる: 各組の前半・後半からそれぞれ m 場面(m = 3・5)を戻さずに無作為に抜き出し(前半・後半とも m 場面以上ある組だけ)、
      その m 場面の率で上の指標を出す(持つ = m 場面の率 ≥ 0.8: m=3 なら 3/3、m=5 なら 4/5 以上。任せる ≤ 0.2)。500 回。
      点 = 500 回の平均、幅 = 抜き出しだけのばらつきの 2.5〜97.5%。区間 = 抜き出しと組の bootstrap を同時にした 500 回の 2.5〜97.5%。
  (c) 定義をそろえる: commit・push の y を self(自分でやった)だけにして (a)(b) を出し直す(merge はもともと「人が自分で merge」に近い)。
  乱数の前に場面は (user_id, repo, st, session_id)、組は名前順で並べた。

使ったデータ
  humanmd_method.load() の入力(data/derived/tool_calls_cond.parquet、veto_labels.parquet、ask_units.parquet、requested_v2.parquet、
  data/swe-chat/checkpoints.parquet・commits.parquet)、data/derived/self_merge_prs.csv。

出力
  data/derived/persistence_baseline.csv        (a)(c) 行為ごと・差の指標と区間(版 = owned / self)
  data/derived/persistence_baseline_sub.csv    (b)(c) 件数をそろえた版(m = 3・5)
  data/derived/persistence_baseline_pairs.csv  組ごとの前半・後半の場面数・率(owned / self)

再現(リポジトリ直下で。humanmd_method.py・self_merge.py の前提がそろっていること)
  docker compose run --rm -T app python analyses/method/persistence_baseline.py

結果(2026-12-04、約 15 分。[ ] は組を単位の bootstrap 95%)
  再現: 組(各半分 3 場面以上)commit 250・push 259・merge 49。前半に持つ → 後半も commit 25/43 = 58%(基準 16%)、push 63/102 = 62%(30%)、
    merge 27/27(57%)。self 版は commit 19/34 = 56%(11%)、push 60/92 = 65%(27%)。
  (a) owned: 持ち越し率 − 基準 は commit +43・push +32・merge +43pt で、merge − commit +0.3 [−18, +20]、merge − push +11 [−4, +27](差なし)。
      κ2(持つか)commit 0.53・push 0.55・merge 0.96(merge − commit +0.43 [+0.26, +0.60])、κ3(3 つの型)0.37・0.31・0.61(+0.24 [+0.04, +0.43])、
      log オッズ比 2.9・2.7・6.7(0.5 補正)、回帰の傾き 3.3・3.4・5.7(merge − commit +2.3 [+1.0, +4.4])。
  (b) m = 3(各組の前半・後半から 3 場面ずつ、500 回): 持ち越し率 commit 51%・push 59%・merge 92%、持ち越し率 − 基準 は merge − commit +2 [−19, +23]、
      κ2 0.45・0.51・0.83(merge − commit +0.37 [+0.09, +0.61])、log オッズ比の差 +2.0 [−0.1, +5.2]、傾きの差 +2.3 [+0.6, +5.0]。m = 5 も同じ形(組 174・177・39)。
  (c) self: κ2 commit 0.56・push 0.63・merge 0.96(merge − commit +0.40 [+0.22, +0.58])、κ3 の差 +0.13 [−0.06, +0.33]、
      傾きの差 merge − commit +0.8 [−0.6, +3.3]・merge − push +1.8 [+0.5, +4.3]。self × m = 3: κ2 の差 +0.29 [+0.03, +0.56]・+0.26 [−0.00, +0.50]、
      log オッズ比・傾き・κ3 の差はどれも 0 をまたぐ。self × m = 5: κ2 の差 +0.25 [−0.03, +0.50]。
  まとめ: 「前半に持つ組が後半に持つ割合」の違い(100% 対 58%)の大部分はもとの率の違い(持ち越し率 − 基準 は 3 行為で同じくらい)。
    率を補う κ・オッズ比・傾きでは merge が高いが、件数と定義をそろえると(self × m = 3・5)区間がほぼ 0 に届く。
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/method")
from humanmd_method import load  # noqa: E402

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)
NB, NS = 2000, 500
ACTS3 = ["commit", "push", "merge"]
rng = np.random.default_rng(0)

# ---- 場面の表(habit_vs_judgment.py と同じ)----
ses, t, v = load()
rp = duckdb.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and repo_id is not null group by 1, 2)
                   select session_id, lower(repo_id) repo from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
ses = ses.merge(rp, on="session_id")
ses["st"] = pd.to_datetime(ses.st, utc=True)
t = t.drop(columns="st").merge(ses[["session_id", "repo", "st"]], on="session_id")
cp = t[t.A.isin(["commit", "push"])][["user_id", "repo", "session_id", "A", "st", "owned", "self"]].copy()
cp["y_owned"], cp["y_self"] = cp.owned.astype(float), cp.self.astype(float)
pr = pd.read_csv("data/derived/self_merge_prs.csv")
pr = pr[~pr.unknown.astype(bool) & pr.user_id.notna()].copy()
pr["st"] = pd.to_datetime(pr.merged_at, utc=True)
pr["repo"] = pr.repo.str.lower()
pairs_ses = set(zip(ses.user_id, ses.repo))
pr = pr[[(u, r) in pairs_ses for u, r in zip(pr.user_id, pr.repo)]]  # habit_vs_judgment と同じく人×リポジトリのセッションがある PR だけ
mg = pd.DataFrame(dict(user_id=pr.user_id, repo=pr.repo, session_id="PR" + pr.n.astype(str), A="merge", st=pr.st,
                       y_owned=pr.human_merged.astype(float), y_self=pr.human_merged.astype(float)))
S = pd.concat([cp.drop(columns=["owned", "self"]), mg], ignore_index=True)
S["pair"] = S.user_id + "|" + S.repo
S = S.sort_values(["A", "user_id", "repo", "st", "session_id"], kind="stable").reset_index(drop=True)
S["i"] = S.groupby(["A", "pair"]).cumcount()
S["nn"] = S.groupby(["A", "pair"]).y_owned.transform("size")
S["half"] = np.where(S.i < S.nn / 2, 1, 2)
print(f"場面: " + "・".join(f"{a} {int((S.A == a).sum())}" for a in ACTS3))


def pair_table(ycol, mn=3):
    """行為 × 組 の 前半・後半の場面数・持った数。"""
    d = S.assign(y=np.where(S.A == "merge", S.y_owned, S[ycol]))
    c = d.groupby(["A", "pair", "half"]).y.agg(["size", "sum"]).unstack()
    c.columns = ["n1", "n2", "s1", "s2"]
    c = c.dropna()
    c = c[(c.n1 >= mn) & (c.n2 >= mn)].reset_index()
    c["h1"], c["h2"] = c.s1 / c.n1, c.s2 / c.n2
    return c.sort_values(["A", "pair"]).reset_index(drop=True)


TYP = lambda h: np.where(h >= 0.8 - 1e-9, 2, np.where(h <= 0.2 + 1e-9, 0, 1))  # noqa: E731


def kappa(a, b, w, K):
    """重み付きの Cohen の κ(a, b は 0..K-1 の型)。"""
    W = w.sum()
    if W == 0:
        return np.nan
    po = (w * (a == b)).sum() / W
    pa = np.array([(w * (a == k)).sum() for k in range(K)]) / W
    pb = np.array([(w * (b == k)).sum() for k in range(K)]) / W
    pe = (pa * pb).sum()
    return (po - pe) / (1 - pe) if pe < 1 else np.nan


def logit_slope(x, s, n, w):
    """二項ロジスティック回帰 s/n ~ 1 + x(重み w × 試行 n)の傾き。IRLS。"""
    X = np.c_[np.ones_like(x), x]
    b = np.zeros(2)
    m = w > 0
    if m.sum() < 3 or np.ptp(x[m]) == 0:
        return np.nan
    for _ in range(50):
        eta = np.clip(X @ b, -30, 30)
        p = 1 / (1 + np.exp(-eta))
        W = w * n * p * (1 - p) + 1e-12
        z = eta + (s / np.maximum(n, 1) - p) / np.maximum(p * (1 - p), 1e-9)
        bn = np.linalg.solve((X * W[:, None]).T @ X + 1e-8 * np.eye(2), (X * W[:, None]).T @ z)
        if np.max(np.abs(bn - b)) < 1e-8:
            b = bn
            break
        b = bn
    return b[1]


NAMES = ["持ち越し率", "基準", "持ち越し率−基準", "差(前半持つ−持たない)", "κ2(持つか)", "κ3(3つの型)", "logオッズ比", "回帰の傾き", "回帰の傾き(組1票)"]


def stats(h1, h2, s2, n2, w):
    """1 つの行為の指標。w = 組の重み(bootstrap の回数)。"""
    k1, k2 = h1 >= 0.8 - 1e-9, h2 >= 0.8 - 1e-9
    W = w.sum()
    w1, w0 = (w * k1).sum(), (w * ~k1).sum()
    carry = (w * k1 * k2).sum() / w1 if w1 > 0 else np.nan
    other = (w * ~k1 * k2).sum() / w0 if w0 > 0 else np.nan
    base = (w * k2).sum() / W
    a, b, c, d = (w * k1 * k2).sum(), (w * k1 * ~k2).sum(), (w * ~k1 * k2).sum(), (w * ~k1 * ~k2).sum()
    lor = np.log((a + .5) * (d + .5) / ((b + .5) * (c + .5)))
    return np.array([carry, base, carry - base, carry - other, kappa(k1.astype(int), k2.astype(int), w, 2),
                     kappa(TYP(h1), TYP(h2), w, 3), lor, logit_slope(h1, s2, n2, w), logit_slope(h1, s2, n2, w / n2)])


def per_act(c):
    return {a: c[c.A == a] for a in ACTS3}


def run_a(c, ver):
    g = per_act(c)
    allp = np.sort(c.pair.unique())
    pidx = {a: np.searchsorted(allp, g[a].pair.to_numpy()) for a in ACTS3}
    arr = {a: (g[a].h1.to_numpy(), g[a].h2.to_numpy(), g[a].s2.to_numpy(), g[a].n2.to_numpy()) for a in ACTS3}
    est = {a: stats(*arr[a], np.ones(len(g[a]))) for a in ACTS3}
    bs = {a: [] for a in ACTS3}
    for _ in range(NB):
        cnt = np.bincount(rng.integers(0, len(allp), len(allp)), minlength=len(allp)).astype(float)
        for a in ACTS3:
            bs[a].append(stats(*arr[a], cnt[pidx[a]]))
    bs = {a: np.array(bs[a]) for a in ACTS3}
    rows = []
    for a in ACTS3:
        for j, nm in enumerate(NAMES):
            lo, hi = np.nanpercentile(bs[a][:, j], [2.5, 97.5])
            rows.append(dict(版=ver, 行為=a, 指標=nm, 値=est[a][j], lo=lo, hi=hi, 組=len(g[a]), 前半に持つ=int((g[a].h1 >= 0.8 - 1e-9).sum()),
                             後半の場面_中央=g[a].n2.median(), 場面=int(g[a].n1.sum() + g[a].n2.sum())))
    for o in ["commit", "push"]:
        for j, nm in enumerate(NAMES):
            dd = bs["merge"][:, j] - bs[o][:, j]
            lo, hi = np.nanpercentile(dd, [2.5, 97.5])
            rows.append(dict(版=ver, 行為=f"merge − {o}", 指標=nm, 値=est["merge"][j] - est[o][j], lo=lo, hi=hi))
    return pd.DataFrame(rows)


def run_b(ycol, ver, m):
    """各組の前半・後半から m 場面ずつ抜き出す(500 回)。"""
    d = S.assign(y=np.where(S.A == "merge", S.y_owned, S[ycol]))
    cnt = d.groupby(["A", "pair", "half"]).y.transform("size")
    okp = d.assign(c=cnt).groupby(["A", "pair"]).c.transform(lambda s: s.min() >= m) & \
        d.groupby(["A", "pair"]).half.transform("nunique").eq(2)
    d = d[okp].reset_index(drop=True)  # 並びは S のまま(A, user_id, repo, st, session_id)
    gkey = d.A + "#" + d.pair + "#" + d.half.astype(str)
    gcode = pd.factorize(gkey)[0]
    allp = np.sort(d.pair.unique())

    def one(boot):
        r = rng.random(len(d))
        rk = pd.Series(r).groupby(gcode).rank(method="first").to_numpy()
        e = d[rk <= m]
        c = e.groupby(["A", "pair", "half"]).y.sum().unstack().reset_index().sort_values(["A", "pair"])
        c.columns = ["A", "pair", "s1", "s2"]
        if boot:
            w_all = np.bincount(rng.integers(0, len(allp), len(allp)), minlength=len(allp)).astype(float)
        out = {}
        for a in ACTS3:
            ca = c[c.A == a]
            w = w_all[np.searchsorted(allp, ca.pair.to_numpy())] if boot else np.ones(len(ca))
            out[a] = stats((ca.s1 / m).to_numpy(), (ca.s2 / m).to_numpy(), ca.s2.to_numpy(float), np.full(len(ca), float(m)), w)
        return out, {a: int((c.A == a).sum()) for a in ACTS3}

    sub = [one(False) for _ in range(NS)]
    npair = sub[0][1]
    sub = [s[0] for s in sub]
    comb = [one(True)[0] for _ in range(NS)]
    rows = []
    keys = ACTS3 + ["merge − commit", "merge − push"]
    get = lambda o, k: o[k] if k in ACTS3 else o["merge"] - o[k.split(" − ")[1]]  # noqa: E731
    for k in keys:
        A1 = np.array([get(o, k) for o in sub])
        A2 = np.array([get(o, k) for o in comb])
        for j, nm in enumerate(NAMES):
            if nm == "回帰の傾き(組1票)":
                continue  # 件数をそろえたので主の傾きと同じ
            rows.append(dict(版=ver, m=m, 行為=k, 指標=nm, 値=np.nanmean(A1[:, j]), 抜き出し幅lo=np.nanpercentile(A1[:, j], 2.5),
                             抜き出し幅hi=np.nanpercentile(A1[:, j], 97.5), lo=np.nanpercentile(A2[:, j], 2.5), hi=np.nanpercentile(A2[:, j], 97.5),
                             組=npair.get(k, np.nan)))
    return pd.DataFrame(rows)


RA, RB, PT = [], [], []
for ycol, ver in [("y_owned", "owned(主)"), ("y_self", "self(commit・push も自分でやったのみ)")]:
    c = pair_table(ycol)
    PT.append(c.assign(版=ver))
    # 確かめ: habit_vs_judgment_keep の数
    for a in ACTS3:
        ca = c[c.A == a]
        k1 = ca.h1 >= 0.8 - 1e-9
        print(f"[{ver}] {a}: 組 {len(ca)}、前半に持つ {int(k1.sum())} → 後半も {int((k1 & (ca.h2 >= 0.8 - 1e-9)).sum())}"
              f"({(ca.h2[k1] >= 0.8 - 1e-9).mean() * 100:.0f}%)、基準 {(ca.h2 >= 0.8 - 1e-9).mean() * 100:.0f}%、後半の場面の中央値 {ca.n2.median():.0f}")
    RA.append(run_a(c, ver))
    for m in (3, 5):
        RB.append(run_b(ycol, ver, m))
RA, RB = pd.concat(RA, ignore_index=True), pd.concat(RB, ignore_index=True)
RA.to_csv("data/derived/persistence_baseline.csv", index=False)
RB.to_csv("data/derived/persistence_baseline_sub.csv", index=False)
pd.concat(PT, ignore_index=True).to_csv("data/derived/persistence_baseline_pairs.csv", index=False)
print("\n(a)(c) もとの率を補った持ち越しの指標(組を単位の bootstrap 95%):")
print(RA.round(3).to_string(index=False))
print("\n(b)(c) 件数をそろえた版(各組の前半・後半から m 場面、500 回):")
print(RB.round(3).to_string(index=False))

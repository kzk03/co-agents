"""査読の指摘 A(2026-12-04): 「頼まないことで人に残す」は持ち主の分類の裏返しではないか。持ち主の分類と頼み方・進み方を時期を分けて測る。

何をしたか:
  [merge] merge_request.py(EEE2)と同じ出来事・頼む語(REQ をそのまま写した)を使う。
    リポジトリの群は merge_rule_written.py と同じ(self_merge_prs.csv、unknown を除き PR 6 本以上、merge の時刻で前半・後半に分け、
    前半に人が merge した割合 h1 ≥ 0.8 = 人が持つ、≤ 0.2 = 任せる、ほか = 分け合う)。境目の時刻 T = 前半の最後の PR の merged_at。
    エージェントが PR を作ったセッション(gh pr create)を、セッションの開始(conversations の最初の timestamp)が T より後 = 後半、前 = 前半に分け、
    セッション単位で「最初の PR 作成の後に人が merge を頼んだか」を出す。
      A1: 群は前半の h1、頼み方は後半のセッションだけ(時期を分けた本番)。
      A2: 逆向き: 群を後半の h2 で決め、頼み方は前半のセッションだけ。
      A0: 参考に元の測り方(群 h1、全セッション)。
    差(人が持つ − 任せる)の区間は人(セッションの user_id)を単位にした bootstrap 2000 回、seed 0。
    予測: リポジトリごとに前半の「PR 作成の後に頼んだ」割合(前半に PR 作成セッションが 2 つ以上)と後半の人の merge 割合 h2 の順位相関、
      前半に一度も頼まなかったリポジトリ / 頼んだリポジトリで、後半に人が持つ(h2 ≥ 0.8)割合。
  [push] push_request.py(FFF2)と同じ出来事・頼む語・否定(REQ・NEG を写した)。人の型は humanmd_method の behavior_items(X 0.8、M 5)の
    push の「人がやる / 任せる」。humanmd_method.split(人ごとにセッションを開始順に並べた中央)で前半・後半に分ける。
      P1: 型は前半の行動だけ、頼み方・進み方は後半のセッションだけ。P2: 逆向き(型は後半、測るのは前半)。P0: 元の測り方(全期間の型・全セッション)。
    測るもの(人の平均): エージェントが commit したセッションで (a) commit の後に人が push を頼んだ、(b) 同じセッションでエージェントが push しようとした
      (push_request.py の末尾の「進まない」28% 対 85%)、(c) 人が自分で push した。
    予測: 前半の (a)(b) の人ごとの割合から、後半の push を人が持つ割合 h2(t の owned)の順位相関と、前半の h1 をそろえた偏順位相関。
使ったデータ: data/derived/self_merge_prs.csv、data/swe-chat/{conversations,sessions}.parquet、humanmd_method.load() の入力。
出力: data/derived/review_checks_a.csv(版 × 群 × 指標の率と人の数・区間)、data/derived/review_checks_a_pred.csv(予測の相関)
再現: merge_rule_written.py・humanmd_method.py と同じ前提で、リポジトリ直下で
  docker compose run --rm -T app python analyses/method/review_checks_a.py
  頼む語の正規表現は元のスクリプトのまま(精度は元の docstring: どちらも 15 件中 14 件)。新しい判定は作っていない。
結果(2026-12-04、seed 0、2 回流して同じ出力):
  [merge] 群は前半 h1 で 人が持つ 28・任せる 15・分け合う 7 リポジトリ。PR 作成の後に人が merge を頼んだ割合(セッション):
    A0 元(全セッション): 人が持つ 3.6%(777)対 任せる 29.4%(221)、差 +25.8 [+15.5, +37.4]。
    A1 群は前半・頼み方は後半だけ: 0.9%(316、28 人)対 23.9%(109、7 人・7 リポジトリ)、差 +22.9 [+7.8, +41.8]。→ 時期を分けても残る(任せる側は少ない)。
    A2 群は後半・頼み方は前半だけ: 5.4% 対 30.1%、差 +24.7 [+14.4, +37.4]。
    予測: 前半に PR 作成セッションが 2 以上の 36 リポジトリで、前半の頼んだ割合と後半の人の merge 割合 h2 の順位相関 −0.69
    (前半に一度も頼まなかった 16 リポジトリ → 後半に人が持つ 94%、頼んだ 20 → 25%)。ただし前半の h1 自体の相関が 0.78 で、
    h1 をそろえた偏順位相関は −0.22 [−0.58, +0.18](リポジトリを単位の bootstrap)。頼み方は持ち主の分類を言い換えた印としてはよく当たるが、
    分類を超えた情報は確かめられない。
  [push] 型は前半: 人がやる 69・任せる 28 人(前半と後半の両方に型のある 56 人で、型が入れ替わったのは 3 人)。人の平均:
    P1 型は前半・後半のセッション: (b) エージェントが commit の後に push へ進んだ 43.9%(55 人)対 79.6%(28 人)、差 +35.8 [+22.5, +48.6]
    (元の P0 は 27.6% 対 85.0%、差 +57.5)。(a) commit の後に push を頼んだ 10.8% 対 6.3%(差 −4.5 [−11.1, +1.6]、元と同じく差なし)。
    (c) 人が自分で push した 43.6% 対 7.5%。P2(逆向き)は (b) 30.2% 対 83.5%。
    予測: 前半のエージェントが push へ進んだ割合と後半の push を人が持つ割合の順位相関 −0.48(163 人)だが、前半の h1 の相関 0.68 をそろえると
    −0.12 [−0.31, +0.06]。前半の頼んだ割合は −0.15、h1 をそろえて −0.04 [−0.21, +0.12]。
  まとめ: 時期を分けても「人が持つ側では merge を頼まない・エージェントが push へ進まない」差は残る(push は 57 → 36pt に縮む:
    同じ期間で測った分の水増しが約 4 割)。ただし前半の頼み方・進み方は、前半の持ち主の割合を超えて後半の持ち主を予測しない。
    「頼まないことで残す」は、持ち主の分類と時期をまたいで一緒に続く行動の型としては言えるが、持ち主を決める仕組み(頼まないから残る)としては言えない。
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

sys.path.insert(0, "analyses/method")
from humanmd_method import behavior_items, load, split  # noqa: E402

rng = np.random.default_rng(0)
NB = 2000
con = duckdb.connect()
OUT, PRED = [], []


def boot_diff(d, col, a, b):
    """d: 人の列 user_id・群 grp・値 col。群 a − 群 b の率の差(セッション/人単位の平均)を人を単位に bootstrap。"""
    d = d[d.grp.isin([a, b])]
    us = d.user_id.unique()
    idx = {u: np.flatnonzero(d.user_id.to_numpy() == u) for u in us}
    v, g = d[col].to_numpy(float), d.grp.to_numpy()
    bs = []
    for _ in range(NB):
        ii = np.concatenate([idx[u] for u in rng.choice(us, len(us))])
        va, ga = v[ii], g[ii]
        bs.append(va[ga == a].mean() - va[ga == b].mean() if (ga == a).any() and (ga == b).any() else np.nan)
    return np.nanpercentile(bs, 2.5), np.nanpercentile(bs, 97.5)


# ======================= merge =======================
pr = pd.read_csv("data/derived/self_merge_prs.csv")
pr = pr[~pr.unknown.astype(bool)].copy()
pr["merged_at"] = pd.to_datetime(pr.merged_at, utc=True)
pr = pr.sort_values(["repo", "merged_at", "n"], kind="stable")
pr["i"] = pr.groupby("repo").cumcount()
pr["nr"] = pr.groupby("repo").n.transform("size")
q = pr[pr.nr >= 6].copy()
q["h"] = np.where(q.i < q.nr / 2, "h1", "h2")
hh = q.groupby(["repo", "h"]).human_merged.mean().unstack()
T = q[q.h == "h1"].groupby("repo").merged_at.max()
cut = lambda h: pd.Series(np.where(h >= 0.8, "人が持つ", np.where(h <= 0.2, "任せる", "分け合う")), index=h.index)  # noqa: E731
g1, g2 = cut(hh.h1), cut(hh.h2)
g1.index, g2.index, T.index = g1.index.str.lower(), g2.index.str.lower(), T.index.str.lower()
con.register("g", pd.DataFrame({"repo": g1.index}))
E = con.sql("""select c.session_id, c.turn_number t, lower(s.repo_id) repo, s.user_id
               from 'data/swe-chat/conversations.parquet' c join 'data/swe-chat/sessions.parquet' s using (session_id)
               where c.agent = 'Claude Code' and c.turn_type = 'tool_use' and regexp_matches(coalesce(c.command, ''), 'gh pr create')
                 and lower(s.repo_id) in (select repo from g)""").df()
con.register("e", E[["session_id"]].drop_duplicates())
st = con.sql("""select session_id, min(timestamp) st from 'data/swe-chat/conversations.parquet'
                where session_id in (select session_id from e) group by 1""").df().set_index("session_id").st
P = con.sql("""select session_id, turn_number t, content from 'data/swe-chat/conversations.parquet'
               where turn_type = 'user_prompt' and session_id in (select session_id from e)
                 and not regexp_matches(content, '^\\s*(<|Caveat:|\\[Request interrupted)')""").df()
REQ_M = re.compile(r"^\s*merge\s*[.!]?\s*$|\b(go ahead (and )?|please |pls |ok,? |now |then |and |just |can you |you can )merge\b|\bmerge (it|this|that|them|now|the pr|pr|the branch)\b"
                   r"|\bsquash[- ]and[- ]merge\b|\bmerge and\b|マージ(して|お願い|しちゃって|してください|OK|していい)", re.I)
P["req"] = P.content.map(lambda s: len(str(s)) <= 300 and bool(REQ_M.search(str(s))))
first = E.groupby("session_id").agg(t=("t", "min"), repo=("repo", "first"), user_id=("user_id", "first"))
pq = P[P.req].groupby("session_id").t.max()
first["req"] = [bool(pq.get(s, -1) > tt) for s, tt in zip(first.index, first.t)]
first["st"] = first.index.map(st)
first["late"] = first.st > first.repo.map(T)
first["user_id"] = first.user_id.fillna("?")
M = first.reset_index()
M.to_csv("data/derived/review_checks_a_merge_sessions.csv", index=False)
for name, grp, sel in [("A0 元(群 h1・全セッション)", g1, M.late | ~M.late), ("A1 群 h1・後半のセッション", g1, M.late), ("A2 群 h2・前半のセッション", g2, ~M.late)]:
    d = M[sel].assign(grp=lambda x: x.repo.map(grp))
    lo, hi = boot_diff(d, "req", "任せる", "人が持つ")
    for gname, x in d.groupby("grp"):
        OUT.append(dict(part="merge", variant=name, group=gname, metric="PR 作成の後に merge を頼んだ(セッション)", rate=x.req.mean() * 100,
                        n=len(x), users=x.user_id.nunique(), repos=x.repo.nunique(), diff_lo=np.nan, diff_hi=np.nan))
    OUT.append(dict(part="merge", variant=name, group="差 任せる − 人が持つ", metric="PR 作成の後に merge を頼んだ(セッション)",
                    rate=(d[d.grp == "任せる"].req.mean() - d[d.grp == "人が持つ"].req.mean()) * 100, n=len(d), users=d.user_id.nunique(),
                    repos=d.repo.nunique(), diff_lo=lo * 100, diff_hi=hi * 100))
# 予測: 前半の頼み方 → 後半の h2
e1 = M[~M.late].groupby("repo").req.agg(["size", "mean"])
e1 = e1[e1["size"] >= 2]
hh.index = hh.index.str.lower()
x = e1.join(hh, how="inner").dropna()
rho = spearmanr(x["mean"], x.h2).correlation
any_req = x["mean"] > 0
PRED.append(dict(part="merge", predictor="前半の PR 作成後に頼んだ割合", target="後半の人の merge 割合 h2", units=len(x), spearman=rho,
                 note=f"前半に頼んだ {int(any_req.sum())} リポジトリ → 後半に人が持つ {(x[any_req].h2 >= 0.8).mean() * 100:.0f}%;"
                      f" 頼まなかった {int((~any_req).sum())} → {(x[~any_req].h2 >= 0.8).mean() * 100:.0f}%"))
r_h1 = spearmanr(x.h1, x.h2).correlation


def partial_rank(x, p):
    R = x.rank()
    res = lambda a: R[a] - np.polyval(np.polyfit(R.h1, R[a], 1), R.h1)  # noqa: E731
    return np.corrcoef(res(p), res("h2"))[0, 1]


xm = x.rename(columns={"mean": "p"})[["p", "h1", "h2"]]
bs = [partial_rank(xm.iloc[rng.integers(0, len(xm), len(xm))], "p") for _ in range(NB)]
PRED[-1]["note"] += f"; 前半の h1 をそろえた偏順位相関 {partial_rank(xm, 'p'):.2f} [{np.nanpercentile(bs, 2.5):.2f}, {np.nanpercentile(bs, 97.5):.2f}](リポジトリを単位)"
PRED.append(dict(part="merge", predictor="前半の人の merge 割合 h1(比べる基準)", target="後半の人の merge 割合 h2", units=len(x), spearman=r_h1, note=""))

# ======================= push =======================
ses, t, v = load()
late = split(ses.sort_values("session_id").reset_index(drop=True))  # duckdb の行の順に依らないよう並べてから(同時刻の並びを固定)
t["late"] = t.session_id.map(late).astype(bool)


def push_type(tt):
    B = behavior_items(tt)
    s = B[(B.何を == "push") & (B.条件 == "—")].set_index("user_id")["どう確認するか"]
    return s[s.isin(["人がやる", "任せる"])]


typ0, typ1, typ2 = push_type(t), push_type(t[~t.late]), push_type(t[t.late])
us = ses[["session_id", "user_id"]]
con.register("us", us)
EP = con.sql("""select c.session_id, c.turn_number t, case when regexp_matches(c.command, 'git push') then 'push' else 'commit' end kind
                from 'data/swe-chat/conversations.parquet' c
                where c.agent = 'Claude Code' and c.turn_type = 'tool_use' and regexp_matches(coalesce(c.command, ''), 'git (commit|push)\\b')
                  and c.session_id in (select session_id from us)""").df().merge(us, on="session_id")
con.register("ep", EP[["session_id"]].drop_duplicates())
PP = con.sql("""select session_id, turn_number t, content from 'data/swe-chat/conversations.parquet'
                where turn_type = 'user_prompt' and session_id in (select session_id from ep)
                  and not regexp_matches(content, '^\\s*(<|Caveat:|\\[Request interrupted)')""").df()
REQ_P = re.compile(r"^\s*push\s*[.!]?\s*$|\b(go ahead (and )?|please |pls |ok,? |now |then |and |just |can you |you can |commit (and|&|\+) )push\b"
                   r"|\bpush (it|this|that|them|now|the (changes|branch|commit)|to (main|master|origin|remote))\b|プッシュ(して|お願い)|push ?して", re.I)
NEG = re.compile(r"\b(don'?t|do not|no|not|never|without)\s+(\w+\s+){0,2}push", re.I)
PP["req"] = PP.content.map(lambda s: len(str(s)) <= 300 and bool(REQ_P.search(str(s))) and not NEG.search(str(s)))
c0 = EP[EP.kind == "commit"].groupby("session_id").agg(t=("t", "min"), user_id=("user_id", "first"))
pq = PP[PP.req].groupby("session_id").t.max()
c0["req_after"] = [bool(pq.get(s, -1) > tt) for s, tt in zip(c0.index, c0.t)]
# 進み方(push_request.py の末尾と同じ: t の commit attempt > 0 のセッションで、push の attempt > 0 / 人の self)
tc = t[(t.A == "commit") & (t.attempt > 0)][["session_id", "user_id", "late"]].drop_duplicates()
tp = t[t.A == "push"].set_index("session_id")
tc["agent_push"] = (tc.session_id.map(tp.attempt).fillna(0) > 0).astype(float)
tc["human_push"] = tc.session_id.map(tp.self).fillna(False).astype(bool).astype(float)
tc["req_after"] = tc.session_id.map(c0.req_after.astype(float)).astype(float)
S = tc.copy()
S.to_csv("data/derived/review_checks_a_push_sessions.csv", index=False)


def per_user(d, col):
    return d.dropna(subset=[col]).groupby("user_id")[col].mean()


for name, typ, sel in [("P0 元(全期間の型・全セッション)", typ0, S.late | ~S.late), ("P1 型は前半・後半のセッション", typ1, S.late),
                       ("P2 型は後半・前半のセッション", typ2, ~S.late)]:
    d = S[sel & S.user_id.isin(set(typ.index))]
    for col, lab in [("req_after", "(a) commit の後に push を頼んだ"), ("agent_push", "(b) 同じセッションでエージェントが push しようとした"),
                     ("human_push", "(c) 人が自分で push した")]:
        u = per_user(d, col).rename(col).reset_index()
        u["grp"] = u.user_id.map(typ)
        lo, hi = boot_diff(u, col, "任せる", "人がやる")
        for gname, x in u.groupby("grp"):
            OUT.append(dict(part="push", variant=name, group=gname, metric=lab + "(人の平均)", rate=x[col].mean() * 100, n=len(x), users=len(x),
                            repos=np.nan, diff_lo=np.nan, diff_hi=np.nan))
        OUT.append(dict(part="push", variant=name, group="差 任せる − 人がやる", metric=lab + "(人の平均)",
                        rate=(u[u.grp == "任せる"][col].mean() - u[u.grp == "人がやる"][col].mean()) * 100, n=len(u), users=len(u),
                        repos=np.nan, diff_lo=lo * 100, diff_hi=hi * 100))
# 予測: 前半の (a)(b) → 後半の push の owned 割合 h2(後半の push の場面 3 以上)
h = t[t.A == "push"].groupby(["user_id", "late"]).owned.agg(["mean", "size"]).unstack()
h = h[(h[("size", True)] >= 3) & (h[("size", False)] >= 3)]
H = pd.DataFrame({"h1": h[("mean", False)], "h2": h[("mean", True)]})
e = S[~S.late]
for col, lab in [("req_after", "前半の commit 後に push を頼んだ割合"), ("agent_push", "前半のエージェントが commit 後に push へ進んだ割合")]:
    u = e.dropna(subset=[col]).groupby("user_id")[col].agg(["mean", "size"])
    u = u[u["size"] >= 3]
    x = H.join(u["mean"].rename("p"), how="inner").dropna()
    rho = spearmanr(x.p, x.h2).correlation
    # h1 をそろえた偏順位相関
    R = x.rank()
    res = lambda a: R[a] - np.polyval(np.polyfit(R.h1, R[a], 1), R.h1)  # noqa: E731
    prt = np.corrcoef(res("p"), res("h2"))[0, 1]
    bs = []
    for _ in range(NB):
        xb = x.iloc[rng.integers(0, len(x), len(x))]
        Rb = xb.rank()
        rb = lambda a: Rb[a] - np.polyval(np.polyfit(Rb.h1, Rb[a], 1), Rb.h1)  # noqa: E731
        bs.append(np.corrcoef(rb("p"), rb("h2"))[0, 1])
    PRED.append(dict(part="push", predictor=lab, target="後半の push を人が持つ割合 h2", units=len(x), spearman=rho,
                     note=f"前半の h1 をそろえた偏順位相関 {prt:.2f} [{np.nanpercentile(bs, 2.5):.2f}, {np.nanpercentile(bs, 97.5):.2f}]"))
PRED.append(dict(part="push", predictor="前半の push を人が持つ割合 h1(比べる基準)", target="後半の h2", units=len(H),
                 spearman=spearmanr(H.h1, H.h2).correlation, note=""))
# 型の持ち越し(前半の型 → 後半の型)
both = pd.concat([typ1.rename("t1"), typ2.rename("t2")], axis=1).dropna()
PRED.append(dict(part="push", predictor="前半の型", target="後半の型", units=len(both), spearman=np.nan,
                 note=" / ".join(f"{a}→{b}: {n}" for (a, b), n in both.value_counts().items())))

R = pd.DataFrame(OUT)
R.to_csv("data/derived/review_checks_a.csv", index=False)
RP = pd.DataFrame(PRED)
RP.to_csv("data/derived/review_checks_a_pred.csv", index=False)
pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 120)
print(R.round(1).to_string(index=False))
print()
print(RP.round(2).to_string(index=False))
print("\nmerge の群(h1):", g1.value_counts().to_dict(), " 後半のセッションの数:", M.late.sum(), "前半:", (~M.late).sum())
print("push の型 全期間:", typ0.value_counts().to_dict(), " 前半:", typ1.value_counts().to_dict(), " 後半:", typ2.value_counts().to_dict())

"""YYY1: プロジェクトへの慣れで「誰がやるか」は変わるか。同じ人・同じリポジトリの中で、使い始めのセッションと慣れた後のセッションで、
重い行為を人が持つ(自分でやる・止める・聞かれて決める)割合を比べる(XXX1 の外れの読み「新しいプロジェクトの始めは人が持つ」の確かめ)。

何をするか:
  humanmd_method.load() の t(セッション × 行為、happened のもの)に、セッションのリポジトリ(cross_repo_items.py と同じ決め方)を付ける。
  人 × リポジトリごとに、そのリポジトリでのセッションの順番 k(全セッションで数える。最初 = 1)を付け、
    始め = k ≤ 3、慣れた後 = k ≥ 10。
  行為ごと(と全体)に、始め・慣れた後の両方に場面がある 人×リポジトリ だけで、owned の割合の差(慣れた後 − 始め)を出す。
  人×リポジトリを 1 票にした平均と、人を単位にした bootstrap(2000 回、seed 0)。
  比べる対照(時期の違い): 同じ人の別のリポジトリでの同じ暦の時期の割合は取らない(件数不足)。代わりに人の通算のセッション数で
  そろえた版(人の通算 k_user ≤ 30 の場面だけ)も出す。
使ったデータ: humanmd_method.load() の入力、data/derived/tool_calls_cond.parquet(repo_id)。
出力: data/derived/familiarity.csv
再現: humanmd_method.py と同じ前提で docker compose run --rm -T app python analyses/method/familiarity.py
結果(2026-12-04): 人が持つ割合 始め 51.4% → 慣れた後 42.2%(差 −9.2 [−13.8, −4.8]、209 人×リポジトリ)。push −11.2、commit −6.3。
  人の通算 30 セッションまででも −9.2。自分でやったのみ commit −5.6・push −8.2。最初のセッションを除いても push −11.5・self commit −5.3。
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/method")
from humanmd_method import load  # noqa: E402

ses, t, v = load()
rp = duckdb.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and repo_id is not null group by 1, 2)
                   select session_id, repo_id from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
ses = ses.merge(rp, on="session_id").sort_values(["user_id", "repo_id", "st", "session_id"], kind="stable")
ses["k"] = ses.groupby(["user_id", "repo_id"]).cumcount() + 1
ses = ses.sort_values(["user_id", "st", "session_id"], kind="stable")
ses["k_user"] = ses.groupby("user_id").cumcount() + 1
t = t.merge(ses[["session_id", "repo_id", "k", "k_user"]], on="session_id")
t["phase"] = np.where(t.k <= 3, "始め", np.where(t.k >= 10, "慣れた後", None))
rng = np.random.default_rng(0)
rows = []
for variant, d0 in [("全部", t), ("人の通算 30 セッションまで", t[t.k_user <= 30])]:
    for act in ["計", "commit", "push", "PR作成", "merge", "deploy・publish", "削除"]:
        d = d0[d0.phase.notna()] if act == "計" else d0[d0.phase.notna() & (d0.A == act)]
        g = d.groupby(["user_id", "repo_id", "phase"]).owned.mean().unstack()
        g = g.dropna()
        if len(g) < 5:
            continue
        diff = (g["慣れた後"] - g["始め"]).to_numpy()
        users = g.reset_index().user_id.to_numpy()
        uu = np.unique(users)
        idx = {u: np.flatnonzero(users == u) for u in uu}
        bs = [diff[np.concatenate([idx[u] for u in rng.choice(uu, len(uu))])].mean() for _ in range(2000)]
        rows.append(dict(variant=variant, act=act, pairs=len(g), users=len(uu), early=g["始め"].mean() * 100, late=g["慣れた後"].mean() * 100,
                         diff=diff.mean() * 100, lo=np.percentile(bs, 2.5) * 100, hi=np.percentile(bs, 97.5) * 100, down=int((diff < 0).sum()), up=int((diff > 0).sum())))
R = pd.DataFrame(rows)
R.to_csv("data/derived/familiarity.csv", index=False)
pd.set_option("display.width", 200)
print("人が持った割合(%): 同じ人×リポジトリの 始め(1〜3 セッション目)と 慣れた後(10 セッション目以降)")
print(R.round(1).to_string(index=False))

# ---- 確かめ: 止め(確認画面の出方=モードに左右される)を除き、自分でやった(self)だけで commit・push を見る ----
rows2 = []
for act in ["commit", "push"]:
    d = t[t.phase.notna() & (t.A == act)]
    g = d.groupby(["user_id", "repo_id", "phase"]).self.mean().unstack().dropna()
    diff = (g["慣れた後"] - g["始め"]).to_numpy()
    users = g.reset_index().user_id.to_numpy()
    uu = np.unique(users)
    idx = {u: np.flatnonzero(users == u) for u in uu}
    bs = [diff[np.concatenate([idx[u] for u in rng.choice(uu, len(uu))])].mean() for _ in range(2000)]
    rows2.append(dict(variant="自分でやったのみ", act=act, pairs=len(g), users=len(uu), early=g["始め"].mean() * 100, late=g["慣れた後"].mean() * 100,
                      diff=diff.mean() * 100, lo=np.percentile(bs, 2.5) * 100, hi=np.percentile(bs, 97.5) * 100))
R2 = pd.DataFrame(rows2)
pd.concat([R, R2]).to_csv("data/derived/familiarity.csv", index=False)
print(R2.round(1).to_string(index=False))

# ---- 確かめ 2: 最初のセッション(リポジトリを作る commit・初めの push を人がやりがち)を除き、始め = 2〜3 セッション目 ----
t2 = t[t.k >= 2].copy()
rows3 = []
for col in ["owned", "self"]:
    for act in ["計", "commit", "push"]:
        if col == "self" and act == "計":
            continue
        d = t2[t2.phase.notna()] if act == "計" else t2[t2.phase.notna() & (t2.A == act)]
        g = d.groupby(["user_id", "repo_id", "phase"])[col].mean().unstack().dropna()
        diff = (g["慣れた後"] - g["始め"]).to_numpy()
        users = g.reset_index().user_id.to_numpy()
        uu = np.unique(users)
        idx = {u: np.flatnonzero(users == u) for u in uu}
        bs = [diff[np.concatenate([idx[u] for u in rng.choice(uu, len(uu))])].mean() for _ in range(2000)]
        rows3.append(dict(variant=f"2〜3 セッション目を始めに({col})", act=act, pairs=len(g), users=len(uu), early=g["始め"].mean() * 100,
                          late=g["慣れた後"].mean() * 100, diff=diff.mean() * 100, lo=np.percentile(bs, 2.5) * 100, hi=np.percentile(bs, 97.5) * 100))
R3 = pd.DataFrame(rows3)
pd.concat([R, R2, R3]).to_csv("data/derived/familiarity.csv", index=False)
print(R3.round(1).to_string(index=False))

# ---- ZZZ1(2026-12-04): 暦の月とモードをそろえる ----
# 場面(セッション×行為)ごとに owned / self を目的変数、late(慣れた後=1、始め=0)を説明にした線形確率モデル。
# 人×リポジトリの固定効果(組の中で中心化)+ 暦の月の固定効果(月のダミーも組の中で中心化して入れる)。版 2 で「確認が出うるモード」のダミーも入れる。
# 区間は人を単位にした bootstrap(2000 回、seed 0。組の中で中心化した X'X・X'y を人ごとに足し合わせて回数で重みづけ)。始め = 2〜3 セッション目(最初のセッションを除く)版も出す。
mm = duckdb.sql("""with c as (select session_id, perm_mode m, count(*) n from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and perm_mode is not null group by 1, 2)
                   select session_id, m from (select *, row_number() over (partition by session_id order by n desc, m) r from c) where r = 1""").df()
tt = t[t.phase.notna()].merge(mm, on="session_id", how="left")
tt["confirm"] = tt.m.isin(["default", "acceptEdits", "plan"]).astype(float)
tt["month"] = pd.to_datetime(tt.st, utc=True).dt.strftime("%Y-%m")
tt["late"] = (tt.phase == "慣れた後").astype(float)
tt["pair"] = tt.user_id + "|" + tt.repo_id


def fe_parts(d, y, with_mode):
    X = pd.get_dummies(d.month, drop_first=True, dtype=float)
    X.insert(0, "late", d.late.values)
    if with_mode:
        X.insert(1, "confirm", d.confirm.values)
    Z = pd.concat([X, d[[y]].astype(float)], axis=1)
    Z = Z - Z.groupby(d.pair.values).transform("mean")
    Xm, ym = Z.drop(columns=y).to_numpy(), Z[y].to_numpy()
    us = np.sort(d.user_id.unique())
    uid = d.user_id.to_numpy()
    xtx = np.stack([Xm[uid == u].T @ Xm[uid == u] for u in us])
    xty = np.stack([Xm[uid == u].T @ ym[uid == u] for u in us])
    return xtx, xty


def solve(xtx, xty, w):
    A = np.tensordot(w, xtx, 1)
    return np.linalg.lstsq(A, np.tensordot(w, xty, 1), rcond=None)[0][0]


rows4 = []
for start_k in [1, 2]:
    for act in ["計", "commit", "push"]:
        for y in ["owned", "self"]:
            if y == "self" and act == "計":
                continue
            d = tt[(tt.k >= start_k) & ((tt.A == act) if act != "計" else True)].copy()
            ok = d.groupby("pair").late.agg(lambda s: s.nunique() == 2)
            d = d[d.pair.map(ok)].reset_index(drop=True)
            for with_mode in [False, True]:
                xtx, xty = fe_parts(d, y, with_mode)
                nu = len(xtx)
                b = solve(xtx, xty, np.ones(nu))
                bs = [solve(xtx, xty, np.bincount(rng.integers(0, nu, nu), minlength=nu).astype(float)) for _ in range(2000)]
                rows4.append(dict(start=f"{start_k}〜3", act=act, y=y, mode="あり" if with_mode else "なし", n=len(d), pairs=d.pair.nunique(), users=nu,
                                  coef=b * 100, lo=np.percentile(bs, 2.5) * 100, hi=np.percentile(bs, 97.5) * 100))
R4 = pd.DataFrame(rows4)
R4.to_csv("data/derived/familiarity_fe.csv", index=False)
print("\n慣れた後 − 始め(pt)、人×リポジトリ と 暦の月 の固定効果、モードのダミーあり/なし:")
print(R4.round(1).to_string(index=False))

# ---- 感度(2026-12-04): 始め・慣れた後の境目を変える(素朴な差、人×リポジトリ 1 票、人を単位の bootstrap 2000 回) ----
rows5 = []
for e_max, l_min in [(2, 5), (3, 5), (3, 10), (5, 10), (3, 20), (5, 20)]:
    d = t[(t.k <= e_max) | (t.k >= l_min)].copy()
    d["ph"] = np.where(d.k <= e_max, "始め", "慣れた後")
    for act in ["計", "commit", "push"]:
        dd = d if act == "計" else d[d.A == act]
        g = dd.groupby(["user_id", "repo_id", "ph"]).owned.mean().unstack().dropna()
        diff = (g["慣れた後"] - g["始め"]).to_numpy()
        users = g.reset_index().user_id.to_numpy()
        uu = np.unique(users)
        idx = {u: np.flatnonzero(users == u) for u in uu}
        bs = [diff[np.concatenate([idx[u] for u in rng.choice(uu, len(uu))])].mean() for _ in range(2000)]
        rows5.append(dict(early=f"≤{e_max}", late=f"≥{l_min}", act=act, pairs=len(g), diff=diff.mean() * 100,
                          lo=np.percentile(bs, 2.5) * 100, hi=np.percentile(bs, 97.5) * 100))
R5 = pd.DataFrame(rows5)
R5.to_csv("data/derived/familiarity_sens.csv", index=False)
print("\n境目の感度(慣れた後 − 始め、pt):")
print(R5.round(1).to_string(index=False))

# ---- 残った組の偏り(2026-12-04): 10 セッション目まで続いた組と続かなかった組で、始め(1〜3 回目)の人が持つ割合を比べる ----
mx = ses.groupby(["user_id", "repo_id"]).k.max().rename("kmax").reset_index()
e = t[t.k <= 3].groupby(["user_id", "repo_id"]).owned.mean().rename("early").reset_index().merge(mx, on=["user_id", "repo_id"])
e["続いた"] = e.kmax >= 10
for flag, g in e.groupby("続いた"):
    bs = [rng.choice(g.early.to_numpy(), len(g)).mean() for _ in range(2000)]
    print(f"10 セッション目まで{'続いた' if flag else '続かなかった'}組 {len(g)}: 始めに人が持つ割合 {g.early.mean() * 100:.1f}% [{np.percentile(bs, 2.5) * 100:.1f}, {np.percentile(bs, 97.5) * 100:.1f}]")
# 同じ人の中で(続いた組と続かなかった組の両方がある人)
w = e.groupby(["user_id", "続いた"]).early.mean().unstack().dropna()
d = (w[True] - w[False]).to_numpy()
bs = [rng.choice(d, len(d)).mean() for _ in range(2000)]
print(f"同じ人の中(両方ある {len(d)} 人): 続いた − 続かなかった {d.mean() * 100:+.1f}pt [{np.percentile(bs, 2.5) * 100:+.1f}, {np.percentile(bs, 97.5) * 100:+.1f}]")

# ---- 内訳(2026-12-04): 人が持つ = 自分でやった・止めた・聞かれて決めた のどれが減るのか。あわせてエージェントが聞いた割合 ----
rows6 = []
for col in ["self", "stop", "dec", "asked"]:
    for act in ["commit", "push"]:
        d = t[t.phase.notna() & (t.A == act)]
        g = d.groupby(["user_id", "repo_id", "phase"])[col].mean().unstack().dropna()
        diff = (g["慣れた後"] - g["始め"]).to_numpy()
        users = g.reset_index().user_id.to_numpy()
        uu = np.unique(users)
        idx = {u: np.flatnonzero(users == u) for u in uu}
        bs = [diff[np.concatenate([idx[u] for u in rng.choice(uu, len(uu))])].mean() for _ in range(2000)]
        rows6.append(dict(col=col, act=act, pairs=len(g), early=g["始め"].mean() * 100, late=g["慣れた後"].mean() * 100,
                          diff=diff.mean() * 100, lo=np.percentile(bs, 2.5) * 100, hi=np.percentile(bs, 97.5) * 100))
R6 = pd.DataFrame(rows6)
R6.to_csv("data/derived/familiarity_parts.csv", index=False)
print("\n内訳(%): self 自分でやった / stop 止めた / dec 聞かれて人が決めた / asked エージェントが聞いた")
print(R6.round(1).to_string(index=False))

# ---- エージェントの失敗で手放しが遅れるか(2026-12-04): 始め(1〜3 回目の間)にエージェントの書いた行が後でバグ修正・取り消しされた
# (debt_churn の agent_only かつ debt_strict、W の日時が 4 回目のセッションより前)組と、そうでない組で、慣れた後 − 始め を比べる ----
D = pd.read_parquet("data/derived/debt_churn.parquet")
D = D[D.attr == "agent_only"]
cu = duckdb.sql("select commit_sha sha, any_value(user_id) user_id from 'data/swe-chat/commits.parquet' where user_id is not null group by 1").df()
D = D.merge(cu, on="sha")
s4 = ses[ses.k == 4].set_index(["user_id", "repo_id"]).st
D["s4"] = [s4.get((u, r)) for u, r in zip(D.user_id, D.repo_id)]
D = D[D.s4.notna()]
D["early"] = D.date < pd.to_datetime(D.s4, utc=True)
ed = D[D.early].groupby(["user_id", "repo_id"]).agg(n=("sha", "size"), debt=("debt_strict", "any"))
for col in ["owned", "self"]:
    for act in ["計", "commit", "push"]:
        if col == "self" and act == "計":
            continue
        d = t[t.phase.notna()] if act == "計" else t[t.phase.notna() & (t.A == act)]
        g = d.groupby(["user_id", "repo_id", "phase"])[col].mean().unstack().dropna()
        g = g.join(ed, how="inner")
        g["diff"] = g["慣れた後"] - g["始め"]
        out = g.groupby("debt")["diff"].agg(["size", "mean"])
        print(f"[{col} {act}] 始めにエージェントの書き込みがある組 {len(g)}: 失敗あり {int(out.loc[True, 'size']) if True in out.index else 0} 組 "
              f"差 {out['mean'].get(True, np.nan) * 100:+.1f}pt / 失敗なし {int(out.loc[False, 'size']) if False in out.index else 0} 組 差 {out['mean'].get(False, np.nan) * 100:+.1f}pt")

# ---- merge でも慣れで手放すか(2026-12-04): self_merge.py の squash merge した PR(unknown を除く)をリポジトリごとに merge の時刻で並べ、
# 始め(1〜3 本目)と慣れた後(10 本目以降)で、人が merge した割合(human_merged)を比べる(リポジトリ 1 票、リポジトリを単位の bootstrap)。
pr = pd.read_csv("data/derived/self_merge_prs.csv")
pr = pr[~pr.unknown.astype(bool)].copy()
pr["merged_at"] = pd.to_datetime(pr.merged_at, utc=True)
pr = pr.sort_values(["repo", "merged_at", "n"], kind="stable")
pr["k"] = pr.groupby("repo").cumcount() + 1
pr["ph"] = np.where(pr.k <= 3, "始め", np.where(pr.k >= 10, "慣れた後", None))
g = pr[pr.ph.notna()].groupby(["repo", "ph"]).human_merged.mean().unstack().dropna()
d = (g["慣れた後"] - g["始め"]).to_numpy()
bs = [rng.choice(d, len(d)).mean() for _ in range(2000)]
print(f"\n[merge] リポジトリ {len(g)}: 人が merge した割合 始め {g['始め'].mean() * 100:.1f}% → 慣れた後 {g['慣れた後'].mean() * 100:.1f}%"
      f"  差 {d.mean() * 100:+.1f}pt [{np.percentile(bs, 2.5) * 100:+.1f}, {np.percentile(bs, 97.5) * 100:+.1f}]  下がった {int((d < 0).sum())}・上がった {int((d > 0).sum())}")

# ---- merge の持ち主は時期をまたいで続くか(2026-12-04): PR が 6 本以上のリポジトリを merge の時刻の真ん中で前半・後半に分け、
# 前半に人が merge した割合 h1 ≥ 0.8(人が持つ)/ ≤ 0.2(任せる)のリポジトリが、後半も同じ側(h2 ≥ 0.8 / ≤ 0.2)か。順位相関も。
from scipy.stats import spearmanr  # noqa: E402
pr["i"] = pr.groupby("repo").cumcount()
pr["nr"] = pr.groupby("repo").n.transform("size")
q = pr[pr.nr >= 6].copy()
q["h"] = np.where(q.i < q.nr / 2, "h1", "h2")
hh = q.groupby(["repo", "h"]).human_merged.mean().unstack().dropna()
rho = spearmanr(hh.h1, hh.h2).correlation
keep = hh[hh.h1 >= 0.8]
dele = hh[hh.h1 <= 0.2]
print(f"\n[merge の持ち越し] リポジトリ {len(hh)}、順位相関 {rho:.2f}。前半に人が持つ {len(keep)} → 後半も持つ {(keep.h2 >= 0.8).mean() * 100:.0f}%;"
      f" 前半に任せる {len(dele)} → 後半も任せる {(dele.h2 <= 0.2).mean() * 100:.0f}%")

# ---- merge を人が持つリポジトリの中身(2026-12-04): エージェントが PR を作り人が merge した(取り込みの関門)割合、エージェントの merge が止められた数 ----
kr = set(keep.index)
for name, s in [("前半から人が持つ", pr.repo.isin(kr)), ("ほか(6 本以上)", pr.repo.isin(set(hh.index) - kr))]:
    x = pr[s]
    print(f"[{name}] PR {len(x)}: エージェントが作って人が merge {((x.agent_created) & (x.human_merged)).mean() * 100:.0f}%、"
          f"人が作って人が merge {((x.human_created) & (x.human_merged)).mean() * 100:.0f}%、エージェントの merge が止められた PR {int(x.merge_rejected.sum())}")
print(f"[merge の持ち越しの基準] 後半に人が持つ(h2 ≥ 0.8)リポジトリは全体の {(hh.h2 >= 0.8).mean() * 100:.0f}%({int((hh.h2 >= 0.8).sum())}/{len(hh)})、"
      f"前半に人が持たないリポジトリでは {(hh[hh.h1 < 0.8].h2 >= 0.8).mean() * 100:.0f}%")

# ---- merge の持ち越しを人ごとに(2026-12-04): self_merge_prs.csv の user_id(結びつくセッションの人の最頻)で、PR が 6 本以上の人を
# merge の時刻の真ん中で前半・後半に分ける ----
pu_ = pd.read_csv("data/derived/self_merge_prs.csv")
pu_ = pu_[~pu_.unknown.astype(bool) & pu_.user_id.notna()].copy()
pu_["merged_at"] = pd.to_datetime(pu_.merged_at, utc=True)
pu_ = pu_.sort_values(["user_id", "merged_at", "repo", "n"], kind="stable")
pu_["i"] = pu_.groupby("user_id").cumcount()
pu_["nr"] = pu_.groupby("user_id").n.transform("size")
qq = pu_[pu_.nr >= 6].copy()
qq["h"] = np.where(qq.i < qq.nr / 2, "h1", "h2")
hu = qq.groupby(["user_id", "h"]).human_merged.mean().unstack().dropna()
ku, du = hu[hu.h1 >= 0.8], hu[hu.h1 <= 0.2]
print(f"[merge の持ち越し・人ごと] 人 {len(hu)}、順位相関 {spearmanr(hu.h1, hu.h2).correlation:.2f}。前半に人が持つ {len(ku)} → 後半も {(ku.h2 >= 0.8).mean() * 100:.0f}%;"
      f" 任せる {len(du)} → 後半も {(du.h2 <= 0.2).mean() * 100:.0f}%; 基準 {(hu.h2 >= 0.8).mean() * 100:.0f}%;"
      f" 人が持つ人のうち 2 リポジトリ以上 {int((pu_.groupby('user_id').repo.nunique().reindex(ku.index) >= 2).sum())}")

# ---- merge の持ち越しを厳しめの判定で(2026-12-04): human_merged_strict((#N) が PR だと手元で確かめられるもの)だけを人の merge とし、
# 確かめられない PR(confirmed_pr でない)を除いて同じ比べをする ----
ps = pd.read_csv("data/derived/self_merge_prs.csv")
ps = ps[~ps.unknown.astype(bool) & ps.confirmed_pr.astype(bool)].copy()
ps["merged_at"] = pd.to_datetime(ps.merged_at, utc=True)
ps = ps.sort_values(["repo", "merged_at", "n"], kind="stable")
ps["i"] = ps.groupby("repo").cumcount()
ps["nr"] = ps.groupby("repo").n.transform("size")
qs = ps[ps.nr >= 6].copy()
qs["h"] = np.where(qs.i < qs.nr / 2, "h1", "h2")
hs = qs.groupby(["repo", "h"]).human_merged_strict.mean().unstack().dropna()
ks = hs[hs.h1 >= 0.8]
print(f"[merge の持ち越し・厳しめ] リポジトリ {len(hs)}、順位相関 {spearmanr(hs.h1, hs.h2).correlation:.2f}。前半に人が持つ {len(ks)} → 後半も {(ks.h2 >= 0.8).mean() * 100:.0f}%; 基準 {(hs.h2 >= 0.8).mean() * 100:.0f}%")

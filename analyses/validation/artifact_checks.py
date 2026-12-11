"""PPP3: 査読の「測り方の作りもの」の疑い 2 つを確かめる。

何をしたか
  (1) main・master への push の差(push_when.py: 押しを分け合う人は main・master のとき自分で push する
      +15.6pt、同じ人の同じリポジトリの中 +19.4pt)が、GitHub 上で PR を merge したときの commit
      (squash の「… (#N)」、「Merge pull request #N」、merge commit)を「人の push」と数えたせいでないか。
      self_push.py の判定(GitHub で見つかる commit を持つ checkpoint のうち、結びつくどのセッションでも
      エージェントの git_push が通っていないもの = 人の push)をここで作り直し、merge 由来らしい commit を
      除いた 2 版で push_when.py の比べを数え直した。
        merge らしい commit = status 'ok' の commit で、メッセージ 1 行目が
          「(#数字)」で終わる / 「Merge pull request #」「Merge branch 」「Merge remote-tracking branch 」で始まる /
          「Merge X into Y」の形。commits.parquet に親の数の列は無いので、親が 2 つかは 1 行目の形でしか見分けられない。
        版 A(commit 単位): 「GitHub で見つかる」を merge らしくない commit だけで判定する
          (merge らしい commit でしか見つからない checkpoint は push されたと数えない)。
        版 B(セッション単位): merge らしい commit を持つ checkpoint に結びつくセッションを、人・エージェントどちらの側からも除く。
      「混ぜる人」(人の push 20〜80%、push が起きたセッション 5 以上)は版ごとに選び直す(主)。元の混ぜる人のまま数えた値も出す。
      区間: 人を単位に復元抽出する bootstrap 2000 回(seed 0)。同じリポジトリの中の差も、人を抽出してその人の (人, リポジトリ) を全部入れる。
      元の push_when.py は bootstrap の単位・回数・seed が違う(人 or 組・1000 回・seed 131)ので、ここでは元の版も同じやり方で出し直して比べる。
  (2) 人の id の補い(pipeline/tool_calls.py の user_map: sessions.parquet の user_id が空のセッションは、
      リポジトリの既知の人が 1 人ならその人、いなければ 'repo:' || repo_id を人の id にし、user_inferred = true の印を付ける)
      で、人とリポジトリが同じものになり、person_vs_repo.py の「人の分」が膨らんでいないか。
      person_vs_repo.py と同じモデル(人とリポジトリのランダム切片の線形混合モデル、REML、複数リポジトリの人か
      複数人のリポジトリに属するセルだけ、セルはセッション 3 以上)を、次の版で当て直した。
        元: 全部
        版 S: 補ったセッション(user_inferred)を除く
        版 P: 補ったセッションを 1 つでも持つ人(id)を丸ごと除く
        版 R: 'repo:' の id(リポジトリそのものが人になったもの)だけ除く
      行動は (1) 自分で commit(lib/self_commit.py の sessions())と (2) 自分で push(self_push.py の判定)。
      区間: 人とリポジトリの連結成分を復元抽出する bootstrap(person_vs_repo.py と同じ。分けに使う範囲では
      連結成分 1 つに人は 1 人なので、人を単位にした抽出と同じ)2000 回、seed 0。

使ったデータ
  data/derived/tool_calls_cond.parquet(session_id, user_id, user_inferred, repo_id, session_branch, action, outcome, timestamp, is_entireio)
  data/swe-chat/checkpoints.parquet(checkpoint_pk, session_pks, commit_count)
  data/swe-chat/commits.parquet(checkpoint_pk, status, commit_message)

出力
  data/derived/artifact_checks_push.csv    (1) 版ごとの main・master とそれ以外の人の push 割合、人の中・同じリポジトリの中の差と 95% CI、除いた数
  data/derived/artifact_checks_person.csv  (2) 版ごとの人の割合・リポの割合・差のうち人(と CI)、除いた数

再現
  前提: pipeline で data/derived/tool_calls_cond.parquet ができていること。
  docker compose run --rm -T app python analyses/validation/artifact_checks.py   (NBOOT=2000 既定、NPROC=12 並列で約 24 分。NBOOT=20 で約 3 分の試し)

結果(2026-12-04、NBOOT=2000)
  (1) GitHub で見つかる commit 40,636 のうち merge らしい 7,466(18.4%)。混ぜる人のセッションで merge らしい commit に結びつくのは
      main・master 5〜6%、それ以外のブランチ 25〜29% で、作りものがあるとすれば main 以外の側を押し上げる向き。
      元: main 53.0% 対 それ以外 42.1%、人の中 +15.6 [+4.1, +27.7](58 人)、同じリポの中 +19.4 [+9.0, +29.5](74 組・55 人)。
      A(merge らしい commit を除く、人の push から外れたセッション 154): 人の中 +17.0 [+4.0, +28.8]、同じリポの中 +21.1 [+9.8, +31.2]。
      B(結びつくセッション 1,211 を除く、うち人の push 370): 人の中 +21.2 [+8.8, +33.5]、同じリポの中 +23.7 [+13.1, +34.6]。
      → 差は消えず、むしろ少し大きくなる。
  (2) 補ったセッション 3,205 / 9,864、補った id を持つ人 219(うち repo: 75)/ 557。自分で commit の 差のうち人 / 分散全体の人:
      元 89.1 [66.4, 98.5] / 42.0 [21.1, 59.8]、S(補ったセッションを除く)84.1 [42.0, 96.4] / 40.6、
      R(repo: だけ除く)88.4 [54.8, 97.6] / 41.4、P(補った id の人を丸ごと除く、分けに使う人 86 → 32)91.7 [0.0, 100] / 31.3 [0.0, 57.8]。
      push は 元 65.8 / 26.8、S 62.1 / 24.3、R 64.7 / 25.9、P 99.2 / 47.5。→ 点の値はほぼ動かない(P は人が少なく区間が全域)。
"""
import multiprocessing as mp
import os
import sys
import warnings

import duckdb
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

sys.path.insert(0, "lib")
from self_commit import sessions  # noqa: E402

warnings.filterwarnings("ignore")
pd.set_option("display.width", 250)
NBOOT = int(os.environ.get("NBOOT", 2000))
NPROC = int(os.environ.get("NPROC", 12))
con = duckdb.connect()
TC = "'data/derived/tool_calls_cond.parquet'"

# ====================================================================== (1)
s0 = con.sql(f"""select session_id, any_value(user_id) user_id, any_value(repo_id) repo_id, any_value(session_branch) b,
                        sum((action = 'git_push' and outcome = 'ok')::int) ok
                 from {TC} where not is_entireio group by 1""").df().sort_values("session_id").reset_index(drop=True)
cm = con.sql("""select checkpoint_pk, commit_sha, split_part(coalesce(commit_message, ''), chr(10), 1) l1
                from 'data/swe-chat/commits.parquet' where status = 'ok'""").df()
cm["mergey"] = (cm.l1.str.contains(r"\(#\d+\)\s*$")
                | cm.l1.str.contains(r"^Merge (?:pull request #|branch |remote-tracking branch )")
                | cm.l1.str.contains(r"^Merge \S+ into \S+"))
cpl = con.sql("""select checkpoint_pk, unnest(from_json(session_pks, '["VARCHAR"]')) session_id
                 from 'data/swe-chat/checkpoints.parquet' where commit_count > 0""").df()
pushed_all = set(cm.checkpoint_pk)
pushed_clean = set(cm[~cm.mergey].checkpoint_pk)
merge_cp = set(cm[cm.mergey].checkpoint_pk)
print(f"GitHub で見つかる commit {len(cm)}、うち merge らしい {int(cm.mergey.sum())}({cm.mergey.mean() * 100:.1f}%)。"
      f"見つかる checkpoint {len(pushed_all)}、merge らしい commit を持つ {len(merge_cp & pushed_all)}、"
      f"merge らしい commit でしか見つからない {len(pushed_all - pushed_clean)}")


def push_sessions(pushed, drop_sessions=frozenset()):
    """self_push.py と同じ判定。pushed = GitHub で見つかったとする checkpoint の集合"""
    s = s0[~s0.session_id.isin(drop_sessions)]
    cp = cpl[cpl.checkpoint_pk.isin(pushed)].merge(s0[["session_id", "ok"]], on="session_id", how="left")
    g = cp.groupby("checkpoint_pk").agg(unknown=("ok", lambda x: x.isna().any()), agent=("ok", lambda x: (x.fillna(0) > 0).any()))
    human = g[~g.unknown & ~g.agent].index
    hs = set(cp[cp.checkpoint_pk.isin(human)].session_id)
    s = s.assign(human_cp=s.session_id.isin(hs))
    s = s[s.human_cp | (s.ok > 0)].copy()
    s["self"] = s.human_cp & (s.ok == 0)
    s["main"] = s.b.fillna("").str.lower().isin(["main", "master"])
    return s, hs


def mixers(s):
    u = s.groupby("user_id").agg(n=("self", "size"), h=("self", "mean"))
    u = u[u.n >= 5]
    return set(u[(u.h > 0.2) & (u.h < 0.8)].index)


def compare(s, mix, rng):
    m = s[s.user_id.isin(mix)]
    w = m.groupby(["user_id", "main"]).self.mean().unstack().dropna()
    d = (w[True] - w[False]) * 100
    w2 = m.groupby(["user_id", "repo_id", "main"]).self.mean().unstack().dropna()
    d2 = (w2[True] - w2[False]) * 100
    d2s = d2.groupby(level=0).agg(["sum", "size"])
    persons = sorted(set(d.index) | set(d2s.index))
    dv = d.reindex(persons).to_numpy()
    ssum = d2s["sum"].reindex(persons).fillna(0).to_numpy()
    scnt = d2s["size"].reindex(persons).fillna(0).to_numpy()
    b1, b2 = [], []
    for _ in range(NBOOT):
        k = rng.integers(0, len(persons), len(persons))
        x = dv[k]
        b1.append(np.nanmean(x))
        b2.append(ssum[k].sum() / scnt[k].sum() if scnt[k].sum() > 0 else np.nan)
    pm = m.groupby("main").self.agg(["size", "mean"])
    return dict(混ぜる人=len(mix), セッション=len(m), main_セッション=int(pm.loc[True, "size"]), main_人のpush=round(100 * pm.loc[True, "mean"], 1),
                それ以外_セッション=int(pm.loc[False, "size"]), それ以外_人のpush=round(100 * pm.loc[False, "mean"], 1),
                人の中_人数=len(d), 人の中_差=round(d.mean(), 1), 人の中_CI=f"{np.nanpercentile(b1, 2.5):+.1f}〜{np.nanpercentile(b1, 97.5):+.1f}",
                同リポの中_組=len(d2), 同リポの中_人数=d2.index.get_level_values(0).nunique(), 同リポの中_差=round(d2.mean(), 1),
                同リポの中_CI=f"{np.nanpercentile(b2, 2.5):+.1f}〜{np.nanpercentile(b2, 97.5):+.1f}")


rng = np.random.default_rng(0)
base_s, base_hs = push_sessions(pushed_all)
base_mix = mixers(base_s)
# 人の push としたセッションのうち、merge らしい commit を持つ checkpoint に結びつくもの(main とそれ以外)
mcs = set(cpl[cpl.checkpoint_pk.isin(merge_cp)].session_id)
bm = base_s[base_s.user_id.isin(base_mix)]
print("元の版、混ぜる人のセッション: merge らしい commit に結びつく割合(人の push / エージェントの push、main / それ以外)")
print(bm.assign(mg=bm.session_id.isin(mcs)).groupby(["main", "self"]).mg.agg(["size", "mean"]).round(3).to_string())

rows = []
r = compare(base_s, base_mix, rng)
r.update(版="元(self_push.py の判定)", 除いたcommit=0, 除いたセッション=0, push_が起きたセッション=len(base_s), 人のpush=round(100 * base_s.self.mean(), 1))
rows.append(r)
# 版 A
sa, _ = push_sessions(pushed_clean)
mixa = mixers(sa)
for lab, mx in [("A: merge らしい commit を見つかった数に入れない", mixa), ("A(混ぜる人は元のまま)", base_mix)]:
    r = compare(sa, mx, rng)
    r.update(版=lab, 除いたcommit=int(cm.mergey.sum()), 除いたセッション=len(set(base_s.session_id) - set(sa.session_id)),
             push_が起きたセッション=len(sa), 人のpush=round(100 * sa.self.mean(), 1),
             人のpushから外れた=int((base_s.self & ~base_s.session_id.isin(sa[sa.self].session_id)).sum()))
    rows.append(r)
# 版 B
sb, _ = push_sessions(pushed_all, drop_sessions=mcs)
mixb = mixers(sb)
for lab, mx in [("B: merge らしい commit に結びつくセッションを除く", mixb), ("B(混ぜる人は元のまま)", base_mix)]:
    r = compare(sb, mx, rng)
    r.update(版=lab, 除いたcommit=int(cm.mergey.sum()), 除いたセッション=int(base_s.session_id.isin(mcs).sum()),
             push_が起きたセッション=len(sb), 人のpush=round(100 * sb.self.mean(), 1),
             人のpushから外れた=int((base_s.self & base_s.session_id.isin(mcs)).sum()))
    rows.append(r)
out1 = pd.DataFrame(rows)
out1 = out1[["版"] + [c for c in out1.columns if c != "版"]]
out1.to_csv("data/derived/artifact_checks_push.csv", index=False)
print(out1.T.to_string())

# ====================================================================== (2)
sinfo = con.sql(f"""select session_id, any_value(user_id) user_id, any_value(repo_id) repo_id, bool_or(user_inferred) inferred
                    from {TC} where not is_entireio group by 1""").df().sort_values("session_id").reset_index(drop=True)
data = {}
c = sessions(con).merge(sinfo.drop(columns="user_id"), on="session_id")
data["1 自分で commit"] = c.assign(y=c.self.astype(float))[["session_id", "user_id", "repo_id", "y"]]
p = base_s.merge(sinfo[["session_id"]], on="session_id")
data["2 自分で push"] = p.assign(y=p.self.astype(float))[["session_id", "user_id", "repo_id", "y"]]

inf_sessions = set(sinfo[sinfo.inferred.fillna(False).astype(bool)].session_id)
inf_users = set(sinfo[sinfo.session_id.isin(inf_sessions)].user_id)
repo_users = set(u for u in sinfo.user_id.dropna() if str(u).startswith("repo:"))
print(f"\n補ったセッション {len(inf_sessions)} / {len(sinfo)}、補った id を持つ人 {len(inf_users)}(うち 'repo:' {len(repo_users)})/ {sinfo.user_id.nunique()}")


def eligible(d):
    ns = d.groupby(["user_id", "repo_id"]).session_id.nunique().rename("ns").reset_index()
    ns = ns[ns.ns >= 3]
    d = d.merge(ns[["user_id", "repo_id"]], on=["user_id", "repo_id"])
    d["mu"] = d.user_id.map(ns.groupby("user_id").size()) >= 2
    d["mr"] = d.repo_id.map(ns.groupby("repo_id").size()) >= 2
    return d


def comp(d):
    u = pd.factorize(d.user_id)[0]
    r = pd.factorize(d.repo_id)[0]
    nu = u.max() + 1
    n = nu + r.max() + 1
    return connected_components(coo_matrix((np.ones(len(d)), (u, nu + r)), shape=(n, n)), directed=False)[1][u]


def fit(d):
    d = d.assign(grp=comp(d))
    md = smf.mixedlm("y ~ 1", d, groups="grp", re_formula="0", vc_formula={"person": "0 + C(user_id)", "repo": "0 + C(repo_id)"})
    r = md.fit(reml=True, method=["lbfgs"])
    vc = dict(zip(md.exog_vc.names, r.vcomp))
    vp, vr, ve = vc["person"], vc["repo"], r.scale
    tot = vp + vr + ve
    return vp / tot, vr / tot, vp / (vp + vr) if vp + vr > 0 else np.nan


_BY = {}


def _boot_one(pick):
    bd = pd.concat([_BY[g].assign(user_id=_BY[g].user_id + f"#{i}", repo_id=_BY[g].repo_id + f"#{i}") for i, g in enumerate(pick)],
                   ignore_index=True)
    try:
        return fit(bd)
    except Exception:
        return None


def boot(d, rng):
    """抽出の並び(pick)は親で rng から順に決めてから、当てはめだけを並列にする(結果は並列の数によらない)"""
    global _BY
    d = d.assign(grp=comp(d)).sort_values(["grp", "session_id"])
    gs = np.sort(d.grp.unique())
    _BY = dict(tuple(d.groupby("grp")))
    picks = [rng.choice(gs, size=len(gs), replace=True) for _ in range(NBOOT)]
    with mp.get_context("fork").Pool(NPROC) as pool:
        res = pool.map(_boot_one, picks, chunksize=10)
    return np.array([r for r in res if r is not None])


rows = []
for name, d in data.items():
    d0 = d.dropna(subset=["user_id", "repo_id"])
    vers = [("元(全部)", d0),
            ("S: 補ったセッションを除く", d0[~d0.session_id.isin(inf_sessions)]),
            ("P: 補った id を持つ人を丸ごと除く", d0[~d0.user_id.isin(inf_users)]),
            ("R: 'repo:' の id だけ除く", d0[~d0.user_id.isin(repo_users)])]
    for lab, dv in vers:
        e = eligible(dv)
        conn = e[e.mu | e.mr]
        pt = fit(conn)
        bs = boot(conn, rng)
        lo, hi = np.nanpercentile(bs, 2.5, axis=0), np.nanpercentile(bs, 97.5, axis=0)
        row = dict(行動=name, 版=lab, 行=len(d0), 除いた行=len(d0) - len(dv), 除いた人=d0.user_id.nunique() - dv.user_id.nunique(),
                   分けに使う行=len(conn), 分けに使う人=conn.user_id.nunique(), 複数リポの人=conn[conn.mu].user_id.nunique(),
                   複数人のリポ=conn[conn.mr].repo_id.nunique(),
                   人の割合=round(100 * pt[0], 1), 人CI=f"{100 * lo[0]:.1f}-{100 * hi[0]:.1f}",
                   リポの割合=round(100 * pt[1], 1), リポCI=f"{100 * lo[1]:.1f}-{100 * hi[1]:.1f}",
                   差のうち人=round(100 * pt[2], 1), 差のうち人CI=f"{100 * lo[2]:.1f}-{100 * hi[2]:.1f}", ブート成功=len(bs))
        rows.append(row)
        print(row, flush=True)
out2 = pd.DataFrame(rows)
out2.to_csv("data/derived/artifact_checks_person.csv", index=False)
print(out2.to_string(index=False))

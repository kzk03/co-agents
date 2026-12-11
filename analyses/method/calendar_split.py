"""OOO3 (2): 主な結果を暦で切った検証で再現する。2026 年 1〜6 月(開始時刻 < 2026-07-01)のデータだけで項目・型を作り、
7〜9 月(≥ 2026-07-01)で確かめる。分け目は人ごとの真ん中ではなく全員に共通の暦の日付。

何をしたか
  共通: humanmd_method.load() の t(セッション × 行為、起きたもの)。開始時刻(st)のないセッション(6 件)は使わない。
  (i) 項目の当たり(表 eval と同じ決まり): 前期の場面だけから behavior_items(X 0.8・M 5)と items_recency B(人×行為の前期の最後の
      5 場面、M 3)を作り、後期の場面で humanmd_eval と同じ閾値で当たりを見る。strong_baselines.py の run_all をそのまま使い、
      同じ項目の上で (a) 前半の率・(b) 直近 3/5・(c) 多数派・(c') 表 eval の写し方の多数派と対で比べる(人を単位の bootstrap)。
  (ii) 持ち越し(habit_vs_judgment.py の (1d) keep の作り方を暦で切る): 場面 = commit・push はセッション × 行為(y = owned、感度で self)、
      merge は data/derived/self_merge_prs.csv の PR(unknown を除き user_id のあるもの、y = human_merged、時刻 = merged_at)。
      人×リポジトリ(リポジトリは habit_vs_judgment と同じ: セッションの repo_id の最頻、同数は名前順、小文字)と人ごとに、
      前期の場面と後期の場面がそれぞれ 3 以上ある単位で、前期に持つ(h1 ≥ 0.8)単位のうち後期も持つ(h2 ≥ 0.8)割合、基準(全単位で h2 ≥ 0.8)、
      前期に持たない単位での割合、前期に任せる(≤ 0.2)が後期も任せる割合、順位相関、同じ決まりの項目の当たり(前期 5 場面以上)。
  (iii) 慣れの差(familiarity.py の 始め k ≤ 3・慣れた後 k ≥ 10。k は人×リポジトリの全セッションでの順番、familiarity.py と同じ):
      暦で切ると両方の時期を持つ組が減るので、3 通りで出す。
        F1 前期だけ      : 前期の場面だけで始め・慣れた後(組の始まりも前期)。前期で作った「主張」。
        F2 前期に始まった組を後期で: 最初のセッションが前期の組。始め = k ≤ 3 の前期の場面、慣れた後 = k ≥ 10 の後期の場面。
        F3 後期に始まった組: 最初のセッションが後期の組。両方の時期とも後期(数が少ない)。
      行為 = 計(6 行為)・commit・push(y = owned)と commit・push(y = self)。組 1 票の平均、人を単位の bootstrap。
      merge は PR の k の付け方が別(habit_vs_judgment の (1a))で、暦で切ると両方の時期の組が数組しか残らないので出さない。
使ったデータ: humanmd_method.load() の入力(data/derived/tool_calls_cond.parquet、veto_labels.parquet、ask_units.parquet、
  requested_v2.parquet、data/swe-chat/checkpoints.parquet・commits.parquet)、data/derived/self_merge_prs.csv。
出力
  data/derived/calendar_split_items.csv       (i) 項目の組 × 基準の要約(strong_baselines.csv と同じ列)
  data/derived/calendar_split_items_rows.csv  (i) 項目ごと
  data/derived/calendar_split_keep.csv        (ii) 持ち越しと項目の当たり
  data/derived/calendar_split_fam.csv         (iii) 慣れの差
再現(リポジトリ直下。humanmd_method.py・self_merge.py の前提がそろっていること)
  docker compose run --rm -T app python analyses/method/calendar_split.py
  乱数は numpy default_rng(0)、bootstrap は人を単位に 2000 回。場面は決まった列で並べてから使う。
  (i) の読みのため、暦の項目のある人に絞った真ん中分けの当たり(strong_baselines_items.csv)も出す。
結果(2026-12-04)
  場面 前期 16,194・後期 3,659。人 前期 473・後期 138・両方 65(後期まで使い続けた人は少ない)。
  (i) 行動の Human.md 項目 53(31 人): 当たり 47.3% [30.6, 64.5]。多数派(cat)50.8% との差 −3.5 [−15.3, +7.0]、前半の率と同じ(0.0)、
      直近 3 +1.9 [−6.2, +11.3]。最近 5 場面の項目 84(38 人)43.1% [30.0, 55.7]、多数派に −6.9 [−22.4, +9.7]。任せる 29 項目 68.3%。
      同じ人に絞った真ん中分けでも 42.8%(多数派 47.2%)で、下がったのは暦で切ったからより、後期まで残った人で当たりにくいから。
      → 暦で切ると、項目が多数派に勝つことは再現しない(人と項目が少なく、区間は広い)。
  (ii) 持ち越し(前期・後期とも 3 場面以上): 単位が少ない(人×リポジトリ commit 30・push 28・merge 9)。前期に持つ単位は commit 4・push 3・merge 3 で、
      後期も持つのは commit 1/4・push 1/3・merge 3/3(基準 10%・7%・33%)。順位相関 commit 0.0・push 0.0・merge 0.7。
      項目の当たり commit 46%・push 35%・merge 63%(self 版 commit 87%・push 62%)。merge の「持つなら持ち続ける」は 3/3 で向きは同じだが数が足りない。
      commit・push(owned)は前期 → 後期でほぼ持ち越さない(真ん中分けの 58%・62% は再現しない)。
  (iii) 慣れの差(慣れた後 − 始め、pt): F1 前期だけ 計 −9.9 [−14.9, −4.9](176 組)、push −11.9 [−17.8, −5.8]、commit −5.6 [−11.7, +0.6]
      (familiarity.py の全期間 −9.2・push −11.2・commit −6.3 と同じ)。F2 前期に始まった組を後期で 計 −9.2 [−19.5, +0.7](46 組)、
      push −16.2 [−28.6, −2.8]、commit −5.6 [−21.2, +10.2]。F3 後期に始まった組(19 組)計 +4.6 [−8.6, +18.2] で下がりは見えない(区間は広い)。
"""
import sys

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

sys.path.insert(0, "analyses/method")
from humanmd_method import load  # noqa: E402
from strong_baselines import run_all, sort_t  # noqa: E402

CUT = pd.Timestamp("2026-07-01", tz="UTC")
NB = 2000
pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)
rng = np.random.default_rng(0)

ses, t, v = load()
t = sort_t(t)
t = t[t.st.notna()].copy()
t["late"] = t.st >= CUT
print(f"場面(セッション×行為): 前期 {int((~t.late).sum())}・後期 {int(t.late.sum())}。人: 前期 {t[~t.late].user_id.nunique()}・後期 {t[t.late].user_id.nunique()}・"
      f"両方 {len(set(t[~t.late].user_id) & set(t[t.late].user_id))}")

# ---- (i) 項目の当たりと強い基準 ----
S_i, I_i, maj = run_all(t[~t.late], t[t.late], rng, prefix="暦: ")
S_i.to_csv("data/derived/calendar_split_items.csv", index=False)
I_i.to_csv("data/derived/calendar_split_items_rows.csv", index=False)
print("\n(i) 項目の当たり(1〜6 月で作り 7〜9 月で確かめる)。前期の多数派:", {k: round(x, 3) for k, x in maj.items()})
print(S_i[["組", "基準", "項目", "人", "項目の当たり", "項目lo", "項目hi", "基準の当たり", "差", "差lo", "差hi", "食い違い",
           "場面正解差", "場面正解差lo", "場面正解差hi", "Brier差x100", "Brier差lo", "Brier差hi"]].round(1).to_string(index=False))

# ---- リポジトリ ----
rp = duckdb.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and repo_id is not null group by 1, 2)
                   select session_id, repo_id from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
rp = rp.sort_values("session_id").reset_index(drop=True)

# ---- (ii) 持ち越し ----
cp = t[t.A.isin(["commit", "push"])].merge(rp.assign(repo=rp.repo_id.str.lower())[["session_id", "repo"]], on="session_id")
cp = cp[["user_id", "repo", "session_id", "A", "st", "owned", "self"]].assign(y_owned=lambda d: d.owned.astype(float), y_self=lambda d: d.self.astype(float))
pr = pd.read_csv("data/derived/self_merge_prs.csv")
pr = pr[~pr.unknown.astype(bool) & pr.user_id.notna()].copy()
pr["st"] = pd.to_datetime(pr.merged_at, utc=True)
mg = pd.DataFrame(dict(user_id=pr.user_id, repo=pr.repo.str.lower(), session_id="PR" + pr.n.astype(str), A="merge", st=pr.st,
                       y_owned=pr.human_merged.astype(float), y_self=pr.human_merged.astype(float)))
S = pd.concat([cp.drop(columns=["owned", "self"]), mg], ignore_index=True)
S = S[S.st.notna()].sort_values(["A", "user_id", "repo", "st", "session_id"], kind="stable").reset_index(drop=True)
S["late"] = S.st >= CUT


def keep_cal(ycp, unit, mn=3):
    rows = []
    for a in ["commit", "push", "merge"]:
        d = S[S.A == a].copy()
        d["y"] = d.y_owned if a == "merge" else d[ycp]
        key = ["user_id"] if unit == "人" else ["user_id", "repo"]
        d["h"] = np.where(d.late, "h2", "h1")
        c = d.groupby(key + ["h"]).y.agg(["mean", "size", "sum"]).unstack()
        c = c.dropna()
        c = c[(c[("size", "h1")] >= mn) & (c[("size", "h2")] >= mn)].sort_index()
        if len(c) < 3:
            rows.append(dict(単位=unit, 行為=a, commit_push=ycp[2:], 単位の数=len(c)))
            continue
        h1v, h2v = c[("mean", "h1")].to_numpy(), c[("mean", "h2")].to_numpy()
        n1, s1 = c[("size", "h1")].to_numpy(), c[("sum", "h1")].to_numpy()
        uid = c.index.get_level_values(0).to_numpy()
        k, kk = h1v >= 0.8, h2v >= 0.8
        dl, dd = h1v <= 0.2, h2v <= 0.2
        item = np.where(n1 < 5, "", np.where(h1v >= 0.8, "人がやる", np.where(h1v <= 0.2, "任せる", np.where((h1v >= 0.5) & (s1 >= 2), "聞いてから", ""))))
        hit = np.where(item == "人がやる", h2v >= 0.8, np.where(item == "任せる", h2v <= 0.2, h2v >= 0.5))
        has = item != ""
        uu = np.unique(uid)
        idx = {u: np.flatnonzero(uid == u) for u in uu}

        def st(ix):
            r = [kk[ix][k[ix]].mean() if k[ix].any() else np.nan, kk[ix].mean(), dd[ix][dl[ix]].mean() if dl[ix].any() else np.nan]
            hh = has[ix]
            pu = pd.Series(hit[ix][hh]).groupby(uid[ix][hh]).mean()
            return r + [pu.mean() if len(pu) else np.nan]
        est = st(np.arange(len(uid)))
        bs = np.array([st(np.concatenate([idx[u] for u in rng.choice(uu, len(uu))])) for _ in range(NB)])
        lo, hi = np.nanpercentile(bs, 2.5, axis=0), np.nanpercentile(bs, 97.5, axis=0)
        rows.append(dict(単位=unit, 行為=a, commit_push=ycp[2:], 単位の数=len(c), 人=len(uu), 前期に持つ=int(k.sum()),
                         後期も持つ=est[0] * 100, lo=lo[0] * 100, hi=hi[0] * 100, 基準=est[1] * 100,
                         前期に持たない単位で=kk[~k].mean() * 100 if (~k).any() else np.nan,
                         前期に任せる=int(dl.sum()), 後期も任せる=est[2] * 100, 順位相関=spearmanr(h1v, h2v).correlation,
                         項目=int(has.sum()), 項目の人=len(set(uid[has])), 項目の当たり=est[3] * 100, 当たりlo=lo[3] * 100, 当たりhi=hi[3] * 100))
    return rows


K = pd.DataFrame([r for ycp in ["y_owned", "y_self"] for unit in ["人×リポジトリ", "人"] for r in keep_cal(ycp, unit)])
K.to_csv("data/derived/calendar_split_keep.csv", index=False)
print("\n(ii) 持ち越し(前期 1〜6 月 → 後期 7〜9 月、各 3 場面以上、閾値 0.8)と項目の当たり(%):")
print(K.round(1).to_string(index=False))

# ---- (iii) 慣れの差 ----
ss = ses.merge(rp, on="session_id")
ss["st"] = pd.to_datetime(ss.st, utc=True)
ss = ss.sort_values(["user_id", "repo_id", "st", "session_id"], kind="stable")
ss["k"] = ss.groupby(["user_id", "repo_id"]).cumcount() + 1
ss["first"] = ss.groupby(["user_id", "repo_id"]).st.transform("min")
tf = t.merge(ss[["session_id", "repo_id", "k", "first"]], on="session_id")
tf["phase"] = np.where(tf.k <= 3, "始め", np.where(tf.k >= 10, "慣れた後", None))
tf = tf[tf.phase.notna()]
designs = {
    "F1 前期だけ": tf[~tf.late],
    "F2 前期に始まった組・慣れた後は後期": tf[(tf["first"] < CUT) & (((tf.phase == "始め") & ~tf.late) | ((tf.phase == "慣れた後") & tf.late))],
    "F3 後期に始まった組": tf[(tf["first"] >= CUT) & tf.late],
}
rows = []
for dn, d0 in designs.items():
    for col, acts in [("owned", ["計", "commit", "push"]), ("self", ["commit", "push"])]:
        for act in acts:
            d = d0 if act == "計" else d0[d0.A == act]
            g = d.groupby(["user_id", "repo_id", "phase"])[col].mean().unstack()
            if not {"始め", "慣れた後"} <= set(g.columns):
                rows.append(dict(設計=dn, y=col, act=act, pairs=0))
                continue
            g = g.dropna().sort_index()
            if len(g) < 3:
                rows.append(dict(設計=dn, y=col, act=act, pairs=len(g)))
                continue
            diff = (g["慣れた後"] - g["始め"]).to_numpy()
            users = g.index.get_level_values(0).to_numpy()
            uu = np.unique(users)
            idx = {u: np.flatnonzero(users == u) for u in uu}
            bs = [diff[np.concatenate([idx[u] for u in rng.choice(uu, len(uu))])].mean() for _ in range(NB)]
            rows.append(dict(設計=dn, y=col, act=act, pairs=len(g), users=len(uu), early=g["始め"].mean() * 100, late=g["慣れた後"].mean() * 100,
                             diff=diff.mean() * 100, lo=np.percentile(bs, 2.5) * 100, hi=np.percentile(bs, 97.5) * 100,
                             down=int((diff < 0).sum()), up=int((diff > 0).sum())))
Fm = pd.DataFrame(rows)
Fm.to_csv("data/derived/calendar_split_fam.csv", index=False)
print("\n(iii) 慣れの差(慣れた後 k ≥ 10 − 始め k ≤ 3、組 1 票、pt):")
print(Fm.round(1).to_string(index=False))

# ---- (i) の読み: 暦の当たりが下がったのは人の違いか。同じ人に絞った真ん中分け(strong_baselines_items.csv)と並べる ----
A = pd.read_csv("data/derived/strong_baselines_items.csv")
for g in ["行動(表 eval)・Human.md の項目", "最近 5 場面(items_recency B)・Human.md の項目"]:
    U = set(I_i[I_i.組 == "暦: " + g].user_id)
    x = A[(A.組 == g) & A.user_id.isin(U)]
    pu = x.groupby("user_id")
    print(f"[同じ人の真ん中分け] {g}: 暦の項目の人 {len(U)} のうち {x.user_id.nunique()} 人・項目 {len(x)}: 当たり {pu['hit_項目'].mean().mean() * 100:.1f}%、"
          f"多数派 {pu['hit_(c) 多数派'].mean().mean() * 100:.1f}%")

"""査読の指摘 B(2026-12-04): 慣れによる減少(主張 32、familiarity.py)は測り方の作りものではないか。

何をしたか(表の作り方は familiarity.py と同じ: humanmd_method.load() の t、セッションのリポジトリ = tool_calls_cond の repo_id の最頻、
人×リポジトリの中の順番 k、始め = k ≤ 3、慣れた後 = k ≥ 10。モデルは ZZZ1 と同じ線形確率モデル: 人×リポジトリの固定効果(組の中で中心化)+
暦の月の固定効果、区間は人を単位にした bootstrap 2000 回(組の中で中心化した X'X・X'y を人ごとに足し、引いた回数で重みづけ)、seed 0)。
  B1 共変量を足す:
    sc   = セッションに結びつく commit のある checkpoint(checkpoints.parquet、commit_count > 0)の session_count の最大の log(1+x)と、
           結びつく checkpoint が無いことのダミー(人の commit の判定 lib/self_commit.py は「結びつくどのセッションにもエージェントの commit が無い」
           なので、結びつくセッションが多いほど機械的に人の commit が減りうる)。
    cli  = 記録ツール Entire の cli_version(sessions.parquet、セッション単位。場面が 30 未満の版は「その他」、空は「不明」)の固定効果。
    confirm = 確認が出うるモード(default・acceptEdits・plan)のダミー(ZZZ1 と同じ)。
    Claude Code 自体の版はデータに無い(conversations・sessions・checkpoints の列に無い)。モデルの固定効果は familiarity_confounds.py(b)で済み。
    sc1 = 結びつく commit のある checkpoint がすべて session_count = 1 のセッション(と結びつく checkpoint の無いセッション)だけで推定
          (人の commit の判定が 1 つのセッションだけで決まる場面に絞る)。
  B2 人の最初のリポジトリ(人の最初のセッションのリポジトリ)の組だけで推定(基準のモデルと sc+cli 入り)。
  B3 対照(プラセボ): 重い行為の外で、人の止め(tool_calls_cond の outcome が rejected・interrupted)の有無をセッション単位で:
      軽い = read・read_only・git_read・test_build の呼び出しがあるセッションで、そのどれかが止められたか。
      編集 = file_edit の呼び出しがあるセッションで、どれかが止められたか。
      比べるために重い 6 行為の止め(t の stop、計)も同じ式で出す。基準と confirm 入り。
  B4 組ごとの差(慣れた後 − 始め、素朴な平均、familiarity.py と同じ)の分布: 下がった・同じ・上がった組の割合、人ごとの平均の差で下がった人の割合、
      下がった割合の区間(人を単位の bootstrap)。
  目的変数と行為: 計(6 行為)の owned、commit・push の self(と owned)。
使ったデータ: humanmd_method.load() の入力、data/derived/tool_calls_cond.parquet(repo_id・perm_mode・action・outcome)、
  data/swe-chat/sessions.parquet(cli_version)、data/swe-chat/checkpoints.parquet(session_pks・session_count・commit_count)。
出力: data/derived/review_checks_b.csv(版 × 行為 × 目的変数の late の係数 pt と区間)、data/derived/review_checks_b_dist.csv(B4)、
  data/derived/review_checks_b_desc.csv(始め・慣れた後の sc と cli_version の記述)
再現: humanmd_method.py と同じ前提で、リポジトリ直下で
  docker compose run --rm -T app python analyses/method/review_checks_b.py
  新しい正規表現の判定は作っていない。
結果(2026-12-04、慣れた後 − 始め、pt [人を単位の 95% 区間]):
  記述: 結びつくセッションの数(session_count の最大)は 始め 2.94 → 慣れた後 3.10、すべて 1 の割合 52% → 56% でほとんど変わらない。
    commit の checkpoint があるセッションは 85% → 76% に減る。最頻の cli_version が始めと慣れた後で違う組は 26%。
  B1: 基準 計 owned −10.2 [−15.3, −4.4]・commit self −6.6 [−11.6, −1.8]・push self −8.5 [−14.4, −2.5]。
    +sc(sc_log と checkpoint 無しのダミー)+cli: 計 −8.5 [−13.3, −3.5]・commit self −5.8 [−11.1, −1.1]・push self −4.7 [−11.0, +1.2]。
    push self の縮みは checkpoint 無しのダミー(人の commit になりえない = 結果に近い変数)によるもので、checkpoint のある場面だけで sc_log を入れると
    commit self −7.5 [−13.4, −1.9]・push self −7.5 [−14.2, −1.2](+cli で push self −6.6 [−13.4, +0.3])。
    cli だけ足す: commit self −6.6、push self −7.4 [−13.7, −1.4]。
    sc1(結びつく checkpoint がすべて 1 セッションの場面だけ、場面は約半分): commit self −7.0 [−13.8, +0.5]、push self −5.7 [−14.3, +3.7]、
    さらに cli を足すと commit self −5.6 [−12.1, +1.7]・push self +1.7 [−6.9, +9.4]・計 −3.2 [−8.5, +2.7](半分の標本に版の固定効果を入れると不安定)。
  B2 人の最初のリポジトリだけ(164 組): 計 −11.5 [−16.8, −5.1]、commit self −5.8 [−10.9, −0.2]、push self −10.1 [−16.6, −3.2]。
    +sc+cli で 計 −8.9 [−14.2, −3.2]、commit self −5.5 [−10.6, +0.2]、push self −5.9 [−12.4, +0.5]。
  B3 対照: 軽い呼び出しの止め 5.1% → 3.8%(−2.1 [−4.4, 0.0])、file_edit の止め 5.6% → 2.6%(−2.7 [−4.7, −0.7])、confirm・cli を足しても同じ。
    重い 6 行為の止め 1.5% → 1.0%(−0.3 [−1.2, +0.5])。→ 対照は「変化なし」にならない: 始めのセッションでは重さに関係なく人の止めが多い。
  B4 組ごとの差: 計 owned は 57% の組で下がり 38% で上がる(人ごとでは 59% が下がる)。commit self は 54% の組で変化なし(多くは両方 0)、
    下がった 23% 対 上がった 23% で同数、10pt 以上の下がり 21% 対 上がり 12%(平均の減少は一部の組の大きな下がりによる)。push self は下がり 36% 対 上がり 31%。
  まとめ: 判定の作り(結びつくセッションの数)と記録ツールの版では減少は消えない(sc は時期でほとんど変わらない)。最初のリポジトリでも残る。
    ただし push self は共変量の入れ方で区間が 0 をまたぐ版があり、commit self の減少は「多くの組が下がる」のではなく「一部の組が大きく下がる」形。
    対照の止めも始めに多く、慣れの差は重い行為に固有ではない(プロジェクトの始めは全般に人の介入が多い)。
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/method")
from humanmd_method import load  # noqa: E402

NB = 2000
ses, t, v = load()
rp = duckdb.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and repo_id is not null group by 1, 2)
                   select session_id, repo_id from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
ses = ses.merge(rp, on="session_id").sort_values(["user_id", "repo_id", "st", "session_id"], kind="stable")
ses["k"] = ses.groupby(["user_id", "repo_id"]).cumcount() + 1
ses = ses.sort_values(["user_id", "st", "session_id"], kind="stable")
ses["k_user"] = ses.groupby("user_id").cumcount() + 1
first_repo = ses.groupby("user_id").repo_id.first()
mm = duckdb.sql("""with c as (select session_id, perm_mode m, count(*) n from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and perm_mode is not null group by 1, 2)
                   select session_id, m from (select *, row_number() over (partition by session_id order by n desc, m) r from c) where r = 1""").df()
sc = duckdb.sql("""select session_id, max(session_count) sc_max, bool_and(session_count = 1) sc_all1
                   from (select unnest(from_json(session_pks, '["VARCHAR"]')) session_id, session_count
                         from 'data/swe-chat/checkpoints.parquet' where commit_count > 0) group by 1""").df()
cli = duckdb.sql("select session_id, coalesce(nullif(cli_version, ''), '不明') cli from 'data/swe-chat/sessions.parquet'").df()
ses = ses.merge(mm, on="session_id", how="left").merge(sc, on="session_id", how="left").merge(cli, on="session_id", how="left")
ses["cli"] = ses.cli.fillna("不明")
ses["has_cp"] = ses.sc_max.notna()
ses["sc_log"] = np.log1p(ses.sc_max.fillna(0))
ses["no_cp"] = (~ses.has_cp).astype(float)
ses["sc_all1"] = ses.sc_all1.astype("boolean").fillna(True).astype(bool)
ses["confirm"] = ses.m.isin(["default", "acceptEdits", "plan"]).astype(float)
ses["month"] = pd.to_datetime(ses.st, utc=True).dt.strftime("%Y-%m")
ses["phase"] = np.where(ses.k <= 3, "始め", np.where(ses.k >= 10, "慣れた後", None))
ses["late"] = (ses.phase == "慣れた後").astype(float)
ses["pair"] = ses.user_id + "|" + ses.repo_id
ses["first_repo"] = ses.repo_id == ses.user_id.map(first_repo)
S = ses[ses.phase.notna()].copy()
cols = ["session_id", "repo_id", "k", "k_user", "phase", "late", "pair", "month", "confirm", "cli", "sc_log", "no_cp", "sc_all1", "first_repo"]
tt = t.merge(S[cols], on="session_id")
vc = tt.cli.value_counts()
tt["cli"] = tt.cli.where(tt.cli.map(vc) >= 30, "その他")


def fe_parts(d, y, num, cats):
    X = pd.DataFrame({"late": d.late.to_numpy()}, index=d.index)
    for c in num:
        X[c] = d[c].to_numpy(float)
    for c in cats:
        X = pd.concat([X, pd.get_dummies(d[c], prefix=c, drop_first=True, dtype=float)], axis=1)
    Z = pd.concat([X, d[[y]].astype(float)], axis=1)
    Z = Z - Z.groupby(d.pair.values).transform("mean")
    Z = Z.loc[:, (Z.abs().sum() > 1e-12) | Z.columns.isin(["late", y])]
    Xm, ym = Z.drop(columns=y).to_numpy(), Z[y].to_numpy()
    uid = d.user_id.to_numpy()
    us = np.unique(uid)
    xtx = np.stack([Xm[uid == u].T @ Xm[uid == u] for u in us])
    xty = np.stack([Xm[uid == u].T @ ym[uid == u] for u in us])
    return xtx, xty


def solve(xtx, xty, w):
    return np.linalg.lstsq(np.tensordot(w, xtx, 1), np.tensordot(w, xty, 1), rcond=None)[0][0]


def run(d, y, num=(), cats=("month",)):
    d = d.reset_index(drop=True)
    ok = d.groupby("pair").late.agg(lambda s: s.nunique() == 2)
    d = d[d.pair.map(ok)].reset_index(drop=True)
    if d.pair.nunique() < 5:
        return None
    xtx, xty = fe_parts(d, y, list(num), list(cats))
    nu = len(xtx)
    rng = np.random.default_rng(0)
    b = solve(xtx, xty, np.ones(nu))
    bs = [solve(xtx, xty, np.bincount(rng.integers(0, nu, nu), minlength=nu).astype(float)) for _ in range(NB)]
    g = d.groupby(["pair", "late"])[y].mean().unstack()
    return dict(n=len(d), pairs=d.pair.nunique(), users=nu, mean_y=d[y].mean() * 100, early=g[0.0].mean() * 100, late=g[1.0].mean() * 100,
                coef=b * 100, lo=np.percentile(bs, 2.5) * 100, hi=np.percentile(bs, 97.5) * 100)


rows = []
VARIANTS = [("基準(組+月)", (), ("month",)), ("+sc", ("sc_log", "no_cp"), ("month",)), ("+cli", (), ("month", "cli")),
            ("+sc+cli", ("sc_log", "no_cp"), ("month", "cli")), ("+sc+cli+confirm", ("sc_log", "no_cp", "confirm"), ("month", "cli"))]
TARGETS = [("計", "owned"), ("commit", "self"), ("push", "self"), ("commit", "owned"), ("push", "owned")]
for act, y in TARGETS:
    d0 = tt if act == "計" else tt[tt.A == act]
    for name, num, cats in VARIANTS:
        r = run(d0, y, num, cats)
        if r:
            rows.append(dict(check="B1 共変量", variant=name, act=act, y=y, **r))
    # no_cp(commit の checkpoint が無い)は人の commit になりえないことと同じで結果に近いので、checkpoint のある場面だけで sc_log だけを入れる版
    r = run(d0[d0.no_cp == 0], y, (), ("month",))
    rows.append(dict(check="B1 共変量", variant="checkpoint のある場面だけ", act=act, y=y, **r))
    r = run(d0[d0.no_cp == 0], y, ("sc_log",), ("month",))
    rows.append(dict(check="B1 共変量", variant="checkpoint のある場面だけ +sc_log", act=act, y=y, **r))
    r = run(d0[d0.no_cp == 0], y, ("sc_log",), ("month", "cli"))
    rows.append(dict(check="B1 共変量", variant="checkpoint のある場面だけ +sc_log+cli", act=act, y=y, **r))
    r = run(d0[d0.sc_all1], y, (), ("month",))
    rows.append(dict(check="B1 共変量", variant="sc1(結びつく checkpoint がすべて 1 セッション)", act=act, y=y, **r))
    r = run(d0[d0.sc_all1], y, ("no_cp",), ("month", "cli"))
    rows.append(dict(check="B1 共変量", variant="sc1 +cli", act=act, y=y, **r))
    for name, num, cats in [VARIANTS[0], VARIANTS[3]]:
        r = run(d0[d0.first_repo], y, num, cats)
        if r:
            rows.append(dict(check="B2 最初のリポジトリ", variant=name, act=act, y=y, **r))
    print(act, y, "done", flush=True)

# ---- B3 対照(プラセボ) ----
L = duckdb.sql("""select session_id,
                         sum((action in ('read','read_only','git_read','test_build'))::int) n_light,
                         bool_or(action in ('read','read_only','git_read','test_build') and outcome in ('rejected','interrupted')) stop_light,
                         sum((action = 'file_edit')::int) n_edit,
                         bool_or(action = 'file_edit' and outcome in ('rejected','interrupted')) stop_edit
                  from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1""").df()
PL = S.merge(L, on="session_id")
PL["user_id"] = PL.pair.str.split("|").str[0]
vc2 = PL.cli.value_counts()
PL["cli"] = PL.cli.where(PL.cli.map(vc2) >= 30, "その他")
for lab, sel, y in [("軽い(read・read_only・git_read・test_build)の止め", PL.n_light > 0, "stop_light"), ("file_edit の止め", PL.n_edit > 0, "stop_edit")]:
    d = PL[sel].copy()
    d[y] = d[y].astype(float)
    for name, num, cats in [VARIANTS[0], ("+confirm", ("confirm",), ("month",)), ("+confirm+cli", ("confirm",), ("month", "cli"))]:
        r = run(d, y, num, cats)
        rows.append(dict(check="B3 対照", variant=name, act=lab, y=y, **r))
for name, num, cats in [VARIANTS[0], ("+confirm", ("confirm",), ("month",))]:
    d = tt.copy()
    d["stop"] = d.stop.astype(float)
    r = run(d, "stop", num, cats)
    rows.append(dict(check="B3 対照", variant=name, act="重い 6 行為の止め(比べる)", y="stop", **r))
R = pd.DataFrame(rows)
R.to_csv("data/derived/review_checks_b.csv", index=False)

# ---- B4 組ごとの差の分布 ----
rng = np.random.default_rng(0)
drows = []
for act, y in [("計", "owned"), ("commit", "self"), ("push", "self"), ("commit", "owned"), ("push", "owned")]:
    d = tt if act == "計" else tt[tt.A == act]
    g = d.groupby(["user_id", "pair", "phase"])[y].mean().unstack().dropna()
    diff = (g["慣れた後"] - g["始め"])
    users = g.reset_index().user_id.to_numpy()
    uu = np.unique(users)
    idx = {u: np.flatnonzero(users == u) for u in uu}
    dv = diff.to_numpy()
    bs = [(dv[np.concatenate([idx[u] for u in rng.choice(uu, len(uu))])] < 0).mean() for _ in range(NB)]
    pu = diff.groupby(level=0).mean()
    drows.append(dict(act=act, y=y, pairs=len(dv), users=len(uu), mean_diff=dv.mean() * 100, median_diff=np.median(dv) * 100,
                      down=(dv < 0).mean() * 100, same=(dv == 0).mean() * 100, up=(dv > 0).mean() * 100,
                      down_lo=np.percentile(bs, 2.5) * 100, down_hi=np.percentile(bs, 97.5) * 100,
                      users_down=(pu < 0).mean() * 100, users_same=(pu == 0).mean() * 100, users_up=(pu > 0).mean() * 100,
                      down_10pt=(dv <= -0.1).mean() * 100, up_10pt=(dv >= 0.1).mean() * 100))
D = pd.DataFrame(drows)
D.to_csv("data/derived/review_checks_b_dist.csv", index=False)

# ---- 記述: 始め・慣れた後の sc と cli_version(組 1 票、両方の時期がある組) ----
SS = S.copy()
ok = SS.groupby("pair").late.agg(lambda s: s.nunique() == 2)
SS = SS[SS.pair.map(ok)]
desc = SS.groupby(["pair", "phase"]).agg(sc_max=("sc_log", lambda x: np.expm1(x).mean()), has_cp=("no_cp", lambda x: 1 - x.mean()),
                                          sc_all1=("sc_all1", "mean"), confirm=("confirm", "mean")).groupby("phase").mean()
cl = SS.groupby("phase").cli.agg(lambda s: ", ".join(f"{k} {v * 100:.0f}%" for k, v in s.value_counts(normalize=True).head(5).items()))
desc["cli_top5"] = cl
desc.to_csv("data/derived/review_checks_b_desc.csv")
mc = SS.groupby(["pair", "phase"]).cli.agg(lambda s: s.mode().iloc[0]).unstack()
print(f"始めと慣れた後で最頻の cli_version が違う組: {(mc['始め'] != mc['慣れた後']).mean() * 100:.0f}%({len(mc)} 組)")

pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 80)
print(R.round(1).to_string(index=False))
print("\nB4 組ごとの差の分布(%)")
print(D.round(1).to_string(index=False))
print("\n記述(組 1 票の平均)")
print(desc.round(2).to_string())

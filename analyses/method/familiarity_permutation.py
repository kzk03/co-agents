"""査読 2 回目の指摘(中): 慣れで commit を自分でしなくなる(主張 32、familiarity.py)に対照を付ける。並べ替え検定・平均への回帰・変化が無いはずの量。

何をしたか(表の作り方は familiarity.py と同じ: humanmd_method.load() の t(セッション × 行為、happened のもの)、セッションのリポジトリ =
tool_calls_cond の repo_id の最頻(同数は名前順)、人×リポジトリの中のセッションの順番 k(開始時刻順、同時刻は session_id 順)、
始め = k ≤ 3、慣れた後 = k ≥ 10。差 = 慣れた後 − 始め を、両方に場面がある 人×リポジトリ を 1 票にして平均(familiarity.py の素朴な差と同じ)):
  (a) 並べ替え検定: 人×リポジトリごとに、その組のセッションの順番をでたらめに並べ替えて k を付け直し(組の中だけ。組とセッションは
      pair・session_id の順に並べてから seed 0 の 1 つの乱数列で 1000 回)、同じ差を計算して帰無の分布を作る。
      p(両側)= (1 + |並べ替えの差| ≥ |実際の差| の回数) / 1001、片側(下がる側)も出す。帰無の分布の平均(並べ替えでも出る差)も出す。
  (b) 平均への回帰の確かめ: 組を始めの率で 3 層(低 < 1/3、中 1/3〜2/3、高 > 2/3)に分け、層ごとの差を出す。
      並べ替えのたびに始めの率で層を付け直して層ごとの差を出し、その平均を「平均への回帰だけで出る差」とする。
      実際の差 − 並べ替えの平均 を、層ごとに平均への回帰を超えた分として出す(p は層ごとの並べ替え分布から両側)。
  (c) 対照(人が持つかに関係ない量): セッション単位で エージェントの読み取りの呼び出し数(action = read: Read・Grep・Glob 道具)、
      テスト・ビルドの呼び出し数(action = test_build)、ツール呼び出しの総数(いずれも log(1+x))、読み取りの割合(read / 全呼び出し)、
      テストの有無。セッションの全部(重い行為が無いセッションも含む)を使い、同じ始め・慣れた後・組の平均・並べ替え検定。
      比べやすいように 差 / 標準偏差(始め・慣れた後の値の SD)も出す。人が持つ量も同じ物差しで出す。
  目的変数: 計(6 行為)の owned、commit・push の owned と self。
使ったデータ: humanmd_method.load() の入力(data/derived/tool_calls_cond.parquet、veto_labels.parquet、ask_units.parquet、requested_v2.parquet、
  data/swe-chat/checkpoints.parquet・commits.parquet)、data/derived/tool_calls_cond.parquet(repo_id・action、対照の数)。
出力: data/derived/familiarity_permutation.csv(量ごと: pairs, early, late, diff, null_mean, null_lo, null_hi, p_two, p_down, sd, diff_sd)
  data/derived/familiarity_permutation_strata.csv(量 × 始めの層: pairs, early, late, diff, null_mean, excess, p_two)
再現: humanmd_method.py と同じ前提で、リポジトリ直下で
  docker compose run --rm -T app python analyses/method/familiarity_permutation.py
  乱数: np.random.default_rng(0)、1000 回。
  CSV の割合は 0〜1(print では pt)。
結果(2026-12-04、慣れた後 − 始め。セッション 9,864、人×リポジトリ 693、うち 10 セッション以上 212):
  (a) 計 owned −9.2pt(209 組、帰無の 95% [−3.7, +3.4]、p = 0.001)、commit owned −6.3(p = 0.018)、push owned −11.2(p = 0.001)、
      commit self −5.6(帰無 [−3.2, +3.0]、p = 0.001)、push self −8.2(p = 0.001)。帰無の平均はどれも ±0.1pt。
  (b) 層ごと(計 owned): 始めが低い組 13.9% → 29.7%(+15.8、並べ替えで出る分 +17.0、超えた分 −1.2、p = 0.55)、
      中 −6.8(並べ替え −4.1、超えた分 −2.7、p = 0.24)、高 90.1% → 54.2%(−35.9、並べ替え −18.5、超えた分 −17.4、p < 0.001)。
      commit self: 低 +7.4(並べ替え +5.8、超えた分 +1.6、p = 0.13)、中 −24.7(超えた分 −15.9)、高 −42.9(超えた分 −21.8)。
      → 始めが低い組は平均への回帰の分だけ上がり、全体の減少は始めが高い(人が持っていた)組の、回帰を超えた下がりによる。
  (c) 対照(差 / SD): 呼び出しの総数 −0.00(p = 0.95)は変わらないが、読み取りの数 −0.15 SD(p = 0.018)、読み取りの割合 −1.5pt(p = 0.051)、
      テストの数 +0.12 SD(p = 0.020)、テストの有無 +5.0pt(+0.14 SD、p = 0.006)は動く。人が持つ量は 計 owned −0.30 SD、
      commit self −0.16 SD、push self −0.19 SD。→ 作業の量は同じだが中身(読むよりテスト)も慣れで変わり、commit self の変化の大きさは
      対照の変化と同じくらい。計 owned・push は対照の約 2 倍。
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/method")
from humanmd_method import load  # noqa: E402

NP = 1000
ses, t, v = load()
rp = duckdb.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and repo_id is not null group by 1, 2)
                   select session_id, repo_id from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
ses = ses.merge(rp, on="session_id").sort_values(["user_id", "repo_id", "st", "session_id"], kind="stable").reset_index(drop=True)
ses["k"] = ses.groupby(["user_id", "repo_id"]).cumcount() + 1
ses["pair"] = ses.user_id + "|" + ses.repo_id
# 並べ替えに使う: 組のコードとセッションのコード(pair, k の順)
ses = ses.sort_values(["pair", "k"], kind="stable").reset_index(drop=True)
ses["sidx"] = np.arange(len(ses))
pair_codes, pair_names = pd.factorize(ses.pair, sort=True)
ses["pidx"] = pair_codes
NPAIR = len(pair_names)
starts = ses.groupby("pidx").sidx.min().to_numpy()
sizes = ses.groupby("pidx").size().to_numpy()
big = np.flatnonzero(sizes >= 10)  # 慣れた後がありうる組だけ並べ替えれば足りる(それ以外は慣れた後が無く差に入らない)
print(f"セッション {len(ses):,}、人×リポジトリ {NPAIR:,}(10 セッション以上 {len(big)})")

# ---- 対照: セッション単位の量 ----
cnt = duckdb.sql("""select session_id, count(*) n_all, count(*) filter (where action = 'read') n_read,
                    count(*) filter (where action = 'test_build') n_test
                    from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1""").df()
ses = ses.merge(cnt, on="session_id", how="left").sort_values("sidx").reset_index(drop=True)
for col in ["n_all", "n_read", "n_test"]:
    ses[col] = ses[col].fillna(0)
ses["log_read"] = np.log1p(ses.n_read)
ses["log_test"] = np.log1p(ses.n_test)
ses["log_all"] = np.log1p(ses.n_all)
ses["share_read"] = np.where(ses.n_all > 0, ses.n_read / ses.n_all.where(ses.n_all > 0, 1), np.nan)
ses["any_test"] = (ses.n_test > 0).astype(float)

t = t.merge(ses[["session_id", "sidx", "pidx"]], on="session_id")
OUTCOMES = {
    "計 owned": t.owned.astype(float).to_numpy(), "commit owned": np.where(t.A == "commit", t.owned, np.nan),
    "push owned": np.where(t.A == "push", t.owned, np.nan), "commit self": np.where(t.A == "commit", t.self, np.nan),
    "push self": np.where(t.A == "push", t.self, np.nan),
}
CONTROLS = {"対照: 読み取りの数 log(1+x)": "log_read", "対照: テストの数 log(1+x)": "log_test", "対照: 呼び出しの総数 log(1+x)": "log_all",
            "対照: 読み取りの割合": "share_read", "対照: テストの有無": "any_test"}
# 量ごとに (場面のセッション番号, 組番号, 値) を持つ
Q = {}
for name, y in OUTCOMES.items():
    m = ~np.isnan(y.astype(float))
    Q[name] = (t.sidx.to_numpy()[m], t.pidx.to_numpy()[m], y[m].astype(float))
for name, col in CONTROLS.items():
    m = ses[col].notna().to_numpy()
    Q[name] = (ses.sidx.to_numpy()[m], ses.pidx.to_numpy()[m], ses[col].to_numpy(float)[m])


def pair_means(kk, q):
    """各セッションの順番 kk の下で、組ごとの 始め・慣れた後 の平均(両方ある組だけ)"""
    s, p, y = q
    k = kk[s]
    ph = np.where(k <= 3, 0, np.where(k >= 10, 1, -1))
    m = ph >= 0
    idx = p[m] * 2 + ph[m]
    n = np.bincount(idx, minlength=2 * NPAIR).reshape(NPAIR, 2)
    sm = np.bincount(idx, weights=y[m], minlength=2 * NPAIR).reshape(NPAIR, 2)
    ok = (n[:, 0] > 0) & (n[:, 1] > 0)
    return sm[ok, 0] / n[ok, 0], sm[ok, 1] / n[ok, 1]


def stratum(e):
    return np.where(e < 1 / 3, "低(< 1/3)", np.where(e <= 2 / 3, "中(1/3〜2/3)", "高(> 2/3)"))


STRATA = ["低(< 1/3)", "中(1/3〜2/3)", "高(> 2/3)"]
k_obs = ses.k.to_numpy()
obs, obs_strata = {}, {}
for name, q in Q.items():
    e, l = pair_means(k_obs, q)
    obs[name] = (e, l)
    st = stratum(e)
    obs_strata[name] = {s: (len(e[st == s]), e[st == s].mean() if (st == s).any() else np.nan, l[st == s].mean() if (st == s).any() else np.nan,
                            (l - e)[st == s].mean() if (st == s).any() else np.nan) for s in STRATA}

rng = np.random.default_rng(0)
null = {name: np.empty(NP) for name in Q}
null_strata = {name: {s: np.full(NP, np.nan) for s in STRATA} for name in Q}
for i in range(NP):
    kk = k_obs.copy()
    for p in big:
        a, n = starts[p], sizes[p]
        kk[a:a + n] = rng.permutation(n) + 1
    for name, q in Q.items():
        e, l = pair_means(kk, q)
        d = l - e
        null[name][i] = d.mean()
        st = stratum(e)
        for s in STRATA:
            if (st == s).any():
                null_strata[name][s][i] = d[st == s].mean()

rows, rows_s = [], []
for name in Q:
    e, l = obs[name]
    d = (l - e).mean()
    z = null[name]
    sd = np.concatenate([e, l]).std(ddof=1)
    rows.append(dict(q=name, pairs=len(e), early=e.mean(), late=l.mean(), diff=d, null_mean=z.mean(), null_lo=np.percentile(z, 2.5),
                     null_hi=np.percentile(z, 97.5), p_two=(1 + (np.abs(z) >= abs(d)).sum()) / (NP + 1),
                     p_down=(1 + (z <= d).sum()) / (NP + 1), sd=sd, diff_sd=d / sd if sd > 0 else np.nan,
                     pairs_down=int((l < e).sum()), pairs_up=int((l > e).sum())))
    for s in STRATA:
        n, em, lm, dm = obs_strata[name][s]
        zs = null_strata[name][s]
        zs = zs[~np.isnan(zs)]
        rows_s.append(dict(q=name, stratum=s, pairs=n, early=em, late=lm, diff=dm, null_mean=zs.mean() if len(zs) else np.nan,
                           excess=dm - zs.mean() if len(zs) else np.nan,
                           p_two=(1 + (np.abs(zs - zs.mean()) >= abs(dm - zs.mean())).sum()) / (len(zs) + 1) if len(zs) and n else np.nan))
R = pd.DataFrame(rows)
S = pd.DataFrame(rows_s)
R.to_csv("data/derived/familiarity_permutation.csv", index=False)
S.to_csv("data/derived/familiarity_permutation_strata.csv", index=False)
pd.set_option("display.width", 250)
pd.set_option("display.max_columns", None)
pct = R.copy()
m = ~pct.q.str.contains("log")
for c_ in ["early", "late", "diff", "null_mean", "null_lo", "null_hi"]:
    pct.loc[m, c_] *= 100
print("\n(a)(c) 慣れた後 − 始め(人の量・割合は pt、log は対数のまま)、並べ替え 1000 回の帰無の分布と p:")
print(pct.round(3).to_string(index=False))
ps = S.copy()
m = ~ps.q.str.contains("log")
for c_ in ["early", "late", "diff", "null_mean", "excess"]:
    ps.loc[m, c_] *= 100
print("\n(b) 始めの率の層ごとの差と、並べ替え(平均への回帰だけで出る差)との違い:")
print(ps[~ps.q.str.contains("対照")].round(2).to_string(index=False))

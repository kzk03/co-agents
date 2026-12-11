"""SSS4: PR を作ってから merge されるまでの時間は増えているか(ユーザーの質問 2026-12-08)。

やったこと
  1. 作成の時刻: conversations の tool_use で `gh pr create` を含む Bash か *create_pull_request の MCP を取り、tool_result の
     github.com/O/R/pull/N(/pull/new/ は除く。gh は最後の URL、MCP は最初の URL)を PR とする。拒否された呼び出し・
     「already exists」(既にある PR の URL)は除く。PR ごとに最初の呼び出しの tool_use の時刻 = created_at。
     → 作成の時刻が取れるのは「記録のあるセッションでエージェントが PR を作った」ものだけ。人が作った PR は入らない。
  2. merge: data/derived/self_merge_prs.csv(self_merge.py。squash commit の (#N) と commit_date = merged_at、
     merge した側 agent_merged / human_merged / unknown)の agent_created の PR と (repo, n) の完全一致で結ぶ
     (持ち主が同じ別リポジトリを同じ番号で結ぶと作成が merge の数週間後になる誤りが出たので使わない)。
     merge が作成の −5 分より前のものは除く(0 件)。0.1 分未満は 0.1 分にして log10。
     確かめ: 作成の --title と squash の 1 行目(「 (#N)」を除く)の一致、15 件を読む(random_state=0、判定は JUDGE に書いた)。
  3. 付けたもの: 作成したセッションの最後の記録(tool_calls_cond)までに merge = セッション中、月(作成、UTC)、週末・UTC 時刻、
     チーム(repositories.num_contributors_in_dataset と この表の作成者数の大きい方 ≥ 2)、CI(merge_ci_prs.csv の ci がリポジトリの PR の半分以上)、
     大きさ(squash commit の追加 + 削除行、3 分位)、同じコマンドで create と merge。
  4. 打ち切り: merge されなかった PR・観察の終わり(repositories.last_scraped_at)より後の merge は見えない。主の分析は
     「作成 + 7 日 ≤ 観察の終わり」かつ「7 日以内に merge」にそろえる(後の月ほど長い merge が見えない偏りを消すため)。
  5. 傾き: log10(分) を月(連続)に回帰。プール・リポジトリの固定効果・統制つき・人の固定効果・merge した側ごと・チーム/1 人。
     区間はリポジトリ(人の固定効果は人)を単位にした bootstrap(2000 回、seed 0)の 2.5–97.5%。MDE(80%・両側 5%)= 2.8 × 頑健な SE
     (再標本の四分位幅 / 1.349)を 6 か月の倍率で表す。セッション中の割合も同じ形(線形確率)。
     頑健な比べ: リポジトリの中で作成順に前半・後半に分け(PR 6 本以上、時期が半月以上離れる、各半分 3 本以上)、中央値の log 比をリポジトリ 1 票で。
     構成: 群(merge した側 × チーム × 同じコマンド)の log 平均を全期間で固定し、月ごとの構成だけで予測した値と実際を並べる。

使ったデータ
  data/swe-chat/conversations.parquet、commits.parquet(大きさ)、repositories.parquet、data/derived/tool_calls_cond.parquet、
  data/derived/self_merge_prs.csv(analyses/humanmd/self_merge.py)、data/derived/merge_ci_prs.csv(analyses/validation/merge_ci.py)。外部 API は使わない。

出力
  data/derived/pr_merge_time_prs.csv(PR ごと)、_dist.csv(分布)、_by_month.csv(月ごと + 構成)、_trend.csv(傾き)、_groups.csv(群ごと)、
  _composition.csv(構成だけの予測)、_repo_vote_by_month.csv、_repo_halves.csv、data/derived/audit_samples/pr_merge_time_2026-12-08.csv(読んだ 15 件)

再現手順(リポジトリ直下で)
  docker compose run --rm -T app python analyses/merge/pr_merge_time.py   (約 6 分。self_merge.py・merge_ci.py の後)

結果(2026-12-08 実行)
  - 作成の呼び出し 5,424 → URL の取れた作成 4,870。self_merge の agent_created 1,596 のうち完全一致 1,577 PR(83 リポジトリ・81 人。
    merge: エージェント 1,118・人 424・不明 35)。題名一致 82%(不一致は merge 時の題名直し)、読んだ 15/15 が正しい結び付け。
  - 分布(1,577): 中央値 12.9 分(四分位 5.3–39.7)、10 分以内 41%・1 時間以内 79%・1 日以内 97%・7 日超 0.4%。
    エージェントの merge 11.0 分(セッション中 95%)、人の merge 27.4 分(四分位 7.9–151、セッション中 29%)。
  - 月ごとの中央値(2–9 月)8.8・16.1・19.1・10.3・11.7・10.5・13.5・14.0 分。人の merge の割合 71% → 18%、チームの割合 53% → 1% と構成が大きく動く。
    PR の 42% が 1 リポジトリ(theurgicduke771/dataq、600 本)。
  - 傾き(主、log10/月): プール +0.039 [−0.016, +0.114](6 か月で ×1.7)、リポジトリの中 −0.010 [−0.37, +0.11](×0.88、効く 20 リポジトリ、MDE ×22)、
    統制つき +0.012、人の中 −0.004、人の merge だけ・リポジトリの中 −0.085 [−0.33, +0.15](12)。チームのリポジトリの中 +0.47 は 4 リポジトリのみ。
    前半・後半: 9 リポジトリで長くなった 4・短くなった 5、中央 ×0.92。セッション中の割合 プール +9.2pt/月 [+3.1, +12.6]、リポジトリの中 +1.2 [−3.5, +12.0]。
  - 群: 週末 12.0 対 平日 13.1 分、UTC 12–17 時 16.9 分(ほか 11–14)、大きい PR 31 分・小さい 6 分、CI あり 12.5・なし 10.2。
  - 読み: 「merge までの時間が増えている」は、プールでもリポジトリ・人の中でも見えない(区間は 0 をまたぎ、リポジトリの中の推定は効く群が 20 と少なく MDE が大きい)。
    人の merge だけ見ると 4 月以降の中央値は伸びて見えるが、これは人が merge する PR が減り、別のリポジトリに移った構成の変化で、同じリポジトリの中では伸びていない。
    限界: 作成時刻はエージェントが作った PR だけ、merge は squash で checkpoint に結びつくものだけ(作った PR のうち見えた割合が月で 18–71% と動く)、
    未 merge と 7 日超は見えない、時刻は UTC(現地の夜・週末は分からない)、review の開始は分からない(GitHub の timeline が要る)。
"""
import re

import duckdb
import numpy as np
import pandas as pd

pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 120)
pd.set_option("display.max_columns", 40)
con = duckdb.connect()
CONV = "'data/swe-chat/conversations.parquet'"
TC = "'data/derived/tool_calls_cond.parquet'"
OUT = "data/derived/pr_merge_time"
AUDIT = "data/derived/audit_samples/pr_merge_time_2026-12-08.csv"
B, SEED = 2000, 0
CAP_D = 7  # 見る窓(日)。作成から 7 日以内の merge だけを全月そろえて見る

# ---------- 1. エージェントの PR 作成の呼び出し(時刻と PR の URL) ----------
ev = con.sql(f"""
  select u.session_id, u.tool_call_id, u.user_id, lower(u.repo_id) conv_repo, u.tool_name, u.command,
         u.timestamp t_use, r.timestamp t_res, r.content res
  from {CONV} u left join {CONV} r on u.session_id = r.session_id and u.tool_call_id = r.tool_call_id and r.turn_type = 'tool_result'
  where u.turn_type = 'tool_use' and u.repo_id <> 'entireio/cli'
    and (regexp_matches(coalesce(u.command, ''), 'gh pr create') or regexp_matches(u.tool_name, 'create_pull_request'))
  order by u.session_id, u.timestamp, u.tool_call_id""").df()
print(f"PR を作るエージェントの呼び出し {len(ev)}(セッション {ev.session_id.nunique()})")
URL = re.compile(r"github\.com/([\w.-]+/[\w.-]+)/pull/(\d+)", re.I)
REJ = re.compile(r"doesn't want to proceed|Permission for this action was denied|was rejected|denied by", re.I)
EXISTS = re.compile(r"already exists", re.I)
TITLE = re.compile(r"""--title[ =](?:"((?:[^"\\]|\\.)*)"|'([^']*)')|"title":\s*"((?:[^"\\]|\\.)*)\"""")
rows = []
for e in ev.itertuples():
    res = e.res if isinstance(e.res, str) else ""
    if REJ.search(res[:600]):
        continue
    urls = [(m.group(1).lower(), int(m.group(2))) for m in URL.finditer(res) if "/pull/new/" not in m.group(0)]
    if not urls:
        continue
    cmd = e.command if isinstance(e.command, str) else str(e.tool_name)
    # gh pr create は作った URL を出力の最後に出す → 最後の URL。MCP は結果の最初の URL
    r_, n_ = urls[-1] if "gh pr create" in cmd else urls[0]
    tm = TITLE.search(cmd)
    rows.append(dict(session_id=e.session_id, tool_call_id=e.tool_call_id, user_id=e.user_id, repo=r_, n=n_,
                     t_use=e.t_use, t_res=e.t_res,
                     exists=bool(EXISTS.search(res[:600])),  # 「… already exists: URL」は既にある PR。作成の時刻ではない
                     same_cmd_merge=bool(re.search(r"gh pr merge|merge_pull_request", cmd)),
                     title=(next(g for g in tm.groups() if g is not None) if tm else None),
                     cmd=cmd[:400], res=res[-300:]))
cr = pd.DataFrame(rows)
print(f"URL の取れた作成 {len(cr)}(うち already exists {int(cr.exists.sum())})、PR {cr[['repo', 'n']].drop_duplicates().shape[0]}")

# ---------- 2. self_merge_prs(squash merge の PR)に結ぶ ----------
# 結び方は (URL の repo, 番号) と self_merge_prs の (repo, n) の完全一致だけ。self_merge.py の agent_created(改名をまとめた判定)が True のものに限る。
# (持ち主が同じ別リポジトリを同じ番号で結ぶと、作成が merge の数週間後になる誤りが出た → 使わない)
sm = pd.read_csv("data/derived/self_merge_prs.csv")
sm["merged_at"] = pd.to_datetime(sm.merged_at, utc=True)
for c in ("st", "en"):
    sm[c] = pd.to_datetime(sm[c], utc=True, format="ISO8601")
first = (cr[~cr.exists].sort_values(["repo", "n", "t_use", "tool_call_id"], kind="mergesort")
         .groupby(["repo", "n"], sort=True).head(1))
pr = sm[sm.agent_created].merge(first.drop(columns=["exists"]).rename(columns={"user_id": "creator", "session_id": "c_session"}),
                                on=["repo", "n"], how="inner")
print(f"self_merge_prs {len(sm)}、agent_created {int(sm.agent_created.sum())} → 作成の呼び出しと完全一致 {len(pr)}")
pr["created_at"] = pd.to_datetime(pr.t_use, utc=True)
pr["ttm_min"] = (pr.merged_at - pr.created_at).dt.total_seconds() / 60
neg = pr.ttm_min < 0
print(f"merge が作成の呼び出しより前 {int(neg.sum())}(最小 {pr.ttm_min.min():.2f} 分。merge の時刻は秒で切り捨て・同じコマンドで merge)")
bad = pr.ttm_min < -5
pr = pr[~bad].copy()
pr["ttm_min"] = pr.ttm_min.clip(lower=0.1)  # 0.1 分未満は 0.1 分(log のため)
pr["ly"] = np.log10(pr.ttm_min)
# 題名の一致(結び付けの確かめ): 作成の --title と squash commit の 1 行目から「 (#N)」を除いたもの
norm = lambda s: re.sub(r"\s+", " ", re.sub(r"\\(.)", r"\1", str(s))).strip().lower()  # noqa: E731
pr["subj0"] = pr.subj.str.replace(r"\s*\(#\d+\)\s*$", "", regex=True)
pr["title_eq"] = np.where(pr.title.notna(), [norm(a) == norm(b) for a, b in zip(pr.title, pr.subj0)], np.nan)
print(f"題名が取れた {int(pr.title.notna().sum())} のうち squash の 1 行目と一致 {np.nanmean(pr.title_eq.astype(float)):.1%}")

# 作成したセッションの記録の最初・最後
ses = con.sql(f"select session_id c_session, min(timestamp) c_st, max(timestamp) c_en from {TC} where not is_entireio group by 1").df()
pr = pr.merge(ses, on="c_session", how="left")
pr["c_en"] = pd.to_datetime(pr.c_en, utc=True)
pr["in_session"] = pr.merged_at <= pr.c_en + pd.Timedelta(minutes=1)
pr["person"] = pr.creator.fillna(pr.user_id)
pr["merger"] = np.where(pr.unknown, "unknown", np.where(pr.agent_merged, "agent", "human"))
pr["month"] = pr.created_at.dt.strftime("%Y-%m")
pr["mi"] = (pr.created_at - pd.Timestamp("2026-01-01", tz="UTC")).dt.total_seconds() / (86400 * 30.44)  # 月の連続値
pr["weekend"] = pr.created_at.dt.dayofweek >= 5
pr["hour"] = pr.created_at.dt.hour
pr["hour4"] = pd.cut(pr.hour, [-1, 5, 11, 17, 23], labels=["00-05", "06-11", "12-17", "18-23"]).astype(str)

# 観察の終わり(リポジトリの last_scraped_at、無ければ全体の最大)
rp = con.sql("""select lower(repo_id) repo, num_contributors_in_dataset ncontrib, last_scraped_at from 'data/swe-chat/repositories.parquet'""").df()
rp["last_scraped_at"] = pd.to_datetime(rp.last_scraped_at, utc=True)
pr = pr.merge(rp, on="repo", how="left")
END = rp.last_scraped_at.max()
pr["obs_end"] = pr.last_scraped_at.fillna(END)
pr["window_ok"] = pr.created_at + pd.Timedelta(days=CAP_D) <= pr.obs_end
# 1 人か複数人か: データ上の寄与者数(repositories)と、この PR 表の作成者の数の大きい方
nper = pr.groupby("repo").person.nunique()
pr["team"] = np.maximum(pr.ncontrib.fillna(1), pr.repo.map(nper)) >= 2
# CI(merge_ci.py の手元のクローンでの判定)。リポジトリ単位: PR の半分以上で ci
mc = pd.read_csv("data/derived/merge_ci_prs.csv")[["repo", "n", "ci"]]
rci = mc.groupby("repo").ci.mean()
pr["ci_repo"] = pr.repo.map(rci).map(lambda x: "unknown" if pd.isna(x) else ("yes" if x >= 0.5 else "no"))
# PR の大きさ: squash commit の追加 + 削除行
sz = con.sql("""select split_part(commit_message, chr(10), 1) subj, commit_date, max(total_additions + total_deletions) lines, max(files_changed_count) files
                from 'data/swe-chat/commits.parquet' where status = 'ok' group by 1, 2""").df()
sz["commit_date"] = pd.to_datetime(sz.commit_date, utc=True)
pr = pr.merge(sz.rename(columns={"commit_date": "merged_at"}), on=["subj", "merged_at"], how="left")
pr["size3"] = pd.qcut(pr.lines.rank(method="first"), 3, labels=["small", "mid", "large"]).astype(str).where(pr.lines.notna(), "unknown")
pr = pr.sort_values(["created_at", "repo", "n"], kind="mergesort").reset_index(drop=True)
print(f"PR {len(pr)}(リポジトリ {pr.repo.nunique()}、人 {pr.person.nunique()})、merge: {pr.merger.value_counts().to_dict()}、"
      f"窓 {CAP_D} 日が観察できる {int(pr.window_ok.sum())}、大きさが取れた {int(pr.lines.notna().sum())}")


# ---------- 3. 分布 ----------
def summ(d):
    t = d.ttm_min
    return pd.Series(dict(n=len(d), q25=t.quantile(.25), med=t.median(), q75=t.quantile(.75), q90=t.quantile(.9),
                          le10m=(t <= 10).mean(), le1h=(t <= 60).mean(), le1d=(t <= 1440).mean(), gt7d=(t > 7 * 1440).mean(),
                          in_sess=d.in_session.mean(), geo_mean=10 ** d.ly.mean()))


print("\n== 3. 作成から merge まで(分)の分布(merge された PR だけ)==")
dist = pd.concat({"all": summ(pr), **{f"merger={k}": summ(g) for k, g in pr.groupby("merger")}}, axis=1).T
print(dist.round(3).to_string())
dist.to_csv(f"{OUT}_dist.csv")

print("\n== 4. 月ごと(作成した月、UTC)==")
bym = pr.groupby("month").apply(summ, include_groups=False)
comp = pr.groupby("month").agg(repos=("repo", "nunique"), people=("person", "nunique"), human=("merger", lambda s: (s == "human").mean()),
                               team=("team", "mean"), ci_yes=("ci_repo", lambda s: (s == "yes").mean()), med_lines=("lines", "median"),
                               same_cmd=("same_cmd_merge", "mean"), window_ok=("window_ok", "mean"))
bym = bym.join(comp)
print(bym.round(3).to_string())
bym.to_csv(f"{OUT}_by_month.csv")
for k in ("human", "agent"):
    print(f"-- merger={k}")
    print(pr[pr.merger == k].groupby("month").apply(summ, include_groups=False)[["n", "med", "q75", "le1h", "gt7d", "in_sess"]].round(3).to_string())

# merge が観察できた割合(作成した PR のうち squash commit が見つかったもの)。squash 以外の merge・未 merge・観察後の merge は区別できない
allc = first[["repo", "n", "t_use"]].copy()
allc["month"] = pd.to_datetime(allc.t_use, utc=True).dt.strftime("%Y-%m")
allc["obs"] = list(zip(allc.repo, allc.n))
seen = set(zip(pr.repo, pr.n))
allc["merged_seen"] = allc.obs.map(lambda x: x in seen)
print("\n作成した PR(URL の取れたもの)のうち squash merge が見つかった割合(月ごと):")
print(allc.groupby("month").merged_seen.agg(["size", "mean"]).round(3).T.to_string())


# ---------- 5. 傾き(log10 分 / 月)。全体・リポジトリの中・人の中・統制つき ----------
def demean(df, cols, by):
    return df[cols] - df.groupby(by)[cols].transform("mean")


def slope(df, fe=None, controls=()):
    """log10(分) を月(連続)に回帰した傾き。fe があれば固定効果(群の中で平均を引く)。controls はダミー化して足す。"""
    X = df[["mi"]].astype(float)
    if controls:
        X = pd.concat([X, pd.get_dummies(df[list(controls)].astype(str), drop_first=True).astype(float)], axis=1)
    y = df.ly.astype(float)
    if fe:
        Xd = X - X.groupby(df[fe].values).transform("mean")
        yd = y - y.groupby(df[fe].values).transform("mean")
    else:
        Xd = X - X.mean()
        yd = y - y.mean()
    Xd = Xd.loc[:, Xd.std() > 0]
    if "mi" not in Xd or len(df) < 5:
        return np.nan
    b = np.linalg.lstsq(Xd.values, yd.values, rcond=None)[0]
    return b[list(Xd.columns).index("mi")]


def boot(df, fn, cluster):
    rng = np.random.default_rng(SEED)
    g = {k: v.values for k, v in df.groupby(cluster, sort=True).groups.items()}
    keys = list(g)
    out = []
    for _ in range(B):
        pick = rng.choice(len(keys), len(keys))
        idx = np.concatenate([g[keys[i]] for i in pick])
        d = df.loc[idx].copy()
        # 同じ群が何度も選ばれたら別の群として扱う(固定効果のため)
        d["_cl"] = np.repeat(np.arange(len(pick)), [len(g[keys[i]]) for i in pick])
        out.append(fn(d))
    return np.array(out)



res = []


def run(name, df, fe, controls=(), cluster="repo"):
    df = df.reset_index(drop=True)
    if fe and fe != cluster:
        keep = df.groupby(fe).mi.transform(lambda s: s.max() - s.min() > 0.5)  # 2 つ以上の時期にまたがる群だけが傾きに効く
    else:
        keep = df.groupby(fe).mi.transform(lambda s: s.max() - s.min() > 0.5) if fe else pd.Series(True, index=df.index)
    est = slope(df, fe, controls)
    if fe == cluster:
        bs = boot(df, lambda d: slope(d, "_cl", controls), cluster)
    elif fe is None:
        bs = boot(df, lambda d: slope(d, None, controls), cluster)
    else:  # 人の固定効果をリポジトリの再標本で(人は複数リポジトリにまたがるので、群の名前は人 × 再標本の番号)
        bs = boot(df, lambda d: slope(d.assign(_fe=d[fe].astype(str) + "#" + d._cl.astype(str)), "_fe", controls), cluster)
    q1, q3 = np.nanpercentile(bs, [25, 75])
    se = (q3 - q1) / 1.349  # 少ない群の再標本は裾が重いので、四分位から出した頑健な標準誤差で MDE を出す
    lo, hi = np.nanpercentile(bs, [2.5, 97.5])
    r = dict(model=name, n=len(df), groups_eff=int(df[keep][fe].nunique()) if fe else df.repo.nunique(), slope=est, lo=lo, hi=hi, se=se,
             x_per_month=10 ** est, x_6mo=10 ** (6 * est), mde_x_6mo=10 ** (6 * 2.8 * se))
    res.append(r)
    print(f"{name:55s} n={r['n']:5d} 効く群={r['groups_eff']:4d}  傾き {est:+.3f} [{lo:+.3f}, {hi:+.3f}] log10分/月"
          f" → 6 か月で ×{r['x_6mo']:.2f}、MDE(80%)6 か月 ×{r['mde_x_6mo']:.2f}")


print(f"\n== 5. 傾き(log10 分 / 月)。[ ] は {B} 回の bootstrap 95%(seed {SEED})。主: 窓 {CAP_D} 日が観察でき、{CAP_D} 日以内に merge ==")
main = pr[pr.window_ok & (pr.ttm_min <= CAP_D * 1440)]
allm = pr
CTRL = ("merger", "weekend", "hour4", "size3", "same_cmd_merge")
run("全体(プール)", main, None)
run("リポジトリの中(repo FE)", main, "repo")
run("リポジトリの中 + 統制(merge した側・週末・時刻・大きさ・同じコマンド)", main, "repo", CTRL)
run("人の中(person FE、人を単位に再標本)", main, "person", cluster="person")
run("リポジトリの中・人が merge", main[main.merger == "human"], "repo")
run("リポジトリの中・エージェントが merge", main[main.merger == "agent"], "repo")
run("リポジトリの中・同じコマンドでの merge を除く", main[~main.same_cmd_merge], "repo")
run("リポジトリの中・チーム(2 人以上)", main[main.team], "repo")
run("リポジトリの中・1 人", main[~main.team], "repo")
run("(参考)窓をそろえない全 PR・プール", allm, None)
run("(参考)窓をそろえない全 PR・リポジトリの中", allm, "repo")


# セッション中に merge された割合の傾き(線形確率、/月)
def slope_p(df, fe):
    d = df.assign(ly=df.in_session.astype(float))
    return slope(d, fe)


for name, fe in (("セッション中の割合・プール", None), ("セッション中の割合・リポジトリの中", "repo")):
    d = main.reset_index(drop=True)
    est = slope_p(d, fe)
    bs = boot(d, (lambda x: slope_p(x, "_cl")) if fe else (lambda x: slope_p(x, None)), "repo")
    lo, hi = np.nanpercentile(bs, [2.5, 97.5])
    res.append(dict(model=name, n=len(d), slope=est, lo=lo, hi=hi, se=np.nanstd(bs)))
    print(f"{name:55s} 傾き {est * 100:+.1f} [{lo * 100:+.1f}, {hi * 100:+.1f}] pt/月(MDE 6 か月 ±{6 * 2.8 * np.nanstd(bs) * 100:.0f}pt)")
pd.DataFrame(res).to_csv(f"{OUT}_trend.csv", index=False)


# リポジトリの偏り と リポジトリの中の前半・後半(頑健な比べ方)
top = main.repo.value_counts()
print(f"\nPR の多いリポジトリ: {top.head(5).to_dict()}(上位 1 つで {top.iloc[0] / len(main):.0%})")
print("リポジトリ 1 票の月ごとの中央値(各リポジトリの月の中央値の中央値、分):")
rm = main.groupby(["month", "repo"]).ttm_min.median().groupby("month").agg(["size", "median"])
print(rm.round(1).T.to_string())
rm.to_csv(f"{OUT}_repo_vote_by_month.csv")
half = []
for r_, g in main.groupby("repo", sort=True):
    g = g.sort_values("created_at", kind="mergesort")
    if len(g) < 6:
        continue
    k = len(g) // 2
    a, b = g.iloc[:k], g.iloc[k:]
    if (b.mi.median() - a.mi.median()) < 0.5:  # 前半と後半が半月も離れていないリポジトリは時期の比べにならない
        continue
    for who in ("all", "human", "agent"):
        aa, bb = (a, b) if who == "all" else (a[a.merger == who], b[b.merger == who])
        if len(aa) >= 3 and len(bb) >= 3:
            half.append(dict(repo=r_, who=who, n1=len(aa), n2=len(bb), gap_mo=bb.mi.median() - aa.mi.median(),
                             med1=aa.ttm_min.median(), med2=bb.ttm_min.median(), dlog=np.log10(bb.ttm_min.median()) - np.log10(aa.ttm_min.median()),
                             in1=aa.in_session.mean(), in2=bb.in_session.mean()))
half = pd.DataFrame(half)
half.to_csv(f"{OUT}_repo_halves.csv", index=False)
print("\nリポジトリの中の前半 → 後半(PR 6 本以上、前半・後半の中央の時期が半月以上離れる。各半分 3 本以上。リポジトリ 1 票):")
rng = np.random.default_rng(SEED)
for who, h in half.groupby("who", sort=True):
    bs = [np.median(h.dlog.values[rng.choice(len(h), len(h))]) for _ in range(B)]
    lo, hi = np.percentile(bs, [2.5, 97.5])
    print(f"  {who:5s} リポジトリ {len(h):2d}: 後半が長い {int((h.dlog > 0).sum())}・短い {int((h.dlog < 0).sum())}、"
          f"log10 比の中央値 {np.median(h.dlog):+.2f} [{lo:+.2f}, {hi:+.2f}](×{10 ** np.median(h.dlog):.2f})、"
          f"セッション中の割合 {h.in1.mean():.0%} → {h.in2.mean():.0%}、時期の差 中央 {h.gap_mo.median():.1f} か月")
print(half.round(2).to_string())
# ---------- 6. ほかの説明: 曜日・時刻・1 人/チーム・CI・大きさ ----------
print("\n== 6. 群ごと(主の PR)==")
alt = []
for col in ("weekend", "hour4", "team", "ci_repo", "size3", "merger", "same_cmd_merge"):
    t = main.groupby(col).apply(summ, include_groups=False)[["n", "med", "q75", "le1h", "le1d", "in_sess"]]
    t.insert(0, "var", col)
    alt.append(t)
alt = pd.concat(alt)
print(alt.round(3).to_string())
alt.to_csv(f"{OUT}_groups.csv")
# 構成の変化だけで説明できるか: 群ごとの log 平均を固定し、月ごとの構成で重みづけた予測
print("\n構成だけの予測(群 = merge した側 × チーム × 同じコマンド、群の log 平均を全期間で固定)と実際の log 平均(10^ で分):")
cell = ["merger", "team", "same_cmd_merge"]
mu = main.groupby(cell).ly.mean().rename("mu")
pm = main.join(mu, on=cell).groupby("month").agg(actual=("ly", "mean"), composition=("mu", "mean"), n=("ly", "size"))
print((10 ** pm[["actual", "composition"]]).round(1).join(pm.n).to_string())
pm.to_csv(f"{OUT}_composition.csv")

# ---------- 7. 結び付けの確かめ(読む用 15 件)----------
# 2026-12-08 に 15 件を読んだ判定(URL が作った PR で、squash の 1 行目がその PR の題名かそれを直したもの = ok)
JUDGE = {("prairielearn/prairielearn", 14131): "ok", ("obsessiondb/rudel", 32): "ok", ("moltis-org/moltis", 387): "ok",
         ("fdelbrayelle/ai-watchtower", 2): "ok", ("fsm1/cipher-box", 449): "ok", ("theurgicduke771/dataq", 118): "ok",
         ("theurgicduke771/dataq", 825): "ok(題名の列は同じコマンドの gh issue create のもの。URL は pull/825 で正しい)",
         ("fsm1/cipher-box", 1114): "ok(題名はファイル経由)", ("theurgicduke771/dataq", 1352): "ok", ("theurgicduke771/dataq", 1354): "ok",
         ("theurgicduke771/dataq", 1370): "ok(結果に /pull/new/ の行もあるが除いた)", ("theurgicduke771/dataq", 1501): "ok",
         ("theurgicduke771/dataq", 1712): "ok", ("peter-trost/emotely", 26): "ok(merge 時に題名を直した)",
         ("theurgicduke771/dataq", 1771): "ok(merge 時に題名を直した)"}
smp = pr.sample(15, random_state=0).sort_values(["created_at"])
smp["judge"] = [JUDGE.get((a, b), "") for a, b in zip(smp.repo, smp.n)]
smp = smp[["repo", "n", "c_session", "created_at", "merged_at", "ttm_min", "merger", "title", "subj", "cmd", "res", "judge"]]
smp.to_csv(AUDIT, index=False)
print(f"確かめ 15 件: ok {int(smp.judge.str.startswith('ok').sum())}/15")
pr.drop(columns=["cmd", "res"]).to_csv(f"{OUT}_prs.csv", index=False)
print(f"\n出力: {OUT}_*.csv、{AUDIT}")

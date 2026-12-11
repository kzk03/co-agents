"""確認画面の出うるモードで commit させると、後の負債が少ないか(runaway_outcomes.py の M4 の差の確かめ)。

問い
  runaway_outcomes.py (4) で、両方のモード(確認画面が出うる default・acceptEdits と、出ない auto・bypassPermissions・dontAsk)を
  使った 44 人に限ると、エージェントの commit が 14 日以内にバグ修正・取り消しを受けた率(debt_strict)が
  画面 37‰(9/244)対 auto 系 197‰(71/361)、差 −144 [−268, −10] と出た。この差が、単位・人・リポジトリ・時期・作業の大きさ・
  自走の長さ・修正の機会・モードの決め方・気づきの偏りをそろえても残るかを見る。

何をしたか
  0. 元の数字の再現: runaway_outcomes.py と同じ手順(重い 8 行為、screen_infer、モード群、両方のモード群の重い行為がある人、
     通った git_commit の呼び出しを ±10 分で同じセッションのコミットに結び、debt_churn の sha ごとの bool_or(debt_strict))。
     ※ 元の数は「呼び出し単位」(1 呼び出し = 1 sha、sha の中のどれかのファイルが負債なら負債)。
     リポジトリ・人ごとの寄与(負債の件数の多い順)を出す。
  1. 単位: 呼び出し(元)/ commit(sha。結びつく呼び出しのモードが割れる sha は除く)/ セッション(セッションの commit の負債率を
     1 票に。セッション×モード群で 1 行)/ 書き込み(debt_churn の 1 行、全書き手と agent_only)。
  2. そろえた比べ(どれも commit 単位): 層の中の差の重み付き平均(層の重み n1*n0/(n1+n0)、両群がある層だけ)。
     層 = なし / 人 / 人×リポジトリ / 暦の月 / 人×月。1 人 1 票 = 両方のモードの commit がある人ごとの差の単純平均。
     負債の多いリポジトリの上位 1・3・5 を除いた版(素・人の中)。
  3. 別の説明: (a) 作業の大きさ = commit の追加行(3 分位)× 変更ファイル数(1 / 2〜3 / 4+)の層(と人×大きさ)、
     debt_churn の書き込み数(sha の中のファイル数、bool_or の機会)の層。
     (b) 自走の長さ = depth_n(同じ発話の後の何回目の呼び出しか: 1-5 / 6-30 / 31+)、セッションの中の位置(呼び出し順 / 全数 の 3 分位)。
     (c) 修正の機会 = sha の書き込みの n_later_other の最大(14 日以内に同じファイルに触れた別セッションのコミット数: 0 / 1-2 / 3-9 / 10+)の層、
         と n_later_other > 0 の commit だけ。
     (d) モードの決め方 = セッションの最頻モード(plan・空を除く全呼び出し)/ モードが 1 つだけのセッションの commit だけ。
     (e) 気づき = 負債の commit のうち、印が人の発話(bug_prompt・revert_prompt)によるものの割合、修正 commit の同じファイルの書き手
         (file_attr.parquet)が human_only・mixed の割合。印を件名だけ(bug_msg・revert_msg)/ 人の発話だけ に分けた負債率。
  4. 印を広げる: debt_any(書き直しを含む)、churn。
  区間: 人を単位の bootstrap 2000 回(numpy default_rng(0)、比べごとに順に引く)。差は 画面 − auto 系(‰)。

使ったデータ
  data/derived/tool_calls_cond.parquet(session_id, user_id, turn_number, timestamp, action, outcome, perm_mode, depth_n)、
  data/derived/screen_infer.parquet、data/derived/debt_churn.parquet、data/derived/file_attr.parquet、
  data/swe-chat/sessions.parquet(checkpoint_ids)、commits.parquet(commit_sha, commit_date, total_additions, files_changed_count)

出力
  data/derived/screen_commit_debt.csv        比べごとの件数・率・差・区間(列: 節, 版, 単位, 印, 層, n/k/率 × 2 群, 差, lo, hi, 層数, 人)
  data/derived/screen_commit_debt_repos.csv  リポジトリ × 人 ごとの commit 数・負債数(元の 44 人、呼び出し単位)
  data/derived/screen_commit_debt_notice.csv 負債の commit の気づきの内訳(モード群別)

再現手順
  前提: pipeline(tool_calls → conditions)、analyses/settings/screen_infer.py、analyses/understanding/debt_churn.py、file_attr.parquet
  実行: docker compose run --rm -T app python analyses/outcome/screen_commit_debt.py(1 分ほど)
  乱数: numpy default_rng(0)。並べ替えは session_id・turn_number・tool_call_id・sha の決まった列で行ってから first/mode を取る。

結果(2026-12-04 実行。率・差は ‰、[ ] は人を単位の 95% 区間、差は 画面 − auto 系。debt_strict)
  0. 再現: 9/244(37)対 71/361(197)を再現(呼び出し単位、負債の commit に結びつく人は 32。元の −144 は bootstrap の平均、
     まとめた率の差は −160 [−272, −12])。両方のモードで結びつく commit がある人は 9 人だけ。
     偏り: auto 系の負債 71 のうち raman325/lock_code_manager 40(auto 系だけ、96 呼び出し)、entireio/entire-graph 17(auto 系だけ)、
     上位 3 リポジトリで 60/71、上位 5 で 66/71。この 2 リポジトリは件名を "fix: …" で書く習慣があり、モードに関係なく全 sha の負債率が
     394‰・321‰(リポジトリの地の率が高い)。
  1. 単位: commit 単位 8/223 対 49/297、−129 [−251, −10]。セッション単位 −101 [−203, −14] → 人の中 −55 [−78, +19]。
     書き込み単位(全書き手)−67 [−105, −10] → 人の中 −12 [−27, +3]、agent_only の書き込み −27 [−48, +11]。
  2. そろえた比べ(commit): 人の中 −20 [−52, +44](9 人・244 commit)、人×リポジトリの中 −16 [−46, +58]、1 人 1 票 −19 [−62, +24]、
     月の中 −51 [−92, +11]、人×月 −48 [−89, 0]。上位 1 リポジトリを除く −44 [−82, +3]、上位 3 を除く −11 [−52, +48]、
     上位 5 を除く +9 [−27, +70](画面 37 対 auto 28‰)。
  3. 別の説明: (a) 大きさ(追加行・ファイル数)は両群でほぼ同じ(中央 95 対 99 行、3 ファイル)、大きさの層 −121 [−219, −9]、人×大きさ −6 [−79, +90]。
     (b) auto 系は自走が長い(depth 31+ が 38% 対 20%、depth の中央 21 対 9)。depth の層 −112 [−216, +8]、人×depth −13 [−55, +34]。
     (c) 後続の別セッションのコミット 10+ の commit が auto 系 26% 対 画面 11%。機会の層 −97 [−174, +4]、人×機会 +10 [−29, +72]。
     (d) セッションの最頻モードで決めても同じ(−126 → 人の中 −20)。モードが 1 つのセッションだけ −179 → 人の中 +16 [−71, +89]。
         最頻モードで両方の commit がある人だけ(262 commit)では素でも −16 [−64, +38]。
     (e) 負債の印はほぼすべて件名(bug_msg・revert_msg)由来(auto 系 49/49、画面 7/8)。人の発話の印は 画面 2・auto 0。
         修正 commit の同じファイルに人の手(human_only・mixed)があるのは auto 系 45/49、画面 5/8。auto 系の負債は人が気づかずに
         見えないのではなく、件名に "fix" を付けるリポジトリで多く数えられている。
  4. 印を広げる: debt_any 素 −143 [−293, +21] → 人の中 −2 [−108, +188]、churn 素 −45 [−125, +52] → 人の中 −4 [−150, +140]。
  まとめ: 元の差は、件名に "fix:" を多く使い auto 系だけで commit した 2 リポジトリ(1 人ずつ)が作っている。人の中・人×リポジトリの中・
     上位リポジトリを除く・どの印でも区間が 0 をまたぎ、点推定も 0 近くに縮む。両方のモードで commit が結びつく人は 9 人で、
     人の中の比べには件数が足りない(差が無いとも言えない)。確認画面のモードと後の負債の差は、このデータからは示せない。
"""
import duckdb
import numpy as np
import pandas as pd

B, SEED = 2000, 0
rng = np.random.default_rng(SEED)
pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 500)
pd.set_option("display.max_columns", 40)
HEAVY = ["git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "deploy", "publish", "delete", "pkg_install"]
AUTO = {"auto", "bypassPermissions", "dontAsk"}
SCR = {"default", "acceptEdits"}
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

# ---------------- 0. 元の数字の再現 ----------------
allc = con.sql("""select session_id, user_id, turn_number t, timestamp ts, action, outcome, perm_mode, tool_call_id, depth_n
                  from 'data/derived/tool_calls_cond.parquet' where not coalesce(is_entireio, false)""").df()
allc = allc.drop_duplicates("tool_call_id").sort_values(["session_id", "t", "tool_call_id"]).reset_index(drop=True)
allc["pos"] = allc.groupby("session_id").cumcount()
allc["nses"] = allc.groupby("session_id").t.transform("size")
si = con.sql("select session_id, turn_number t, screen_expected from 'data/derived/screen_infer.parquet'").df()
si = si.sort_values(["session_id", "t"]).drop_duplicates(["session_id", "t"])
h = allc[allc.action.isin(HEAVY)].merge(si, on=["session_id", "t"], how="left")
h["g"] = np.where(h.perm_mode.isin(AUTO), "auto系",
                  np.where(h.perm_mode.isin(SCR) & (h.screen_expected == True), "画面", None))  # noqa: E712
h = h[h.g.notna()]
both = h.groupby("user_id").g.nunique()
BOTH = set(both[both == 2].index)
print(f"両方のモード群の重い行為がある人 {len(BOTH)}")

# セッションの最頻モード(plan・空を除く)
sm = allc[allc.perm_mode.isin(AUTO | SCR)].copy()
sm["mg"] = np.where(sm.perm_mode.isin(AUTO), "auto系", "画面")
smc = sm.groupby(["session_id", "mg"]).size().unstack(fill_value=0)
ses_mode = pd.DataFrame({"ses_mode": np.where(smc.get("auto系", 0) >= smc.get("画面", 0), "auto系", "画面"),
                         "ses_pure": (smc > 0).sum(axis=1) == 1}, index=smc.index)
ses_mode.loc[smc.get("auto系", 0) == smc.get("画面", 0), "ses_mode"] = None  # 同数は決めない

cmt = h[(h.action == "git_commit") & (h.outcome == "ok")].copy()
cps = con.sql("""select session_id, unnest(cast(json(checkpoint_ids) as varchar[])) checkpoint_pk
                 from 'data/swe-chat/sessions.parquet' where checkpoint_ids is not null""").df()
cm = con.sql("""select checkpoint_pk, commit_sha, min(commit_date) commit_date from 'data/swe-chat/commits.parquet'
                where status = 'ok' group by 1, 2""").df()
lk = cmt[["tool_call_id", "session_id", "ts"]].merge(cps, on="session_id").merge(cm, on="checkpoint_pk")
lk["gap"] = (lk.commit_date - lk.ts).abs()
lk = lk[lk.gap <= pd.Timedelta(minutes=10)].sort_values(["gap", "tool_call_id", "commit_sha"]).drop_duplicates("tool_call_id")

D = con.sql("select * from 'data/derived/debt_churn.parquet'").df()
D["msg_only"] = D.bug_msg | D.revert_msg
D["prompt_sig"] = D.bug_prompt | D.revert_prompt
MARKS = ["debt_strict", "debt_any", "churn", "msg_only", "prompt_sig"]
dsha = D.groupby("sha").agg(repo=("repo_id", "first"), nW=("path", "size"), n_later=("n_later_other", "max"),
                            nW_agent=("attr", lambda s: (s == "agent_only").sum()),
                            **{m: (m, "max") for m in MARKS})
meta = con.sql("""select commit_sha sha, min(commit_date) cdate, max(total_additions) adds, max(files_changed_count) nfiles
                  from 'data/swe-chat/commits.parquet' where status = 'ok' group by 1""").df()
K = (cmt.merge(lk[["tool_call_id", "commit_sha"]], on="tool_call_id").rename(columns={"commit_sha": "sha"})
     .merge(dsha, left_on="sha", right_index=True).merge(meta, on="sha", how="left")
     .merge(ses_mode, left_on="session_id", right_index=True, how="left"))
for m in MARKS:
    K[m] = K[m].astype(float)
K = K.sort_values(["session_id", "t", "tool_call_id"]).reset_index(drop=True)
K["month"] = pd.to_datetime(K.ts, utc=True).dt.strftime("%Y-%m")
K["ur"] = K.user_id + "|" + K.repo
K["um"] = K.user_id + "|" + K.month
K0 = K[K.user_id.isin(BOTH)].copy()
r = K0.groupby("g").debt_strict.agg(["sum", "size"])
print("== 0. 再現(呼び出し単位、両方のモードの人):", {g: f"{int(x['sum'])}/{int(x['size'])} = {1000 * x['sum'] / x['size']:.0f}‰"
                                                    for g, x in r.iterrows()}, f"人 {K0.user_id.nunique()}")

# ---------------- 比べの道具 ----------------
OUT = []


def cmp(df, y, stratum, sec, ver, unit, equal=False, cluster="user_id"):
    """df(1 行 = 単位、列 g・y・stratum・cluster)で 画面 − auto系 の層の中の差(‰)と人を単位の bootstrap 区間。"""
    d = df[df[y].notna() & df[stratum].notna()].copy()
    if stratum == cluster:
        d["_s"] = d[stratum]
        stratum_c = "_s"
    else:
        stratum_c = stratum
    if d.empty:
        return
    a = d.groupby([cluster, stratum_c, "g"])[y].agg(["size", "sum"]).reset_index()
    ci = pd.factorize(a[cluster], sort=True)[0]
    si_ = pd.factorize(a[stratum_c], sort=True)[0]
    gi = (a.g == "画面").to_numpy()
    nC, nS = ci.max() + 1, si_.max() + 1
    n, s = a["size"].to_numpy(float), a["sum"].to_numpy(float)
    # 1 人 1 票のとき、層(=人)の重みは引かれた回数
    s_cl = np.zeros(nS, int)
    s_cl[si_] = ci

    def est(wc):
        w = wc[ci]
        n1 = np.bincount(si_[gi], (n * w)[gi], nS); s1 = np.bincount(si_[gi], (s * w)[gi], nS)
        n0 = np.bincount(si_[~gi], (n * w)[~gi], nS); s0 = np.bincount(si_[~gi], (s * w)[~gi], nS)
        ok = (n1 > 0) & (n0 > 0)
        if not ok.any():
            return np.nan, 0
        dd = s1[ok] / n1[ok] - s0[ok] / n0[ok]
        ww = wc[s_cl][ok] if equal else n1[ok] * n0[ok] / (n1[ok] + n0[ok])
        return 1000 * float((dd * ww).sum() / ww.sum()), int(ok.sum())

    pt, ns = est(np.ones(nC))
    bs = np.array([est(rng.multinomial(nC, np.ones(nC) / nC).astype(float))[0] for _ in range(B)])
    bs = bs[~np.isnan(bs)]
    row = dict(節=sec, 版=ver, 単位=unit, 印=y, 層=stratum + ("(1人1票)" if equal else ""))
    for gname, gg in [("画面", gi), ("auto", ~gi)]:
        row[f"n_{gname}"] = int(n[gg].sum()); row[f"k_{gname}"] = int(s[gg].sum())
        row[f"率_{gname}"] = round(1000 * s[gg].sum() / n[gg].sum(), 1) if n[gg].sum() else np.nan
    row.update(差=round(pt, 1), lo=round(np.percentile(bs, 2.5), 1) if len(bs) else np.nan,
               hi=round(np.percentile(bs, 97.5), 1) if len(bs) else np.nan, 層数=ns, 人=int(nC))
    # 両群がある層に入る件数
    used = a.groupby(stratum_c).g.transform("nunique") == 2
    row["層の中のn"] = int(a.loc[used, "size"].sum())
    OUT.append(row)
    print(f"  [{sec}] {ver:<28} {unit:<6} {y:<11} 層={row['層']:<14} 画面 {row['k_画面']}/{row['n_画面']} ({row['率_画面']}) "
          f"auto {row['k_auto']}/{row['n_auto']} ({row['率_auto']})  差 {row['差']} [{row['lo']}, {row['hi']}] 層 {ns}・層の中 {row['層の中のn']}")


K0["all"] = "all"
print("\n== 0. 元の単位(呼び出し)")
cmp(K0, "debt_strict", "all", "0再現", "元(両方の人)", "呼び出し")
cmp(K.assign(all="all"), "debt_strict", "all", "0再現", "全員", "呼び出し")

# リポジトリ・人の寄与
rp = K0.groupby(["repo", "user_id", "g"]).debt_strict.agg(["size", "sum"]).unstack("g", fill_value=0)
rp.columns = [f"{b}_{a}" for a, b in rp.columns]
rp = rp.reset_index().sort_values(["auto系_sum", "画面_sum", "repo"], ascending=[False, False, True])
rp.to_csv("data/derived/screen_commit_debt_repos.csv", index=False)
print("\n== 0. リポジトリ × 人 の寄与(負債の多い順、上位 12)")
print(rp.head(12).to_string(index=False))
tot = rp[["auto系_sum", "画面_sum"]].sum()
for k in (1, 3, 5):
    print(f"  上位 {k} リポジトリ(auto 系の負債数順)の負債: auto 系 {int(rp.groupby('repo').auto系_sum.sum().nlargest(k).sum())}/{int(tot.auto系_sum)}")
print("  人ごとの auto 系の負債数(上位 5):", K0[K0.g == "auto系"].groupby("user_id").debt_strict.sum().nlargest(5).astype(int).tolist())
# 負債の多いリポジトリの、モードに結びつかない commit も含めた sha 単位の負債率(リポジトリの地の率)と、修正 commit の件名の例
base = D.groupby(["repo_id", "sha"]).debt_strict.max().groupby("repo_id").agg(["size", "mean"])
for rr in rp.groupby("repo").auto系_sum.sum().nlargest(3).index:
    b = base.loc[rr]
    fx = D[(D.repo_id == rr) & D.debt_strict].bug_msg_sha.dropna()
    fm = con.sql(f"""select distinct split_part(commit_message, chr(10), 1) m from 'data/swe-chat/commits.parquet'
                     where commit_sha in ({','.join("'" + x + "'" for x in sorted(set(fx))[:200]) or "''"}) order by 1 limit 4""").df().m.tolist()
    print(f"  {rr}: リポジトリの全 sha {int(b['size'])} の負債率 {1000 * b['mean']:.0f}‰、修正 commit {fx.nunique()} 本、件名の例 {fm}")

# ---------------- 1. 単位をそろえる ----------------
# commit 単位: sha ごと。結びつく呼び出しのモード群が割れる sha は除く
gsha = K.groupby("sha").g.nunique()
print(f"\n== 1. 単位: sha {K.sha.nunique()}(モード群が割れる sha {int((gsha > 1).sum())} を除く)")
C = (K[K.sha.isin(gsha[gsha == 1].index)].sort_values(["sha", "session_id", "t", "tool_call_id"])
     .drop_duplicates("sha").reset_index(drop=True))
C["all"] = "all"
C0 = C[C.user_id.isin(BOTH)].copy()
cmp(C0, "debt_strict", "all", "1単位", "両方の人", "commit")
# セッション単位
S0 = C0.groupby(["session_id", "g"]).agg(user_id=("user_id", "first"), debt_strict=("debt_strict", "mean"),
                                         debt_any=("debt_any", "mean"), churn=("churn", "mean")).reset_index()
S0["all"] = "all"
cmp(S0, "debt_strict", "all", "1単位", "両方の人", "セッション")
cmp(S0, "debt_strict", "user_id", "1単位", "両方の人", "セッション")
# 書き込み単位
W0 = D.merge(C0[["sha", "g", "user_id"]], on="sha")
for m in MARKS:
    W0[m] = W0[m].astype(float)
W0["all"] = "all"
cmp(W0, "debt_strict", "all", "1単位", "両方の人・全書き手", "書き込み")
cmp(W0[W0.attr == "agent_only"], "debt_strict", "all", "1単位", "両方の人・agent_only", "書き込み")
cmp(W0, "debt_strict", "user_id", "1単位", "両方の人・全書き手", "書き込み")

# ---------------- 2. そろえた比べ(commit 単位) ----------------
print("\n== 2. そろえた比べ(commit 単位、両方の人)")
for st in ["all", "user_id", "ur", "month", "um"]:
    cmp(C0, "debt_strict", st, "2そろえ", "両方の人", "commit")
cmp(C0, "debt_strict", "user_id", "2そろえ", "両方の人", "commit", equal=True)
cmp(C, "debt_strict", "user_id", "2そろえ", "全員(人の中)", "commit")
cmp(C, "debt_strict", "ur", "2そろえ", "全員(人×リポジトリの中)", "commit")
top = C0[C0.g == "auto系"].groupby("repo").debt_strict.sum().sort_values(ascending=False, kind="stable")
print("  負債の多いリポジトリ(auto 系):", top.head(5).astype(int).to_dict())
for k in (1, 3, 5):
    x = C0[~C0.repo.isin(top.index[:k])]
    cmp(x, "debt_strict", "all", "2そろえ", f"上位{k}リポジトリを除く", "commit")
    cmp(x, "debt_strict", "user_id", "2そろえ", f"上位{k}リポジトリを除く", "commit")

# ---------------- 3. 別の説明 ----------------
print("\n== 3a. 作業の大きさ")
C0["adds_b"] = pd.qcut(C0.adds.rank(method="first"), 3, labels=["小", "中", "大"]).astype(str)
C0["files_b"] = pd.cut(C0.nfiles, [0, 1, 3, np.inf], labels=["1", "2-3", "4+"]).astype(str)
C0["size_b"] = C0.adds_b + "|" + C0.files_b
C0["nW_b"] = pd.cut(C0.nW, [0, 1, 3, 10, np.inf], labels=["1", "2-3", "4-10", "11+"]).astype(str)
C0["u_size"] = C0.user_id + "|" + C0.size_b
C0["u_nW"] = C0.user_id + "|" + C0.nW_b
print(C0.groupby("g").agg(adds中央=("adds", "median"), files中央=("nfiles", "median"), nW中央=("nW", "median"),
                         nW平均=("nW", "mean"), n_later中央=("n_later", "median"), depth中央=("depth_n", "median")).to_string())
for st in ["size_b", "nW_b", "u_size", "u_nW"]:
    cmp(C0, "debt_strict", st, "3a大きさ", "両方の人", "commit")
cmp(W0, "debt_strict", "all", "3a大きさ", "書き込み単位(ファイル数の効きを除く)", "書き込み")

print("\n== 3b. 自走の長さ・セッションの中の位置")
C0["depth_b"] = pd.cut(C0.depth_n, [0, 5, 30, np.inf], labels=["1-5", "6-30", "31+"]).astype(str)
C0["pos_b"] = pd.cut(C0.pos / C0.nses, [-0.01, 1 / 3, 2 / 3, 1.01], labels=["前", "中", "後"]).astype(str)
C0["u_depth"] = C0.user_id + "|" + C0.depth_b
C0["dp"] = C0.depth_b + "|" + C0.pos_b
print(pd.crosstab(C0.g, C0.depth_b, normalize="index").round(2).to_string())
print(pd.crosstab(C0.g, C0.pos_b, normalize="index").round(2).to_string())
for st in ["depth_b", "pos_b", "dp", "u_depth"]:
    cmp(C0, "debt_strict", st, "3b自走", "両方の人", "commit")

print("\n== 3c. 修正の機会(14 日以内に同じファイルに触れた別セッションのコミット数)")
C0["later_b"] = pd.cut(C0.n_later, [-1, 0, 2, 9, np.inf], labels=["0", "1-2", "3-9", "10+"]).astype(str)
C0["u_later"] = C0.user_id + "|" + C0.later_b
print(pd.crosstab(C0.g, C0.later_b, normalize="index").round(2).to_string())
for st in ["later_b", "u_later"]:
    cmp(C0, "debt_strict", st, "3c機会", "両方の人", "commit")
cmp(C0[C0.n_later > 0], "debt_strict", "all", "3c機会", "後続ありの commit だけ", "commit")
cmp(C0[C0.n_later > 0], "debt_strict", "user_id", "3c機会", "後続ありの commit だけ", "commit")

print("\n== 3d. モードの決め方")
Cs = C0.copy()
Cs["g"] = Cs.ses_mode
Cs = Cs[Cs.g.notna()]
cmp(Cs, "debt_strict", "all", "3dモード", "セッションの最頻モード", "commit")
cmp(Cs, "debt_strict", "user_id", "3dモード", "セッションの最頻モード", "commit")
Cp = C0[C0.ses_pure == True]  # noqa: E712
cmp(Cp, "debt_strict", "all", "3dモード", "モードが1つのセッションだけ", "commit")
cmp(Cp, "debt_strict", "user_id", "3dモード", "モードが1つのセッションだけ", "commit")
Ca = C.copy(); Ca["g"] = Ca.ses_mode; Ca = Ca[Ca.g.notna()]
bs2 = Ca.groupby("user_id").g.nunique()
Ca2 = Ca[Ca.user_id.isin(bs2[bs2 == 2].index)]
cmp(Ca2, "debt_strict", "all", "3dモード", "最頻モードで両方のcommitがある人", "commit")

print("\n== 3e. 気づき")
cmp(C0, "msg_only", "all", "3e気づき", "件名だけの印", "commit")
cmp(C0, "msg_only", "user_id", "3e気づき", "件名だけの印", "commit")
cmp(C0, "prompt_sig", "all", "3e気づき", "人の発話の印", "commit")
cmp(C0, "prompt_sig", "user_id", "3e気づき", "人の発話の印", "commit")
# 修正 commit の書き手
fa = con.sql("select commit_sha, path, attr fattr from 'data/derived/file_attr.parquet'").df().drop_duplicates(["commit_sha", "path"])
Wd = W0[W0.debt_strict == 1].copy()
Wd["fix_sha"] = Wd.revert_msg_sha.fillna(Wd.revert_prompt_sha).fillna(Wd.bug_msg_sha).fillna(Wd.bug_prompt_sha)
Wd = Wd.merge(fa, left_on=["fix_sha", "path"], right_on=["commit_sha", "path"], how="left")
Wd["fix_human"] = Wd.fattr.isin(["human_only", "mixed"])
nt = Wd.groupby("sha").agg(g=("g", "first"), user_id=("user_id", "first"), repo=("repo_id", "first"),
                           fix_human=("fix_human", "max"), prompt_sig=("prompt_sig", "max"), fattr_known=("fattr", lambda s: s.notna().any()))
nt["fix_human"] = nt.fix_human.astype(float)
nt.loc[~nt.fattr_known, "fix_human"] = np.nan
nt["prompt_sig"] = nt.prompt_sig.astype(float)
nsum = nt.groupby("g").agg(負債commit=("fix_human", "size"), 修正に人の手=("fix_human", "sum"), 書き手が分かる=("fix_human", "count"),
                           人の発話の印=("prompt_sig", "sum"), リポジトリ=("repo", "nunique"), 人=("user_id", "nunique"))
nsum.to_csv("data/derived/screen_commit_debt_notice.csv")
print(nsum.to_string())

print("\n== 4. 印を広げる")
for m in ["debt_any", "churn"]:
    cmp(C0, m, "all", "4印", "両方の人", "commit")
    cmp(C0, m, "user_id", "4印", "両方の人", "commit")
    cmp(C0, m, "ur", "4印", "両方の人", "commit")
    cmp(C0, m, "user_id", "4印", "両方の人", "commit", equal=True)
    cmp(W0, m, "user_id", "4印", "両方の人・全書き手", "書き込み")
    cmp(C, m, "user_id", "4印", "全員(人の中)", "commit")

pd.DataFrame(OUT).to_csv("data/derived/screen_commit_debt.csv", index=False)
print("\n書き出した: data/derived/screen_commit_debt.csv", len(OUT), "行")

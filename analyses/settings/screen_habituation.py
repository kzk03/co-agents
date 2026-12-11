"""XXX3: 確認画面に人は慣れていくか(警告画面への慣れ: Akhawe & Felt 2013、Anderson ら CHI 2015)を行動で確かめる。

何をしたか:
  1. 確認画面が出たはずの呼び出し = analyses/settings/screen_infer.py の判定 screen_expected(厳しめ)が真の呼び出し
     (権限モードが記録された 2026-04-02〜09-03、default・acceptEdits、entireio 除く、リポジトリの .claude/settings.json の allow に
     当たらない、権限の要る道具)。人(user_id)ごとに時刻順(ts_use, session_id, turn_number で並べる)に、その画面を見た回数の順番
       n_all = 通算の何回目、n_act = 同じ行為(action)の何回目
     を付ける。区間は 1〜5・6〜20・21〜50・51 回以上(重い 8 行為の行為ごとの n は 21 回以上を 1 つに合わせる。件数が少ないため)。
  2. 慣れの印
     (a) 拒否率(outcome = rejected)が n とともに下がるか。
     (b) 画面で通すまでの時間 lat = その呼び出しの tool_result の時刻 − tool_use の記録の時刻(conversations.parquet の timestamp)。
         tool_use の記録の時刻は、その呼び出しを含むアシスタントの発話の記録の時刻と同じ(= 直前の記録の時刻。画面が出る時点)。
         tool_result の時刻は、許可されて実行が終わった時点。したがって lat = 画面で待った時間 + 実行の時間。
         - 1 つの発話に複数の呼び出しがあるとき(response_id が同じ)、2 番目以降は前の呼び出しの画面待ちを含むので時間の分析から除く。
         - lat < 0.5 秒 は人が画面を見て押したとは考えにくいので「自動で通った」(利用者側の設定・フック・読むだけの自動許可など)とし、
           その割合(auto)を別の指標にする。時間(log 秒)は lat ≥ 0.5 秒 で outcome = ok の呼び出しだけで見る(上限 3600 秒で切る)。
           感度: しきい値 1 秒。
     (c) 対照:
         c1 同じ人の確認画面の出ない読み取り(Read, Grep, Glob)の lat(機械の時間。実行が速くなっただけではないか)
         c2 同じ人の発話までの時間(アシスタントの最後の記録 → 次の user_prompt、0.5〜3600 秒、log)。人が全体に速くなっただけではないかを
            見る人の速さの対照。n は、その時点までにその人が見た画面の数(0 回は 1〜5 の区間に入れる)。
         画面の時間の変化 − c2 の変化(差の差)も出す。
  3. 推定:
     raw : 区間ごとのそのままの率・平均(人を単位の bootstrap 区間)
     fe  : y ~ 区間 + 人の固定効果 + 暦の月 + モデル + 行為 の線形回帰(人の中で demean してから解く)。最初の区間(1〜5、合わせたときは 1〜20 など)との差。
     どちらも人を単位の bootstrap(2000 回、seed 0、人の一覧は名前順に並べてから引く)の 95% 区間。
  4. 時間の取り方の確かめ: 確認画面が出たはずの呼び出しを 20 件(lat ≥ 0.5 秒 12・< 0.5 秒 4・拒否 4、tool_call_id で並べてから
     random_state=0)読み、前後の記録と時刻を audit_samples に写し、読んだ判断を JUDGED に書いた。

使ったデータ:
  data/derived/screen_infer.parquet(screen_infer.py の出力。session_id, turn_number, tool_name, action, perm_mode, outcome, screen_expected)
  data/derived/tool_calls_cond.parquet(session_id, turn_number, tool_call_id, user_id, timestamp)
  data/swe-chat/conversations.parquet(turn_type = tool_use の response_id・model・timestamp、tool_result の timestamp、
    user_prompt と直前の記録の timestamp、例を読むための content)
出力:
  data/derived/screen_habituation.csv        指標 × 版(raw/fe) × n の種類 × 区間: 件数・人数・値・95% 区間
  data/derived/screen_habituation_calls.csv  呼び出しの数え(区分ごと)
  data/derived/audit_samples/screen_habituation_2026-12-07.csv  時間の取り方を読んだ 20 件と判断
再現手順:
  前提: analyses/settings/screen_infer.py(その前提は pipeline/tool_calls.py → permission_mode.py → conditions.py、settings_at_session.py)
  実行: リポジトリ直下で docker compose run --rm -T app python analyses/settings/screen_habituation.py(約 1〜2 分)
  乱数: bootstrap は numpy default_rng(0)、例の抽出は tool_call_id で並べてから random_state=0
結果(2026-12-07。値は区間ごと、fe は人・月・モデル・行為の固定効果を入れた最初の区間との差、[ ] は人を単位の bootstrap 95% 区間。時間は log 秒の差で、
     exp(差) − 1 が時間の割合の変化):
  件数: 画面が出たはずの呼び出し 49,980(146 人、拒否 357)、うち重い 8 行為 5,045(114 人、拒否 61)。通算 6 回以上見た人 130、21 回以上 113、51 回以上 91。
    時間を見られる(発話の最初・ok)44,346: 0.5 秒未満(自動で通った)19,296、0.5 秒以上 25,050(うち実行が一瞬の行為 6,344)。拒否までの時間 323。
  時間の取り方の確かめ(28 件): 0.5 秒未満 4/4 は自動で通った、拒否 4/4 は画面で考えた時間そのもの。0.5 秒以上(全行為)12 件は画面待ち 4・
    実行の時間を含む 7・不明 1 → ビルド・テスト・通信の時間が混ざる。実行が一瞬の行為(編集・読むだけ)8 件は画面待ち 4・実行を含む 2・不明 2。
  (a) 拒否率(%): 通算 n  raw 1.28 → 1.49 → 1.15 → 0.64、fe 6-20 +0.33 [−0.86, +1.50]、21-50 +0.02 [−1.13, +0.96]、51+ −0.10 [−1.20, +0.81]。
      行為ごとの n raw 1.44 → 1.18 → 0.90 → 0.39、fe −0.26 [−0.77, +0.23]、−0.47 [−1.05, +0.21]、−0.66 [−1.24, −0.09]。
      重い 8 行為: 行為ごとの n(1-5 / 6-20 / 21+)raw 1.27 → 1.52 → 1.03、fe +0.28 [−0.78, +1.49]、+0.42 [−0.93, +2.08]。
        通算の n(1-20 / 21-50 / 51+)raw 0.00 → 1.34 → 1.24、fe +0.74 [−0.37, +1.92]、+1.15 [+0.34, +1.94](重い行為では下がらない)。
  (b) 通すまでの時間(0.5 秒以上、中央値 5.7 / 7.5 / 6.5 / 6.0 秒): 通算 n fe +0.10 [−0.15, +0.35]、−0.25 [−0.51, +0.01]、−0.07 [−0.31, +0.16]。
      行為ごとの n fe −0.09 [−0.18, +0.01]、−0.14 [−0.27, +0.00]、−0.21 [−0.42, +0.02]。1 秒以上でも通算 −0.03、−0.31 [−0.58, −0.03]、−0.13 [−0.41, +0.11]。
      実行が一瞬の行為: 通算 +0.08 [−0.29, +0.47]、−0.12 [−0.47, +0.25]、+0.06 [−0.25, +0.39]、行為ごと −0.18 [−0.35, +0.01]、−0.10 [−0.28, +0.10]、
        −0.34 [−0.60, −0.05](約 29% 短い)。default の編集だけ(通算)−0.10 [−0.75, +0.53]、−0.59 [−1.19, −0.03]、−0.27 [−0.80, +0.23]。
      重い 8 行為: 行為ごと −0.01 [−0.15, +0.15]、−0.01 [−0.20, +0.20]。拒否までの時間(通算 1-20 / 21-50 / 51+)−0.07 [−1.31, +1.39]、+0.16 [−1.05, +1.65]。
      自動で通った割合(%): raw 45.6 → 42.1 → 39.5 → 43.8、fe +2.0 [−3.0, +7.2]、+0.1 [−5.8, +5.7]、+0.2 [−5.4, +6.3](行為ごとも ±1.2 以内)。
  (c) 対照: 読み取り(Read/Grep/Glob)の時間 fe +0.05 [−0.15, +0.25]、+0.04 [−0.18, +0.24]、+0.13 [−0.09, +0.34](機械の時間は変わらない)。
      人が発話するまでの時間 fe −0.16 [−0.40, +0.05]、−0.15 [−0.37, +0.09]、−0.15 [−0.34, +0.08](人は全体に 14% ほど速くなる向き)。
      差の差(画面の時間 − 発話までの時間、通算 n): 全行為 +0.26 [−0.05, +0.58]、−0.10 [−0.44, +0.23]、+0.08 [−0.23, +0.35]、
        実行が一瞬の行為 +0.25 [−0.15, +0.68]、+0.03 [−0.41, +0.46]、+0.22 [−0.16, +0.59]。
  読み(因果ではない): 画面を見た回数が増えても、人の中では拒否率も通すまでの時間もはっきりとは下がらない。行為ごとの回数では拒否率が
    51 回以上で 0.7 ポイント低く、実行が一瞬の行為の時間が 3 割ほど短いが、通算の回数では見えず、人が発話するまでの時間も同じくらい
    (約 14%)短くなるので、画面に特有の慣れとは言いにくい。重い 8 行為では拒否率は下がらない(通算ではむしろ高い)。
    時間には実行の時間が混ざる(例の読みで 0.5 秒以上の 12 件中 7 件)ので、時間の結果は粗い。
"""

import duckdb
import numpy as np
import pandas as pd

NB, SEED = 2000, 0
HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "deploy", "publish", "delete", "pkg_install")
BINS = [(1, 5, "1-5"), (6, 20, "6-20"), (21, 50, "21-50"), (51, 10 ** 9, "51+")]
BINS_H = [(1, 5, "1-5"), (6, 20, "6-20"), (21, 10 ** 9, "21+")]
BINS_HA = [(1, 20, "1-20"), (21, 50, "21-50"), (51, 10 ** 9, "51+")]  # 重い 8 行為を通算の n で見るとき(1〜5 は 19 件しかない)
AUTO_S = 0.5
INSTANT = ("file_edit", "read_only", "git_read")
AUD = "data/derived/audit_samples/screen_habituation_2026-12-07.csv"
pd.set_option("display.width", 250)

con = duckdb.connect()
con.sql("""create temp table calls as
  select s.session_id, s.turn_number, s.tool_name, s.action, s.perm_mode, s.outcome, s.screen_expected,
         t.tool_call_id, t.user_id, t.timestamp ts_use
  from 'data/derived/screen_infer.parquet' s join 'data/derived/tool_calls_cond.parquet' t using (session_id, turn_number)""")
con.sql("""create temp table cv as
  select session_id, turn_number, turn_type, role, tool_call_id, response_id, model, timestamp, content
  from 'data/swe-chat/conversations.parquet' where session_id in (select distinct session_id from calls)""")
d = con.sql("""
  with tu as (select tool_call_id, any_value(response_id) rid, any_value(model) model from cv where turn_type = 'tool_use' group by 1),
       tr as (select tool_call_id, min(timestamp) ts_res from cv where turn_type = 'tool_result' group by 1),
       rk as (select tool_call_id, row_number() over (partition by rid order by t0, tool_call_id) k
              from (select tool_call_id, any_value(response_id) rid, min(turn_number) t0 from cv
                    where turn_type = 'tool_use' and response_id is not null group by 1))
  select c.*, tu.rid, tu.model, tr.ts_res, coalesce(rk.k, 1) k_in_resp,
         epoch(tr.ts_res) - epoch(c.ts_use) lat
  from calls c left join tu using (tool_call_id) left join tr using (tool_call_id) left join rk using (tool_call_id)""").df()
d = d.sort_values(["user_id", "ts_use", "session_id", "turn_number"]).reset_index(drop=True)
d["rej"] = (d.outcome == "rejected").astype(float)
d["month"] = d.ts_use.dt.strftime("%Y-%m")
vc = d.model.value_counts()
d["model"] = d.model.where(d.model.map(vc).fillna(0) >= 300, "other").fillna("other")
# 画面を見た回数の順番
se = d.screen_expected
d["n_all"] = np.nan
d.loc[se, "n_all"] = d[se].groupby("user_id").cumcount() + 1
d.loc[se, "n_act"] = d[se].groupby(["user_id", "action"]).cumcount() + 1
d["n_prev"] = se.astype(int).groupby(d.user_id).cumsum()  # その時点までに見た画面の数(対照用)
d["lat_ok"] = d.lat.notna() & (d.k_in_resp == 1) & (d.lat >= 0)
print(f"呼び出し {len(d):,}(画面が出たはず {int(se.sum()):,}、人 {d[se].user_id.nunique()}、拒否 {int(d[se].rej.sum())})、"
      f"lat が取れた {d.lat.notna().mean():.1%}、発話の最初の呼び出し {(d.k_in_resp == 1).mean():.1%}")


def binlab(n, bins):
    for lo, hi, lab in bins:
        if lo <= n <= hi:
            return lab
    return None


# ---------------- 対照 c2: 人が発話するまでの時間 ----------------
up = con.sql("""
  with x as (select session_id, turn_number, turn_type, role, timestamp, content,
                    lag(role) over w prole, lag(timestamp) over w pts
             from cv where timestamp is not null and role in ('assistant', 'tool_use', 'tool_result', 'user') window w as (partition by session_id order by turn_number))
  select session_id, turn_number, timestamp ts_use, epoch(timestamp) - epoch(pts) lat
  from x where turn_type = 'user_prompt' and prole = 'assistant' and not starts_with(ltrim(content), '<')""").df()
sess_user = d.drop_duplicates("session_id").set_index("session_id").user_id
up["user_id"] = up.session_id.map(sess_user)
up = up[up.user_id.notna() & (up.lat >= AUTO_S) & (up.lat <= 3600)].copy()
# その時点までの画面の数: 同じ人の画面が出たはずの呼び出しの時刻と突き合わせる
sc = d.loc[se, ["user_id", "ts_use"]].sort_values(["user_id", "ts_use"])
up = up.sort_values(["user_id", "ts_use", "session_id", "turn_number"]).reset_index(drop=True)
up["n_prev"] = 0
for u, g in up.groupby("user_id"):
    t = sc.ts_use[sc.user_id == u].values
    up.loc[g.index, "n_prev"] = np.searchsorted(t, g.ts_use.values, side="right")
mm = d.drop_duplicates("session_id").set_index("session_id")
up["month"] = up.ts_use.dt.strftime("%Y-%m")
sess_model = d.groupby("session_id").model.agg(lambda s: s.mode().iloc[0])
up["model"] = up.session_id.map(sess_model)
up["action"] = "prompt"

# ---------------- 分析の表 ----------------
users = sorted(d[se].user_id.unique())
uidx = {u: i for i, u in enumerate(users)}
rng = np.random.default_rng(SEED)
DRAWS = [rng.integers(0, len(users), len(users)) for _ in range(NB)]
W = np.array([np.bincount(dr, minlength=len(users)) for dr in DRAWS])  # NB × 人 の重み


def prep(df, ycol, ncol, bins, ctrl=("month", "model", "action")):
    """人ごとの (X'X, X'y) と区間ごとの (和, 件数) を作る。X は人の中で demean した 区間 + 統制 のダミー"""
    df = df[df.user_id.isin(uidx)].copy()
    df["bin"] = df[ncol].map(lambda n: binlab(max(int(n), 1), bins))
    labs = [b[2] for b in bins]
    Xb = pd.get_dummies(pd.Categorical(df.bin, categories=labs)).iloc[:, 1:].astype(float)
    Xc = [pd.get_dummies(df[c].astype(str), prefix=c, drop_first=True).astype(float) for c in ctrl if df[c].nunique() > 1]
    X = pd.concat([Xb.reset_index(drop=True)] + [x.reset_index(drop=True) for x in Xc], axis=1).values
    y = df[ycol].values.astype(float)
    ui = df.user_id.map(uidx).values
    # 人の中で demean
    Xd, yd = X.copy(), y.copy()
    for i in np.unique(ui):
        m = ui == i
        Xd[m] -= Xd[m].mean(0)
        yd[m] -= yd[m].mean()
    k = X.shape[1]
    XX = np.zeros((len(users), k, k))
    Xy = np.zeros((len(users), k))
    S = np.zeros((len(users), len(labs)))
    N = np.zeros((len(users), len(labs)))
    bi = pd.Categorical(df.bin, categories=labs).codes
    for i in np.unique(ui):
        m = ui == i
        XX[i] = Xd[m].T @ Xd[m]
        Xy[i] = Xd[m].T @ yd[m]
        np.add.at(S[i], bi[m], y[m])
        np.add.at(N[i], bi[m], 1)
    npers = [(df.bin == l).groupby(df.user_id).any().sum() for l in labs]
    return dict(XX=XX, Xy=Xy, S=S, N=N, labs=labs, nb=len(labs) - 1, npers=npers, n=len(df))


def solve(P, w):
    XX = np.tensordot(w, P["XX"], 1)
    Xy = w @ P["Xy"]
    b = np.linalg.lstsq(XX + 1e-9 * np.eye(len(Xy)), Xy, rcond=None)[0]
    return b[:P["nb"]]


def raw(P, w):
    return (w @ P["S"]) / np.maximum(w @ P["N"], 1)


def estimate(P):
    one = np.ones(len(users))
    fe0, raw0 = solve(P, one), raw(P, one)
    feB = np.array([solve(P, w) for w in W])
    rawB = np.array([raw(P, w) for w in W])
    return fe0, raw0, feB, rawB


rows = []


def run(name, df, ycol, ncol, bins, scale=1.0, ctrl=("month", "model", "action"), keep=None):
    P = prep(df, ycol, ncol, bins, ctrl)
    fe0, raw0, feB, rawB = estimate(P)
    N = P["N"].sum(0)
    for j, lab in enumerate(P["labs"]):
        rows.append(dict(指標=name, n=ncol, 版="raw", 区間=lab, 件数=int(N[j]), 人数=int(P["npers"][j]), 値=raw0[j] * scale,
                         lo=np.nanpercentile(rawB[:, j], 2.5) * scale, hi=np.nanpercentile(rawB[:, j], 97.5) * scale))
        if j > 0:
            rows.append(dict(指標=name, n=ncol, 版="fe(最初の区間との差)", 区間=lab, 件数=int(N[j]), 人数=int(P["npers"][j]),
                             値=fe0[j - 1] * scale, lo=np.percentile(feB[:, j - 1], 2.5) * scale,
                             hi=np.percentile(feB[:, j - 1], 97.5) * scale))
    if keep is not None:
        keep[name + "|" + ncol] = (fe0, feB)
    return P


S_ = d[se].copy()
S_["n_act"] = S_.n_act.astype(int)
S_["n_all"] = S_.n_all.astype(int)
H_ = S_[S_.action.isin(HEAVY)]
G = S_[S_.lat_ok & (S_.outcome == "ok")].copy()
G["auto"] = (G.lat < AUTO_S).astype(float)
G1 = G[G.lat >= AUTO_S].copy()
G1["loglat"] = np.log(G1.lat.clip(upper=3600))
G2 = G[G.lat >= 1.0].copy()
G2["loglat"] = np.log(G2.lat.clip(upper=3600))
GH = G1[G1.action.isin(HEAVY)]
# 実行が一瞬の呼び出し(ファイルの編集・読むだけの Bash・git の読み取り)。lat ≥ 0.5 秒 ならほぼ画面で待った時間(例を読んで決めた)
GI = G1[G1.action.isin(INSTANT)].copy()
# 拒否までの時間(実行が無いので画面で考えた時間そのもの)
RJ = S_[S_.lat_ok & (S_.outcome == "rejected") & (S_.lat > 0)].copy()
RJ["loglat"] = np.log(RJ.lat.clip(lower=AUTO_S, upper=3600))
R =d[d.tool_name.isin(["Read", "Grep", "Glob"]) & ~se & d.lat_ok & (d.outcome == "ok")].copy()
R["loglat"] = np.log(R.lat.clip(lower=1e-3, upper=3600))
up["loglat"] = np.log(up.lat)

keep = {}
run("拒否率(%)", S_, "rej", "n_all", BINS, 100)
run("拒否率(%)", S_, "rej", "n_act", BINS, 100)
run("拒否率・重い8行為(%)", H_, "rej", "n_act", BINS_H, 100)
run("拒否率・重い8行為(%)", H_, "rej", "n_all", BINS_HA, 100)
run("自動で通った割合(%)", G, "auto", "n_all", BINS, 100)
run("自動で通った割合(%)", G, "auto", "n_act", BINS, 100)
run("通すまでの時間 log秒(>=0.5s)", G1, "loglat", "n_all", BINS, keep=keep)
run("通すまでの時間 log秒(>=0.5s)", G1, "loglat", "n_act", BINS)
run("通すまでの時間 log秒(>=1s)", G2, "loglat", "n_all", BINS)
run("通すまでの時間 log秒・実行が一瞬(>=0.5s)", GI, "loglat", "n_all", BINS, keep=keep)
run("通すまでの時間 log秒・実行が一瞬(>=0.5s)", GI, "loglat", "n_act", BINS)
run("通すまでの時間 log秒・default の編集だけ(>=0.5s)", GI[GI.action == "file_edit"], "loglat", "n_all", BINS)
run("拒否までの時間 log秒", RJ, "loglat", "n_all", BINS_HA)
run("通すまでの時間 log秒・重い8行為(>=0.5s)", GH, "loglat", "n_act", BINS_H)
run("通すまでの時間 log秒・重い8行為(>=0.5s)", GH, "loglat", "n_all", BINS_HA)
run("対照c1 読み取りの時間 log秒", R, "loglat", "n_prev", BINS, ctrl=("month", "model", "tool_name"), keep=keep)
run("対照c2 発話までの時間 log秒", up, "loglat", "n_prev", BINS, ctrl=("month", "model"), keep=keep)
# 差の差: 画面の時間の変化 − 発話までの時間の変化(同じ bootstrap の引き)
for an, cn in [(a, c) for a in ["通すまでの時間 log秒(>=0.5s)|n_all", "通すまでの時間 log秒・実行が一瞬(>=0.5s)|n_all"]
               for c in ["対照c2 発話までの時間 log秒|n_prev", "対照c1 読み取りの時間 log秒|n_prev"]]:
    a0, aB = keep[an]
    c0, cB = keep[cn]
    for j, lab in enumerate([b[2] for b in BINS][1:]):
        rows.append(dict(指標="差の差: " + an.split("|")[0] + " − " + cn.split("|")[0], n="n_all/n_prev", 版="fe(最初の区間との差)", 区間=lab,
                         件数=np.nan, 人数=np.nan, 値=a0[j] - c0[j],
                         lo=np.percentile(aB[:, j] - cB[:, j], 2.5), hi=np.percentile(aB[:, j] - cB[:, j], 97.5)))
out = pd.DataFrame(rows)
out.to_csv("data/derived/screen_habituation.csv", index=False)
print(out.to_string(float_format=lambda x: f"{x:.3f}"))

# 呼び出しの数え
cnt = [dict(区分="画面が出たはず", 件数=len(S_), 人数=S_.user_id.nunique(), 拒否=int(S_.rej.sum())),
       dict(区分="画面が出たはず・重い8行為", 件数=len(H_), 人数=H_.user_id.nunique(), 拒否=int(H_.rej.sum())),
       dict(区分="時間を見られる(発話の最初・ok)", 件数=len(G), 人数=G.user_id.nunique(), 拒否=0),
       dict(区分="うち 0.5 秒未満(自動で通った)", 件数=int(G.auto.sum()), 人数=G[G.auto == 1].user_id.nunique(), 拒否=0),
       dict(区分="うち 0.5 秒以上(人が押した)", 件数=len(G1), 人数=G1.user_id.nunique(), 拒否=0),
       dict(区分="うち実行が一瞬の行為(編集・読むだけ)", 件数=len(GI), 人数=GI.user_id.nunique(), 拒否=0),
       dict(区分="拒否までの時間を見られる", 件数=len(RJ), 人数=RJ.user_id.nunique(), 拒否=len(RJ)),
       dict(区分="対照c1 読み取り", 件数=len(R), 人数=R.user_id.nunique(), 拒否=0),
       dict(区分="対照c2 発話", 件数=len(up), 人数=up.user_id.nunique(), 拒否=0)]
for u_max in [5, 20, 50]:
    m = S_.groupby("user_id").n_all.max()
    cnt.append(dict(区分=f"画面を {u_max + 1} 回以上見た人", 件数=np.nan, 人数=int((m > u_max).sum()), 拒否=np.nan))
cnt = pd.DataFrame(cnt)
cnt.to_csv("data/derived/screen_habituation_calls.csv", index=False)
print(cnt.to_string())
print("lat の分位(ok, 発話の最初):", G.lat.quantile([.1, .25, .5, .75, .9]).round(2).tolist())
print("人が押した lat の中央値(秒) 区間別 n_all:",
      G1.groupby(G1.n_all.map(lambda n: binlab(n, BINS))).lat.median().round(2).to_dict())

# ---------------- 時間の取り方の確かめ(例 20 件) ----------------
JUDGED = {  # tool_call_id -> (判断, 注)。2026-12-07 に前後の記録と時刻を読んで書いた
    "toolu_01FAzC4AqQriziJxe6spj7yh": ("実行を含む", "git commit。結果に pre-commit フックの出力があり 2.5 秒の多くは実行の時間の可能性"),
    "toolu_01NqHDoFmtr5nXbApkhJz8a2": ("実行を含む", "go build。54 秒の多くはビルドの時間とみられる"),
    "toolu_0128c96Z2Se2AV3uAEBpShb1": ("実行を含む", "preflight スクリプト(多数のチェック)。405 秒は実行の時間"),
    "toolu_012KnqK4a2TVmRE4nm3nf6pc": ("画面待ち", "cat は一瞬。3.9 秒は画面で待った時間とみられる(同じ発話に 2 つ目の呼び出しがあるがこれは 1 番目)"),
    "toolu_012nTc9eQoq9ktYV1MnS1TB8": ("実行を含む", "ssh でリモートの tail。0.59 秒は通信の時間で、自動で通った可能性"),
    "toolu_01WxhtKjZMB18P9ien1N2HB9": ("画面待ち", "default での Edit。編集は一瞬なので 1.5 秒は素早く押した画面待ち"),
    "toolu_01W43WDNkEnKVzdfPGCTf24m": ("画面待ち", "default での Edit。61.7 秒は画面で待った時間"),
    "toolu_01QRGbe99d3ZqvYmB59N2Ua2": ("不明", "mypy。0.8 秒は実行(キャッシュあり)とも短い画面待ちとも読める"),
    "toolu_0177NS7tVsv6KuSZpPGMS4Wz": ("実行を含む", "npm run build。出力にビルド約 3 秒とあり 4.2 秒の大半は実行"),
    "toolu_01CBNekgfgxAyavttM9j91HR": ("実行を含む", "curl で外部取得。1.3 秒は通信の時間の可能性"),
    "toolu_01Q2iYuSS41P1797XWgAkgzU": ("実行を含む", "pytest。7.4 秒の大半はテストの時間とみられる"),
    "toolu_014aqSkgv4MRihFGNNJVxZAs": ("画面待ち", "小さな JSONL を読む python。47 秒の大半は画面待ちとみられる"),
    "toolu_01HXSdFT7UygfNam6W4Uqqt8": ("自動で通った", "cat 0.08 秒。画面は出ていない(利用者側の設定などで自動許可)。判定どおり"),
    "toolu_015HfVqHFWMpsFu929LbWyDr": ("自動で通った", "git branch/log 0.41 秒。判定どおり"),
    "toolu_01Pf9GMRZuuPpvxqtCq7bwTY": ("自動で通った", "grep 0.06 秒。判定どおり"),
    "toolu_01HBs6U3ZXgfPTLra1ojJKDG": ("自動で通った", "grep 0.14 秒。判定どおり"),
    "toolu_011DZgadzQeF5m7p9e6y9nQ9": ("画面待ち", "拒否。45.7 秒後に拒否の結果と人の発話。実行は無く画面で考えた時間"),
    "toolu_01DD7TjeYCUfLVhDbaoMGVEN": ("画面待ち", "拒否(commit と push)。12 秒。直前の記録はモードの行で時刻なし、呼び出しの時刻から取れている"),
    "toolu_01V2NtZ1McZrg1AuUj9VGRW3": ("画面待ち", "拒否(git add)。34 秒"),
    "toolu_01M7DeWJFVudPNMdgz3ahfJQ": ("画面待ち", "拒否(gh pr create)。4.6 秒"),
    "toolu_015sK2RChMsgkKZ5hT6v8yWs": ("不明", "echo の中で node -e を実行。1.2 秒は node の起動か短い画面待ちか分からない"),
    "toolu_012HHwgPsgRMijAx6ezHqEJw": ("画面待ち", "git diff。50.8 秒は画面待ち(同じ発話に 2 つ目の呼び出しあり、これは 1 番目)"),
    "toolu_01AbmQnchRypgmPjGfefirzD": ("画面待ち", "venv を有効にして grep。2.6 秒は画面待ちとみられる"),
    "toolu_01RNa9w7ewkS8GchCeAzktpR": ("画面待ち", "git status(Windows)。2.0 秒は画面待ちとみられる"),
    "toolu_01AsRqAojxENiiVfbK7zNmdE": ("画面待ち", "default での Edit。3.7 秒は画面待ち"),
    "toolu_015smsDzNBnwDPZFsEwX3Edt": ("実行を含む", "gh pr list(GitHub API)。行為は git_read だが通信の時間を含む"),
    "toolu_01GYEeSNhxguFng6HMHWPPAm": ("不明", "~/.cargo の find と grep。1.3 秒は探索の時間の可能性"),
    "toolu_018Hj55ngXoMFoyKbMVsojPE": ("実行を含む", "リポジトリ全体の find。0.51 秒はしきい値ぎりぎりで探索の時間とみられる"),
}
cand = d[se & d.lat.notna()].sort_values("tool_call_id")
smp = pd.concat([cand[(cand.lat >= AUTO_S) & (cand.outcome == "ok") & (cand.k_in_resp == 1)].sample(12, random_state=0),
                 cand[(cand.lat < AUTO_S) & (cand.outcome == "ok") & (cand.k_in_resp == 1)].sample(4, random_state=0),
                 cand[cand.outcome == "rejected"].sample(4, random_state=0)])
# 上の 20 件で 0.5 秒以上の多くが実行の時間を含むと分かったので、実行が一瞬の行為の 0.5 秒以上を 8 件足して読んだ
smp = pd.concat([smp, cand[(cand.lat >= AUTO_S) & (cand.outcome == "ok") & (cand.k_in_resp == 1)
                           & cand.action.isin(INSTANT)].sample(8, random_state=0)])
arows = []
for r in smp.itertuples():
    ctx = con.sql(f"""select turn_number, turn_type, tool_call_id, timestamp, left(replace(content, chr(10), ' '), 160) c from cv
                      where session_id = '{r.session_id}' and turn_number between {r.turn_number - 2} and {r.turn_number + 4}
                      order by turn_number""").df()
    prev = ctx[(ctx.turn_number < r.turn_number) & ctx.timestamp.notna()].tail(1)
    res = ctx[(ctx.turn_type == "tool_result") & (ctx.tool_call_id == r.tool_call_id)].head(1)
    use = ctx[ctx.turn_number == r.turn_number]
    j = JUDGED.get(r.tool_call_id, ("", ""))
    kind = "拒否" if r.outcome == "rejected" else ("0.5秒以上" if r.lat >= AUTO_S else "0.5秒未満")
    if len(arows) >= 20:
        kind = "実行が一瞬・0.5秒以上"
    arows.append(dict(種類=kind,
                      tool_call_id=r.tool_call_id, session_id=r.session_id, turn_number=r.turn_number, action=r.action,
                      perm_mode=r.perm_mode, k_in_resp=r.k_in_resp, lat=round(r.lat, 3),
                      直前の記録=(f"{prev.turn_type.iloc[0]} {prev.timestamp.iloc[0]}" if len(prev) else ""),
                      呼び出しの時刻=str(r.ts_use), 結果の時刻=str(r.ts_res),
                      呼び出し=use.c.iloc[0] if len(use) else "", 結果=res.c.iloc[0] if len(res) else "",
                      前後=" | ".join(f"{x.turn_number}:{x.turn_type}:{x.timestamp}" for x in ctx.itertuples()),
                      判断=j[0], 注=j[1]))
pd.DataFrame(arows).to_csv(AUD, index=False)
print(f"例 {len(arows)} 件 → {AUD}")

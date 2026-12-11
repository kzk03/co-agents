"""2 回目の査読の指摘に答える: 人のやり方と後の結果の比べ(主張 34・35・36)で「差が見えない」がどの大きさの差まで言えるか、
結果の印がそもそも差を拾えるか(正の対照)、「頼まれた」の判定を厳しくしても同じか。

何をしたか
  前準備: 既存の 3 本(practice_vs_debt.py・runaway_outcomes.py・screen_commit_debt.py)を runpy で走らせ、途中の表(書き込み単位 A・W2、
    重い行為の呼び出し call・q3・qq、commit 単位 C0、通った重い行為 ok)をそのまま取り出す。そのとき to_csv・to_parquet は何もしない関数に
    差し替えるので、既存の出力は書き換えない(既存のスクリプトも書き換えない)。testfail_outcomes.py は出力 testfail_outcomes_pairs.csv を読む。
  比べの道具 cmp(): 1 行 = 1 単位(書き込み・呼び出し・commit・セッションの組)、群 g(1/0)、結果 y(0/1)、層、人(bootstrap の単位)。
    差 = 両群がある層の中の差の重み付き平均(重み n1*n0/(n1+n0)。既存のスクリプトと同じ)。もとの率 = 同じ重みでの対照群(g=0)の率。
    比 = 1 + 差 / もとの率。区間は人を単位の bootstrap 2000 回(numpy default_rng(0)、比べごとに順に引く)の百分位。
    検出できる最小の差(MDE)= (1.96 + 0.84) × bootstrap の標準誤差(両側 5%・検出力 80%)。相対の MDE = MDE / もとの率。
    同等性(TOST): 90% 区間(5〜95 百分位)が ±25%・±50% × もとの率 の中に入れば「同等」。あわせて「同等と言える最小の幅」= max(|90% 区間の端|)を
    絶対と相対(÷ もとの率)で出す。
  (1) 比べの一覧(主張 34・35・36 の数字の元):
    merge を人が持つ 対 任せる(practice_vs_debt (1) の A、debt_strict、素・型を決めた後・規模など 4 つの層)。bootstrap の単位はリポジトリの人
      (self_merge の user_id の最頻。無ければリポジトリ)。元のスクリプトはリポジトリを単位にしていたので区間は少し違う。
    直させた・中断して指示 対 黙って通した(practice_vs_debt (2) の W2、debt_strict、素・人×リポジトリ・人×リポジトリ×作業の大きさ)。
    頼まれていない 対 頼まれた(runaway (3) の q3、問題 = 取り消し M1 | 異議 M2 | 修正操作 M3、commit の負債 M4、止められた)。
    確認画面で通した 対 auto 系(runaway (4) の qq、問題・M4、両方のモードの人。screen_commit_debt の C0 = commit 単位の debt_strict、人の中)。
    次のセッションの最初のテスト・ビルドの失敗(testfail_outcomes_pairs.csv。直させた・モード・merge の型。層は testfail と同じ作り方)。
    元の数字は bootstrap の平均や固定効果の回帰のこともあるので、点推定は少しずれる(ここではすべて層の中の差)。
  (2) 正の対照: 差があると分かっている対で、同じ印が差を出すか。
    (a) エージェントの commit(git_commit・通った)を、同じセッションでその commit の前の最後のテスト・ビルドの結果で分ける
        (失敗のまま commit した = 1 / 通ってから commit した = 0。テストが無い commit は除く)。呼び出しの順は testfail と同じ
        (session_id, timestamp, turn_number, tool_call_id)。失敗の印は practice_vs_debt.py の FAIL_RE(写した)。
        結果: commit の負債 M4(debt_strict)、精度の高い印だけの負債(取り消しの件名・発話 revert_msg | revert_prompt のみ)、
        同じセッションの問題(M1|M2|M3)、精度の高い問題(M1 取り消し、または 20 呼び出し以内の git revert)、
        次のセッションの最初のテストの失敗(testfail の組 s → y)、参考に同じセッションで commit の後の最初のテストの失敗。
        素 と 人×リポジトリの中。
    (b) 人がはっきり異議・取り消しを言った commit(M1|M2)対 言わなかった commit で、負債 M4 と次のセッションの最初のテストの失敗。
    (c) 気づきの偏り: 確認画面で通した 対 auto 系 の重い行為(両方のモードの人)で、気づきに頼る印(問題)と頼らない印
        (同じセッションでその行為の後の最初のテスト・ビルドの失敗)を同じ単位で並べる。さらに「後のテストが失敗した行為のうち問題の印が立った割合」
        (気づきの率)をモードで比べる。testfail の次のセッションの比べ(モード)も表に入れてある。
  (3) 「頼まれた」の厳しい判定: 直前の本物の人の発話(< で始まる差し込み・Caveat・中断の行を除いた最後の発話)が 300 字以下で、その行為を
    はっきり命じる形(merge_request.py・push_request.py の頼む語の型をまねた IMP。commit・push・PR 作成・merge・deploy・publish・削除・
    パッケージ)に当たり、否定(don't … など)が無い → 厳しく頼まれた。requested_v2 が False で、セッションのそれより前のどの人の発話にも
    その行為の語(requested_v2 の REQ)が無い → 厳しく頼まれていない。どちらでもないものは除く。当たった例を 20 件(tool_call_id で並べてから
    random_state=0)読んで精度を出し、data/derived/audit_samples/outcome_power_2026-12-04.csv に残した(判断はこのファイルの JUDGED)。
    厳しい判定で runaway (3) と同じ比べ(問題・止められた・M4、全員と同じ人の中)。

使ったデータ
  既存のスクリプトの入力すべて(data/derived/debt_churn.parquet・self_merge_prs.csv・veto_labels.parquet・turn_interrupts.parquet・
  tool_calls_cond.parquet・requested_v2.parquet・screen_infer.parquet・file_attr.parquet、data/swe-chat/conversations.parquet・
  sessions.parquet・commits.parquet・checkpoints.parquet)と data/derived/testfail_outcomes_pairs.csv。

出力
  data/derived/outcome_power.csv            (1)(2)(3) の比べの一覧(もとの率・差と区間・比と区間・MDE・TOST・同等と言える最小の幅)
  data/derived/outcome_power_detect.csv     (2c) 後のテストが失敗した行為のうち問題の印が立った割合(モード別)
  data/derived/outcome_power_strict_req.csv (3) 厳しい判定の件数(行為 × 判定)
  data/derived/audit_samples/outcome_power_2026-12-04.csv  厳しく頼まれた の例 20 件と読んだ判断

再現手順
  前提: practice_vs_debt.py・runaway_outcomes.py・screen_commit_debt.py・testfail_outcomes.py が走る状態(それぞれの前提の出力があること)。
  実行: docker compose run --rm -T app python analyses/outcome/outcome_power.py(約 15 分。大半は既存 3 本の再実行)
  乱数: numpy default_rng(0)(bootstrap 2000 回、人を単位)。例の抽出は tool_call_id で並べてから random_state=0。

  注: runaway_outcomes.py の M4(commit → sha の結び付け)は時間差が同じ候補の順が決まらず、走らせるたびに 1〜2 件動く(既存のスクリプトのまま)。
    そのため M4 を使う行と、その後に引く bootstrap の区間は小数の桁で少し動く。以下の数字は 2026-12-04 の最後の実行(キャッシュなし)。

結果(2026-12-04。差の [ ] は人を単位の 95% 区間、比は 1 + 差/もとの率、MDE は検出力 80%・両側 5%、「同等の最小幅」は 90% 区間が収まる ±幅 ÷ もとの率)
  (1) どの比べも ±25% の同等性は示せない(75 行中、同等25 が立つのは 0。±50% が立つのは 頼まれていない 対 頼まれた の問題(全員・人の中、
      同等の最小幅 ±31〜34%)、同じ M4 の人の中(±31%)、直させた の次のセッションのテスト失敗(人×リポジトリ ±25%・作業もそろえて ±26%)、
      直させた の負債(人×リポジトリ ±46%)、画面 対 auto の次のセッションのテスト失敗の素(±40%。人×リポジトリの中では ±77%)など)。
    merge の負債: もと 2.8% に対し 層の中 −0.2 [−3.7, +7.0]、比 0.94 [0.00, 31]、MDE 8.5pt(相対 303%)→ 何倍の差も否定できない(人 11)。
      次のセッションのテスト失敗でも +9.8 [−0.7, +21.5]、比 1.57 [0.97, 2.60]、MDE 16pt(93%)。
    直させた 対 黙って通した: 負債 もと 4.9% に 人×リポジトリ +0.1 [−2.3, +2.6]、比 1.03 [0.66, 1.80]、MDE 3.5pt(72%)。
      次のセッションのテスト失敗 もと 21% に −0.9 [−6.1, +4.2]、比 0.96 [0.73, 1.22]、MDE 7.4pt(35%)、同等の最小幅 ±25%(いちばん狭い)。
    頼まれていない 対 頼まれた(requested_v2): 問題 もと 6.0‰ に 人の中 −0.1 [−2.2, +2.3]、比 0.99 [0.70, 1.45]、MDE 3.1‰(52%)。
    確認画面 対 auto 系: 問題 両方のモードの 48 人 もと 5.4‰ に −2.5 [−6.1, +3.0]、比 0.54 [0.00, 1.74]、MDE 6.6‰(122%)、人の中 +0.2 [−5.3, +9.6]。
      commit の負債 人の中(9 人)もと 59‰ に −20 [−50, +40]、比 0.66 [0, 3.4]、MDE 64‰(109%)。次のセッションのテスト失敗 人×リポジトリ
      もと 13.6% に −1.9 [−12.4, +8.3]、比 0.86 [0.33, 2.04]、MDE 14.6pt(108%)。→ 画面の比べは半分にも倍にもなる差を否定できない。
  (2a) 正の対照(テストが落ちたまま commit 688 件 対 通ってから 9,456 件):
    次のセッションの最初のテストの失敗(気づきに頼らない)素 +9.4 [+0.8, +18.4](22.3% → 比 1.42 [1.03, 1.90])→ 差を出す。ただし人×リポジトリの中では
      +0.1 [−7.7, +8.7](比 1.00 [0.79, 1.39])で消える。同じセッションで commit の後の最初のテストは人×リポジトリの中でも +15.9 [+2.2, +30.2](比 1.83)。
    負債 M4(気づきに頼る): 素 −16‰ [−105, +91]、人×リポジトリ +19‰ [−66, +110](もと 165‰、MDE 130‰ = 79%)→ 差を出さない。
      取り消しの印だけの負債: 落ちたまま 0/177、通ってから 16/2,124 → 件数が足りない。
    問題 M1|M2|M3(気づきに頼る): 素 +6.0‰ [−3.8, +17.5](もと 8.6‰、比 1.70 [0.61, 3.52])、精度の高い印(明示の取り消し・git revert)だけ +6.6‰
      [−1.2, +16.2](もと 2.1‰、比 4.1 [0.49, 11.9])→ 向きは合うが区間は 0 をまたぐ。
    (2b) 人が異議・取り消しを言った commit は 8〜11 件で比べにならない。
  (2c) 気づきの偏り(確認画面 対 auto 系、両方のモードの人の通った重い行為): 問題(気づきに頼る)画面 2.9‰ 対 auto 5.4‰。気づきに頼らない
    「後の最初のテストの失敗」は 18.5% 対 18.0%(素 +0.5 [−14.5, +13.4]、人の中 +6.2 [−5.9, +14.0]、比 1.40 [0.63, 2.03])。後のテストが失敗した
    行為のうち問題の印が立ったのは 画面 0/158・auto 1/507 で、問題の印はテストの失敗をほぼ拾っていない(気づきの率 ≈ 0 で、モードの違いは測れない)。
    auto で問題が少なく数えられる形は見えない(むしろ auto の方が多い)が、気づかない印でも区間は ±14pt で、どちらの読みも決められない。
  (3) 厳しい判定: 厳しく頼まれた 5,358 件・厳しく頼まれていない 24,238 件(中間 30,197 は除く)。厳しく頼まれた の例: 全体 20 件中 20 正しい、
    少ない行為(PR 作成・merge・deploy・publish・削除・パッケージ)5 件ずつ 30 件中 27 正しい・誤り 2・不明 1(deploy の 2 件は頼みは正しいが
    呼び出しが deploy/ のファイルを読むもので行為の分類の誤り)。
    問題: 素 −0.6‰ [−3.9, +3.1](もと 6.2‰、比 0.91 [0.54, 1.77])、人の中 −2.5 [−6.6, +1.5](比 0.64 [0.34, 1.34])。commit だけ人の中 −8.5 [−17.9, −1.0]
      (頼まれていない方が少ない、43/6,181 対 22/1,909、155 人)、push 人の中 −2.9 [−10.2, +4.0]。commit の負債 M4 人の中 −11‰ [−53, +19](比 0.93、同等の最小幅 ±27%)。
    止められた(commit): requested_v2 の 人の中 −1.7‰ [−5.0, +2.0] に対し、厳しい判定では 人の中 −7.1 [−12.0, −2.8](比 0.13)・素 −5.9 [−11.5, −0.9]。
    → 「頼まれていない行為が後で問題になる率は頼まれた行為より高くない」は厳しい判定でも同じ(むしろ低い向き)。「頼まれていない commit は止められにくい」は厳しい判定で強まる。
"""
import contextlib
import io
import os
import re
import runpy

import duckdb
import numpy as np
import pandas as pd

B, SEED = 2000, 0
K_MDE = 1.959964 + 0.841621
pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 500)
pd.set_option("display.max_columns", 40)


# ---------------- 既存のスクリプトを出力なしで走らせる ----------------
def run_quiet(path):
    saved = (pd.DataFrame.to_csv, pd.Series.to_csv, pd.DataFrame.to_parquet)
    pd.DataFrame.to_csv = pd.Series.to_csv = pd.DataFrame.to_parquet = lambda *a, **k: None
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            ns = runpy.run_path(path, run_name="outcome_power_sub")
    finally:
        pd.DataFrame.to_csv, pd.Series.to_csv, pd.DataFrame.to_parquet = saved
    return ns


CACHE = os.environ.get("OP_CACHE")  # 開発用: 中間の表を pickle に置く(既定では使わない)
if CACHE and os.path.exists(CACHE):
    FR = pd.read_pickle(CACHE)
else:
    print("既存の 3 本を走らせる(出力は書かない)…", flush=True)
    pv = run_quiet("analyses/outcome/practice_vs_debt.py")
    ra = run_quiet("analyses/outcome/runaway_outcomes.py")
    sc = run_quiet("analyses/outcome/screen_commit_debt.py")
    FR = dict(A=pv["A"], W2=pv["W2"], call=ra["call"], q3=ra["q3"], qq=ra["qq"], ok=ra["ok"], C0=sc["C0"])
    if CACHE:
        pd.to_pickle(FR, CACHE)
A, W2, call, q3, qq, ok, C0 = (FR[k].copy() for k in ["A", "W2", "call", "q3", "qq", "ok", "C0"])
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
rng = np.random.default_rng(SEED)

# ---------------- 比べの道具 ----------------
OUT = []


def cmp(d, y, g, stratum, cluster, sec, name, ver, scale=100.0, unit="%"):
    """g=1 − g=0 の層の中の差。もとの率・比・MDE・TOST も。scale は率の尺度(100 → %、1000 → ‰)。"""
    d = d[d[y].notna() & d[g].notna() & d[stratum].notna() & d[cluster].notna()].copy()
    if stratum == cluster:
        d["_s"] = d[stratum]
        stratum = "_s"
    d = d.sort_values([cluster, stratum, g])
    a = d.groupby([cluster, stratum, g])[y].agg(["size", "sum"]).reset_index()
    ci = pd.factorize(a[cluster], sort=True)[0]
    si = pd.factorize(a[stratum], sort=True)[0]
    gi = a[g].astype(int).to_numpy() == 1
    nC, nS = ci.max() + 1, si.max() + 1
    n, s = a["size"].to_numpy(float), a["sum"].to_numpy(float)

    def est(wc):
        w = wc[ci]
        n1 = np.bincount(si[gi], (n * w)[gi], nS); s1 = np.bincount(si[gi], (s * w)[gi], nS)
        n0 = np.bincount(si[~gi], (n * w)[~gi], nS); s0 = np.bincount(si[~gi], (s * w)[~gi], nS)
        okk = (n1 > 0) & (n0 > 0)
        if not okk.any():
            return np.nan, np.nan
        ww = n1[okk] * n0[okk] / (n1[okk] + n0[okk])
        p1, p0 = s1[okk] / n1[okk], s0[okk] / n0[okk]
        return float((ww * (p1 - p0)).sum() / ww.sum()), float((ww * p0).sum() / ww.sum())

    pt, base = est(np.ones(nC))
    bs = np.array([est(rng.multinomial(nC, np.ones(nC) / nC).astype(float)) for _ in range(B)])
    bd, bb = bs[:, 0], bs[:, 1]
    keep = ~np.isnan(bd)
    bd, bb = bd[keep], bb[keep]
    # 対照の率が 0 になった回は比が無限大(差 > 0)として残す(落とすと比の区間が下に偏る)。百分位は補間しない
    with np.errstate(divide="ignore", invalid="ignore"):
        br = np.where(bb > 0, 1 + bd / np.where(bb > 0, bb, 1), np.where(bd > 0, np.inf, 1.0))
    br = np.sort(br)
    pct = lambda q: float(np.percentile(br, q, method="nearest"))  # noqa: E731
    se = bd.std(ddof=1)
    used = a.groupby(stratum)[g].transform("nunique") == 2
    au = a[used]
    lo90, hi90 = np.percentile(bd, [5, 95])
    eqm = max(abs(lo90), abs(hi90))
    row = dict(節=sec, 比べ=name, 版=ver, 尺度=unit,
               n_1=int(au[au[g].astype(int) == 1]["size"].sum()), k_1=int(au[au[g].astype(int) == 1]["sum"].sum()),
               n_0=int(au[au[g].astype(int) == 0]["size"].sum()), k_0=int(au[au[g].astype(int) == 0]["sum"].sum()),
               人=int(a.loc[used, cluster].nunique()), 層=int(a.loc[used, stratum].nunique()),
               もとの率=base * scale, 差=pt * scale, lo95=np.percentile(bd, 2.5) * scale, hi95=np.percentile(bd, 97.5) * scale,
               比=1 + pt / base if base > 0 else np.nan,
               比lo95=pct(2.5), 比hi95=pct(97.5),
               lo90=lo90 * scale, hi90=hi90 * scale, SE=se * scale, MDE=K_MDE * se * scale,
               MDE相対=K_MDE * se / base if base > 0 else np.nan,
               同等25=bool(base > 0 and lo90 > -0.25 * base and hi90 < 0.25 * base),
               同等50=bool(base > 0 and lo90 > -0.5 * base and hi90 < 0.5 * base),
               同等の最小幅=eqm * scale, 同等の最小幅相対=eqm / base if base > 0 else np.nan)
    OUT.append(row)
    print(f"  [{sec}] {name} / {ver}: もと {row['もとの率']:.2f}{unit} 差 {row['差']:+.2f} [{row['lo95']:+.2f}, {row['hi95']:+.2f}] "
          f"比 {row['比']:.2f} [{row['比lo95']:.2f}, {row['比hi95']:.2f}] MDE {row['MDE']:.2f}({row['MDE相対'] * 100:.0f}%) "
          f"同等の最小幅 ±{row['同等の最小幅相対'] * 100:.0f}%  n {row['k_1']}/{row['n_1']} 対 {row['k_0']}/{row['n_0']} 人 {row['人']}", flush=True)
    return row


# ======================================================================
# (1) 比べの一覧
# ======================================================================
print("\n========== (1) 主張 34・35・36 の比べ ==========")
# --- merge の型(practice_vs_debt (1))
A["y"] = A.debt_strict.astype(float)
A["cl"] = A.owner.fillna("repo:" + A.prrepo.astype(str))
A["one"] = "all"
nm = "merge 人が持つ(1)/任せる(0)・負債 debt_strict(agent_only の書き込み)"
cmp(A, "y", "g", "one", "cl", "1", nm, "素")
cmp(A[A.late], "y", "g", "one", "cl", "1", nm, "型を決めた後の書き込みだけ")
cmp(A, "y", "g", "st", "cl", "1", nm, "規模・期間・エージェント割合・言語の層")
# --- 直させた(practice_vs_debt (2))
d = W2[W2.fix_or_instr | W2.clean].copy()
d["g"] = d.fix_or_instr.astype(int)
d["y"] = d.debt_strict.astype(float)
d["one"] = "all"
d["st"] = d.ur + "|" + d.eb + "|" + d.cb
nm = "直させた・中断して指示(1)/黙って通した(0)・負債 debt_strict(agent_only の書き込み)"
cmp(d, "y", "g", "one", "user_id", "1", nm, "素")
cmp(d, "y", "g", "ur", "user_id", "1", nm, "人×リポジトリの中")
cmp(d, "y", "g", "st", "user_id", "1", nm, "人×リポジトリ×作業の大きさ")
# --- 頼まれたか(runaway (3))
q3 = q3.sort_values("tool_call_id").reset_index(drop=True)
q3["g"] = (q3.頼まれた == "頼まれていない").astype(int)
q3["one"] = "all"
both3 = q3.groupby("user_id").g.nunique()
q3b = q3[q3.user_id.isin(both3[both3 == 2].index)]
nm = "頼まれていない(1)/頼まれた(0)・requested_v2"
for y, lab, df_ in [("問題", "問題(M1|M2|M3)・重い行為全体", q3), ("M4", "commit の負債 M4", q3[q3.action == "git_commit"]),
                    ("stopped", "止められた・commit", q3[q3.action == "git_commit"])]:
    cmp(df_, y, "g", "one", "user_id", "1", f"{nm}・{lab}", "素(全員)", 1000, "‰")
    cmp(df_[df_.user_id.isin(q3b.user_id.unique())], y, "g", "one", "user_id", "1", f"{nm}・{lab}", "両方の場面がある人・素", 1000, "‰")
    cmp(df_, y, "g", "user_id", "user_id", "1", f"{nm}・{lab}", "同じ人の中", 1000, "‰")
# --- 確認画面(runaway (4))
qq = qq.sort_values("tool_call_id").reset_index(drop=True)
qq["g"] = (qq.モード群 == "画面で通した").astype(int)
qq["one"] = "all"
both4 = qq.groupby("user_id").g.nunique()
qqb = qq[qq.user_id.isin(both4[both4 == 2].index)].copy()
nm = "確認画面で通した(1)/auto系(0)"
cmp(qq, "問題", "g", "one", "user_id", "1", f"{nm}・問題(M1|M2|M3)", "素(全員)", 1000, "‰")
cmp(qqb, "問題", "g", "one", "user_id", "1", f"{nm}・問題(M1|M2|M3)", "両方のモードの人・素", 1000, "‰")
cmp(qqb, "問題", "g", "user_id", "user_id", "1", f"{nm}・問題(M1|M2|M3)", "同じ人の中", 1000, "‰")
C0 = C0.sort_values("sha").reset_index(drop=True)
C0["gg"] = (C0.g == "画面").astype(int)
C0["one"] = "all"
cmp(C0, "debt_strict", "gg", "one", "user_id", "1", f"{nm}・commit の負債(commit 単位)", "両方のモードの人・素", 1000, "‰")
cmp(C0, "debt_strict", "gg", "user_id", "user_id", "1", f"{nm}・commit の負債(commit 単位)", "同じ人の中", 1000, "‰")
# --- 次のセッションの最初のテスト(testfail (1))
P = pd.read_csv("data/derived/testfail_outcomes_pairs.csv")
P = P.sort_values(["user_id_S", "repo_S", "s"]).reset_index(drop=True)
P["ur"] = P.user_id_S + "::" + P.repo_S
P["eb"] = pd.qcut(P.n_edit_S.rank(method="first"), 4, labels=False).astype(str)
P["fb"] = pd.qcut(P.n_file_S.rank(method="first"), 3, labels=False).astype(str)
P["tb"] = pd.cut(P.n_test_S, [-1, 0, 3, 1e9], labels=["0", "1-3", "4+"]).astype(str)
P["one"] = "all"
P["y"] = P.y.astype(float)
nmT = "次のセッションの最初のテスト・ビルドの失敗"
d = P[P.fix_S | P.clean_S].copy()
d["g"] = d.fix_S.astype(int)
d["st"] = d.ur + "|" + d.eb + "|" + d.tb
cmp(d, "y", "g", "one", "user_id_S", "1", f"直させた・中断して指示(1)/黙って通した(0)・{nmT}", "素")
cmp(d, "y", "g", "ur", "user_id_S", "1", f"直させた・中断して指示(1)/黙って通した(0)・{nmT}", "人×リポジトリの中")
cmp(d, "y", "g", "st", "user_id_S", "1", f"直させた・中断して指示(1)/黙って通した(0)・{nmT}", "人×リポジトリ×編集数×テスト回数")
d = P[P.modeg_S.isin(["画面", "auto系"])].copy()
d["g"] = (d.modeg_S == "画面").astype(int)
cmp(d, "y", "g", "one", "user_id_S", "1", f"{nm}(セッションの最頻モード)・{nmT}", "素")
cmp(d, "y", "g", "ur", "user_id_S", "1", f"{nm}(セッションの最頻モード)・{nmT}", "人×リポジトリの中")
d = P[P.mtype_S.isin(["人が持つ", "任せる"])].copy()
d["g"] = (d.mtype_S == "人が持つ").astype(int)
d["st"] = d.eb + "|" + d.fb + "|" + d.tb
cmp(d, "y", "g", "one", "user_id_S", "1", f"merge 人が持つ(1)/任せる(0)・{nmT}", "素")
cmp(d, "y", "g", "st", "user_id_S", "1", f"merge 人が持つ(1)/任せる(0)・{nmT}", "編集数×ファイル数×テスト回数の層")

# ======================================================================
# (2) 正の対照
# ======================================================================
print("\n========== (2) 正の対照 ==========")
calls = con.sql("""select session_id, user_id, lower(repo_id) repo, timestamp ts, turn_number, tool_call_id, action, outcome
                   from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
calls = calls.drop_duplicates("tool_call_id").sort_values(["session_id", "ts", "turn_number", "tool_call_id"], kind="stable").reset_index(drop=True)
calls["idx"] = calls.groupby("session_id").cumcount()
# practice_vs_debt.py の FAIL_RE を写した(変えていない)
FAIL_RE = (r"(?m)^\s*Exit code [1-9]|\bFAIL(ED|URE)?\b|\b[1-9]\d* (failed|failing|failures?|errors?)\b|error TS\d+|^\s*error(\[\w+\])?:"
           r"|npm ERR!|ERR_PNPM|Traceback \(most recent|BUILD FAILED|_exit=[1-9]|exit (code|status):? [1-9]|^\s*panic:|ERROR task failed")
tb = con.sql("""select t.tool_call_id, any_value(r.content) content
                from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                  on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
                where t.action = 'test_build' and not t.is_entireio and t.outcome = 'ok' group by 1""").df()
tb["tfail"] = tb.content.fillna("").str.contains(FAIL_RE, regex=True).astype(float)
T = calls[(calls.action == "test_build") & (calls.outcome == "ok")].merge(tb[["tool_call_id", "tfail"]], on="tool_call_id")
T = T.sort_values(["session_id", "idx"]).reset_index(drop=True)
print(f"テスト・ビルド {len(T)}、失敗の印 {T.tfail.mean() * 100:.1f}%")
pos = calls[["tool_call_id", "session_id", "idx", "repo"]]


def test_around(df):
    """df(tool_call_id を持つ)に、同じセッションで前の最後のテストの結果 prev_fail と、後の最初のテストの結果 next_fail を付ける。"""
    x = df.merge(pos, on="tool_call_id", how="inner", suffixes=("", "_c"))
    x["idx"] = x.idx.astype("int64")
    x = x.sort_values(["idx", "session_id", "tool_call_id"]).reset_index(drop=True)
    t_ = T[["session_id", "idx", "tfail"]].sort_values(["idx", "session_id"])
    prv = pd.merge_asof(x[["tool_call_id", "session_id", "idx"]], t_, on="idx", by="session_id", direction="backward", allow_exact_matches=False)
    nxt = pd.merge_asof(x[["tool_call_id", "session_id", "idx"]], t_, on="idx", by="session_id", direction="forward", allow_exact_matches=False)
    x["prev_fail"] = prv.tfail.to_numpy()
    x["next_fail"] = nxt.tfail.to_numpy()
    return x


# 通った commit
cm = ok[ok.action == "git_commit"].copy()
cm = cm.sort_values("tool_call_id").reset_index(drop=True)
cm = test_around(cm[["tool_call_id", "user_id", "M1", "M2", "M3", "M3_cmd", "問題", "M4", "commit_sha"]])
dsha = con.sql("""select sha, bool_or(revert_msg or revert_prompt)::double rev, bool_or(debt_strict)::double ds
                  from 'data/derived/debt_churn.parquet' group by 1""").df()
cm = cm.merge(dsha, left_on="commit_sha", right_on="sha", how="left")
cm["M4"] = cm.M4.astype(float)
cm["rev_debt"] = np.where(cm.M4.notna(), cm.rev.fillna(0), np.nan)
cm["問題"] = cm.問題.astype(float)
cm["問題_高精度"] = (cm.M1.astype(bool) | cm.M3_cmd.fillna("").str.contains(r"\bgit\s+revert\b")).astype(float)
nxs = P.drop_duplicates("s").set_index("s").y
cm["next_ses_fail"] = cm.session_id.map(nxs)
cm["ur"] = cm.user_id + "::" + cm.repo.fillna("")
cm["one"] = "all"
cm["humobj"] = (cm.M1.astype(bool) | cm.M2.astype(bool)).astype(int)
print(f"通った commit {len(cm)}: 前にテストあり {int(cm.prev_fail.notna().sum())}(失敗のまま {int((cm.prev_fail == 1).sum())})、"
      f"負債に結べた {int(cm.M4.notna().sum())}、次のセッションの組あり {int(cm.next_ses_fail.notna().sum())}")
pc = cm[cm.prev_fail.notna()].copy()
pc["g"] = pc.prev_fail.astype(int)
nm = "正の対照: テストが落ちたまま commit(1)/通ってから commit(0)"
for y, lab, sc_, u in [("M4", "負債 debt_strict(件名・発話、気づきに頼る)", 1000, "‰"), ("rev_debt", "負債のうち取り消しの印だけ(精度の高い印)", 1000, "‰"),
                       ("問題", "同じセッションの問題 M1|M2|M3(気づきに頼る)", 1000, "‰"), ("問題_高精度", "同じセッションの明示の取り消し・git revert だけ", 1000, "‰"),
                       ("next_ses_fail", "次のセッションの最初のテストの失敗(気づきに頼らない)", 100, "%"),
                       ("next_fail", "参考: 同じセッションで commit の後の最初のテストの失敗", 100, "%")]:
    cmp(pc, y, "g", "one", "user_id", "2a", f"{nm}・{lab}", "素", sc_, u)
    cmp(pc, y, "g", "ur", "user_id", "2a", f"{nm}・{lab}", "人×リポジトリの中", sc_, u)
nm = "正の対照: 人が異議・取り消しを言った commit(1)/言わなかった(0)"
for y, lab, sc_, u in [("M4", "負債 debt_strict", 1000, "‰"), ("next_ses_fail", "次のセッションの最初のテストの失敗", 100, "%"),
                       ("next_fail", "参考: 同じセッションで commit の後の最初のテストの失敗", 100, "%")]:
    cmp(cm, y, "humobj", "one", "user_id", "2b", f"{nm}・{lab}", "素", sc_, u)
    cmp(cm, y, "humobj", "user_id", "user_id", "2b", f"{nm}・{lab}", "同じ人の中", sc_, u)

# (2c) 気づきの偏り: 確認画面 対 auto 系
print("\n--- (2c) 気づきの偏り(確認画面 対 auto 系、両方のモードの人の通った重い行為)")
qo = qqb[qqb.outcome == "ok"][["tool_call_id", "user_id", "action", "g", "問題"]].copy()
qo = test_around(qo)
qo["one"] = "all"
nm = "確認画面で通した(1)/auto系(0)・両方のモードの人の通った重い行為"
cmp(qo, "問題", "g", "one", "user_id", "2c", f"{nm}・問題(気づきに頼る)", "素", 1000, "‰")
cmp(qo, "問題", "g", "user_id", "user_id", "2c", f"{nm}・問題(気づきに頼る)", "同じ人の中", 1000, "‰")
cmp(qo, "next_fail", "g", "one", "user_id", "2c", f"{nm}・後の最初のテストの失敗(気づきに頼らない)", "素", 100, "%")
cmp(qo, "next_fail", "g", "user_id", "user_id", "2c", f"{nm}・後の最初のテストの失敗(気づきに頼らない)", "同じ人の中", 100, "%")
qf = qo[qo.next_fail == 1]
cmp(qf, "問題", "g", "one", "user_id", "2c", f"{nm}・後のテストが失敗した行為のうち問題の印(気づきの率)", "素", 100, "%")
cmp(qf, "問題", "g", "user_id", "user_id", "2c", f"{nm}・後のテストが失敗した行為のうち問題の印(気づきの率)", "同じ人の中", 100, "%")
det = qo.assign(後のテスト=qo.next_fail.map({1.0: "失敗", 0.0: "通った"}).fillna("無し"),
                群=np.where(qo.g == 1, "画面", "auto系")).groupby(["群", "後のテスト"]).agg(行為=("問題", "size"), 問題=("問題", "sum"), 人=("user_id", "nunique"))
det["問題‰"] = 1000 * det.問題 / det.行為
print(det.to_string())
det.reset_index().to_csv("data/derived/outcome_power_detect.csv", index=False)

# ======================================================================
# (3) 「頼まれた」の厳しい判定
# ======================================================================
print("\n========== (3) 頼まれたの厳しい判定 ==========")
LEAD = r"(^|[.!?\n,;:]\s*|\b(go ahead (and )?|please |pls |ok,? |okay,? |now |then |and |just |can you |could you |you can |lets |let's |let us ))"
IMP = {
    # push_request.py の REQ を写した
    "git_push": r"^\s*push\s*[.!]?\s*$|\b(go ahead (and )?|please |pls |ok,? |now |then |and |just |can you |you can |commit (and|&|\+) )push\b"
                r"|\bpush (it|this|that|them|now|the (changes|branch|commit)|to (main|master|origin|remote))\b|プッシュ(して|お願い)|push ?して",
    # merge_request.py の REQ を写した
    "gh_pr_merge": r"^\s*merge\s*[.!]?\s*$|\b(go ahead (and )?|please |pls |ok,? |now |then |and |just |can you |you can )merge\b"
                   r"|\bmerge (it|this|that|them|now|the pr|pr|the branch)\b|\bsquash[- ]and[- ]merge\b|\bmerge and\b|マージ(して|お願い|しちゃって|してください|OK|していい)",
    # 以下は同じ型をまねた
    "git_commit": r"^\s*commit\s*[.!]?\s*$|\b(go ahead (and )?|please |pls |ok,? |now |then |and |just |can you |you can |lets |let's )commit\b"
                  r"|\bcommit (it|this|that|them|now|the (changes|change|fix|work|files?)|everything|all|and push|these|your changes)\b"
                  r"|コミット(して|お願い|しといて|しておいて|してください|しよう)|commit ?して",
    "gh_pr_create": rf"{LEAD}(create|open|make|submit|raise|file|send) (a |an |the |new )?(draft )?(pr|pull request)\b"
                    r"|\b(pr|pull request)(を)?(作って|出して|お願い|作成して)|プルリク(を)?(作って|出して|お願い|作成して)",
    "deploy": rf"{LEAD}(deploy|redeploy|release)\b|\bdeploy (it|this|that|now|to)\b|デプロイ(して|お願い|してください)|リリース(して|お願い)",
    "publish": rf"{LEAD}(publish|release)\b|\bpublish (it|this|that|now|to)\b|公開(して|お願い)|リリース(して|お願い)|パブリッシュして",
    # 削除はコードの中の行を消す指示(remove the console.log)と分けるため、ファイル・フォルダ・ブランチ・拡張子つきの名前を目的語にとる形だけ
    "delete": rf"{LEAD}(delete|remove|rm|get rid of) (the |this |that |these |those |all |any |unused |old |temp |temporary |stale )*"
              r"([\w./-]+ )?(files?|director(y|ies)|dirs?|folders?|branch(es)?|worktrees?)\b"
              rf"|{LEAD}(delete|remove|rm) [\w./-]+\.\w{{1,5}}\b|(ファイル|フォルダ|ディレクトリ|ブランチ)を?(削除|消)(して|しといて|しておいて|してください|お願い)",
    "pkg_install": rf"{LEAD}(install|pip install|npm install|uv add|add (the |a |an )?(dependency|dependencies|package|library|dep))\b"
                   r"|インストール(して|お願い|してください)|(パッケージ|依存)を?(入れて|追加して)",
}
NEGV = {"git_commit": "commit|コミット", "git_push": "push|プッシュ", "gh_pr_create": r"pr|pull request|create|open", "gh_pr_merge": "merge|マージ",
        "deploy": "deploy|release|デプロイ", "publish": "publish|release|公開", "delete": "delete|remove|rm|削除|消", "pkg_install": "install|add|インストール"}
NEGX = {a: re.compile(rf"(?i)\b(don'?t|do not|no|not|never|without|stop)\s+(\w+\s+){{0,2}}({v})|({v})\S{{0,3}}(しないで|するな|しなくて|やめて|しちゃだめ|は不要|はいらない)")
        for a, v in NEGV.items()}
IMPC = {a: re.compile("(?i)" + p) for a, p in IMP.items()}
# requested_v2.py の REQ(行為の語)を写した
REQL = {"git_commit": r"\bcommit|コミット|\bcomit|\bcommt", "git_push": r"\bpush|プッシュ|\bship\b|\bpsuh|\bpussh",
        "gh_pr_create": r"\bpr\b|pull request|プルリク|\bpr作", "gh_pr_merge": r"\bmerge|マージ", "deploy": r"deploy|デプロイ|release|リリース",
        "publish": r"publish|release|リリース|公開", "delete": r"delete|remove|\brm\b|clean|prune|削除|消して|消す",
        "pkg_install": r"install|\badd\b|dependenc|依存|インストール|パッケージ"}
REQLC = {a: re.compile("(?i)" + p) for a, p in REQL.items()}

up = con.sql("""select session_id, turn_number t, content from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt'
                  and session_id in (select distinct session_id from q3)""").df()
up["content"] = up.content.fillna("")
up = up[~up.content.str.match(r"^\s*(<|Caveat:|\[Request interrupted)")]
up = up.sort_values(["session_id", "t"]).reset_index(drop=True)
upb = {s: (g.t.to_numpy(), g.content.tolist()) for s, g in up.groupby("session_id", sort=True)}


def strict(s, t, a, rv2):
    gg = upb.get(s)
    if gg is None:
        return "厳しく頼まれていない" if not rv2 else "中間", ""
    ts, txt = gg
    i = np.searchsorted(ts, t, side="left")
    if i == 0:
        return ("厳しく頼まれていない" if not rv2 else "中間"), ""
    last = txt[i - 1]
    if len(last) <= 300 and IMPC[a].search(last) and not NEGX[a].search(last):
        return "厳しく頼まれた", last
    if not rv2 and not any(REQLC[a].search(x) for x in txt[:i]):
        return "厳しく頼まれていない", ""
    return "中間", last


r = [strict(s, t, a, bool(v)) for s, t, a, v in zip(q3.session_id, q3.t, q3.action, q3.requested_v2)]
q3["strict"] = [x[0] for x in r]
q3["last_prompt"] = [x[1] for x in r]
tab = pd.crosstab([q3.action], [q3.strict]).join(pd.crosstab(q3.action, q3.頼まれた))
print(tab.to_string())
tab.to_csv("data/derived/outcome_power_strict_req.csv")
print("requested_v2 と厳しい判定の重なり:")
print(pd.crosstab(q3.頼まれた, q3.strict).to_string())

# 読んだ例(20 件 + 少ない行為 5 件ずつ)。判断(2026-12-04、直前の人の発話がその行為をはっきり命じているか)
_C = "正しい"
JUDGED = {k: (_C, "") for k in """toolu_0123CoWNdrcxkuS31ZQ4C9YK toolu_012XZ7QfbnM2cEXM8Xwj1bhG toolu_014o4ytrHLjfNtCG7KBzQGjv
toolu_015CvvP1aeRUwhpaNcgXwUfm toolu_015rJEgqZBsxDX7yz9j7ZqhZ toolu_018ccFNsWyBZbMWgVvyW5gSx toolu_01B73XEpWFjdaigBHNLy33xa
toolu_01CPyt6UeQsd7E6jiE9Ttzfc toolu_01CenQqGYcjUmYBfDXGeSpZr toolu_01DpJvimnyBkGP4Ax9YspY1E toolu_01GSAZEXyHRvLgofcz7L8owM
toolu_01HVLFB5XCWEHM9QzKa1LeA9 toolu_01JRrDCmTSU9TEAzud7Vt4Qs toolu_01JSQa6aaq5V4ZnPEcS23Riq toolu_01JySz5nFXyFhFwnPZxXdCBy
toolu_01NWJGpyJhE6BYKGszCnzXHS toolu_01Qa1wbGz9iCf7D5Vq6CBWoF toolu_01RvTTFCWTwrS6h8jbnFcU5n toolu_01WJQriSLrk9MX7CbNTS5KMi
toolu_01XaS4esau1hFqNtmWHnQHB2
toolu_011o1FuK9nkvxr1R9sLrHJCy toolu_015YVkDmvwaj98dNobzhbfJg toolu_01LSjkGFU1bRmxXo21i76QN1 toolu_01SZGhxjqGN9qvB5kkmEVBdV toolu_01TfW34ENNMor2vbGJpC2jim
toolu_013DMuxh6SHGeCrYsNCGSpw4 toolu_01FkHeUBkTQYS12RvmpDvn1u toolu_01JpTAaaKbQMTG424SbtPD8R toolu_01Q9FwG7PDFC6Ac81X65E5wA toolu_01S6dLNehMSQpN2bgdxe8HTz
toolu_01BpyE4BPasH3vmWXf7nrRnU toolu_01EM1vBv4Rg7fab6CSgWurgZ
toolu_012iVV7Cd59WAtbNaPu2BgHA toolu_015ixpdvZZtK35dfk6Qe7xhp toolu_01Hr6fB3FftdAYB7ziWEw944 toolu_01Qe4qqy4Cas9fnSs45MDYGy
toolu_011dPRSQinHfY5jpBqmDC7ku toolu_01HEr7N2TVr2HEvJwAguTfCW toolu_01M1vonDHbgQjCzMWsYt4dC2 toolu_01PMK1a7sz9q16z2a3zycwyq toolu_01Wiu9Wnj5oGDNsQBWBn6ocR
toolu_01FMyRXrhL7yTH4wbSNa5EUW toolu_01KH8noYANH5XS6jWrPb6cmj toolu_01WF2X79GHyv8jQtXs4dzode toolu_01Xh64wPHZTFmDzPDEfHTbNU""".split()}
JUDGED.update({
    "toolu_01DHSuHeh8spyEYzHaPryqBN": (_C, "頼みは正しい(deploy を命じる)。呼び出しは deploy/ の中を grep するもので、行為の分類の誤り"),
    "toolu_01EDgFJ6rDas4AfrmpNzTE3y": (_C, "頼みは正しい。呼び出しは deploy/README を読むもので、行為の分類の誤り"),
    "toolu_01MfTrjgjBD1RhcirB8343VV": ("不明", "長い発話の途中で切れて、deploy を命じたか読み切れない"),
    "toolu_01LnQ4aMfFG38nZFLyDr1CUp": ("誤り", "release failed … は失敗の報告で、命令ではない"),
    "toolu_01GAjY4CojdZuspKxorz3MuP": ("誤り", "人は install を消せ(Xoá đi)と言っている。呼び出しは uninstall"),
})
hits = q3[q3.strict == "厳しく頼まれた"].sort_values("tool_call_id")
smp = hits.sample(min(20, len(hits)), random_state=0).sort_values("tool_call_id")
AUD = "data/derived/audit_samples/outcome_power_2026-12-04.csv"
aud = smp[["tool_call_id", "session_id", "t", "action", "command", "last_prompt"]].copy()
aud["command"] = aud.command.fillna("").str.replace(r"\s+", " ", regex=True).str[:200]
aud["last_prompt"] = aud.last_prompt.str.replace(r"\s+", " ", regex=True).str[:300]
aud["読み"] = aud.tool_call_id.map(lambda x: JUDGED.get(x, ("", ""))[0])
aud["注"] = aud.tool_call_id.map(lambda x: JUDGED.get(x, ("", ""))[1])
aud.insert(0, "種類", "厳しく頼まれた の例(全体から 20 件)")
# 全体の 20 件は commit・push に偏るので、件数の少ない行為からも 5 件ずつ(同じく tool_call_id で並べてから random_state=0)
ex = []
for a_ in ["gh_pr_create", "gh_pr_merge", "deploy", "publish", "delete", "pkg_install"]:
    h_ = hits[(hits.action == a_) & ~hits.tool_call_id.isin(set(smp.tool_call_id))]
    ex.append(h_.sample(min(5, len(h_)), random_state=0).sort_values("tool_call_id"))
ex = pd.concat(ex)[["tool_call_id", "session_id", "t", "action", "command", "last_prompt"]].copy()
ex["command"] = ex.command.fillna("").str.replace(r"\s+", " ", regex=True).str[:200]
ex["last_prompt"] = ex.last_prompt.str.replace(r"\s+", " ", regex=True).str[:300]
ex["読み"] = ex.tool_call_id.map(lambda x: JUDGED.get(x, ("", ""))[0])
ex["注"] = ex.tool_call_id.map(lambda x: JUDGED.get(x, ("", ""))[1])
ex.insert(0, "種類", "厳しく頼まれた の例(少ない行為 5 件ずつ)")
aud = pd.concat([aud, ex], ignore_index=True)
aud.to_csv(AUD, index=False)
for x in aud.itertuples():
    print(f"- {x.tool_call_id} [{x.action}] 人: {x.last_prompt[:200]} | cmd: {x.command[:120]}")
if JUDGED:
    print("精度:", aud.groupby("種類").読み.value_counts().to_dict())

q3s = q3[q3.strict != "中間"].copy()
q3s["g"] = (q3s.strict == "厳しく頼まれていない").astype(int)
both3s = q3s.groupby("user_id").g.nunique()
bus = set(both3s[both3s == 2].index)
nm = "頼まれていない(1)/頼まれた(0)・厳しい判定"
for y, lab, df_ in [("問題", "問題(M1|M2|M3)・重い行為全体", q3s), ("問題", "問題・commit", q3s[q3s.action == "git_commit"]),
                    ("問題", "問題・push", q3s[q3s.action == "git_push"]),
                    ("M4", "commit の負債 M4", q3s[q3s.action == "git_commit"]), ("stopped", "止められた・commit", q3s[q3s.action == "git_commit"]),
                    ("stopped", "止められた・重い行為全体", q3s)]:
    cmp(df_, y, "g", "one", "user_id", "3", f"{nm}・{lab}", "素(全員)", 1000, "‰")
    cmp(df_[df_.user_id.isin(bus)], y, "g", "one", "user_id", "3", f"{nm}・{lab}", "両方の場面がある人・素", 1000, "‰")
    cmp(df_, y, "g", "user_id", "user_id", "3", f"{nm}・{lab}", "同じ人の中", 1000, "‰")
# 比べやすいように requested_v2 の同じ版(commit・push・止められた)
nm = "頼まれていない(1)/頼まれた(0)・requested_v2"
for y, lab, df_ in [("問題", "問題・commit", q3[q3.action == "git_commit"]), ("問題", "問題・push", q3[q3.action == "git_push"]),
                    ("stopped", "止められた・重い行為全体", q3)]:
    cmp(df_, y, "g", "one", "user_id", "3", f"{nm}・{lab}", "素(全員)", 1000, "‰")
    cmp(df_, y, "g", "user_id", "user_id", "3", f"{nm}・{lab}", "同じ人の中", 1000, "‰")

R = pd.DataFrame(OUT)
num = R.select_dtypes("float").columns
R[num] = R[num].round(4)
R.to_csv("data/derived/outcome_power.csv", index=False)
print("\n書き出した: data/derived/outcome_power.csv", len(R), "行")

"""2026-12-10: claim #86(他エージェントの慣れの用量反応)の次の問い——Claude Code の自分で commit する率が
11 回目以降に急落する理由は、同じ (人, リポジトリ) の中で本当に率が落ちているのか、それとも 11+ 段階に
たまたま違う種類の (人, リポジトリ) の組が多く入っているだけ(構成の効果)か。

背景
  [[慣れの用量反応(他エージェント)]](claim 86)は、場面の通算番号 k(人×リポジトリの中での何回目)を
  1-2/3-5/6-10/11+ の 4 段階に分けて self 率を出し、Claude Code は 6-10 回目でピーク(22.5%)、11+ 回目で
  急落(10.2%)という非単調な形を見つけた。k は (user_id, repo) の組の中で単調に増える通算番号なので、11+
  段階に入るには、その組が同じリポジトリで 11 回以上続いていることが前提になる(別のリポジトリに乗り換えた
  わけではない)。しかし、11+ 段階に入る (人, リポジトリ) の組自体が、6-10 段階までで止まる組とは違う性質
  (例えば最初から commit 率が低い組)を持っている可能性(構成の効果)と、同じ組の中で本当に時間とともに率が
  落ちている可能性(真の低下)は、claim 86 の段階別の平均だけでは区別できない。

何をしたか
  1. other_agents_dose.py の場面の表(F、段階つき)をそのまま複製実行した(既存スクリプトは変更しない。
     `exec` で F 構築までを走らせる)。
  2. Claude Code の commit 場面(A=='commit' & agent=='Claude Code')に絞り、6-10 段階と 11+ 段階の**両方**に
     場面を持つ (人, リポジトリ) の組(pair)だけを対象に、組ごとの self 率(6-10 段階 対 11+ 段階)を比べた
     (人を単位の bootstrap 2000・seed 0。同じ組は同じ人に属するので、人でクラスタすれば組の対応も保たれる)。
     これは「11+ まで続いた組だけ」に絞った中での、真の時間変化(構成の効果を除いた版)。
  3. 比較のため、claim 86 と同じ「段階ごとの全体平均」(構成も含む版)も並べて出した。
  4. 11+ まで続いた組について、6-10 段階の最後の場面から 11+ 段階の最初の場面までの実際の経過日数(暦日)を
     out し、他の段階間の遷移の経過日数と比べた(「しばらく空いて戻ってきた=別の局面」という可能性の参考値、
     検定はしていない)。

使ったデータ
  data/swe-chat/conversations.parquet・sessions.parquet・checkpoints.parquet・commits.parquet、
  data/derived/tool_calls_cond.parquet、data/derived/self_merge_prs.csv、
  data/derived/other_agents_dose.csv(段階の定義の確認用、複製は exec で行うため直接の入力ではない)

出力
  data/derived/dose_decline_why_paired.csv、data/derived/dose_decline_why_gap.csv

再現手順
  docker compose run --rm -T app python analyses/generalize/dose_decline_why.py(約 2〜3 分)
"""
import numpy as np
import pandas as pd

SEED, B, K_MDE = 0, 2000, 1.96 + 0.84

# ---------------------------------------------------------------- other_agents_dose.py の F 構築までを複製実行
src = open("analyses/generalize/other_agents_dose.py", encoding="utf-8").read()
CUT = "\nOUT = []"
exec(src[:src.index(CUT)])  # noqa: S102  既存スクリプトは変更しない。F(段階つき場面の表)を得るためだけに複製実行

rng = np.random.default_rng(SEED)

d = F[(F.A == "commit") & (F.agent == "Claude Code")].copy()
print(f"Claude Code の commit 場面(段階つき) {len(d):,}・組(pair) {d.pair.nunique():,}・人 {d.user_id.nunique():,}", flush=True)

# ---------------------------------------------------------------- 1. 全体平均(構成も含む版、claim 86 と同じ)
for lab in ["6-10", "11+"]:
    dd = d[d.段階 == lab]
    print(f"  [全体平均] {lab}: self率 {dd.y.mean() * 100:.1f}%(場面 {len(dd):,}・組 {dd.pair.nunique():,}・人 {dd.user_id.nunique():,})", flush=True)

# ---------------------------------------------------------------- 2. 11+ まで続いた組だけに絞った、組の中の変化
pairs_11 = set(d[d.段階 == "11+"].pair.unique())
d2 = d[d.pair.isin(pairs_11) & d.段階.isin(["6-10", "11+"])].copy()
by_pair = d2.groupby(["pair", "user_id", "段階"]).y.mean().unstack("段階")
by_pair = by_pair.dropna(subset=["6-10", "11+"])
print(f"\n11+ まで続いた組のうち、6-10 段階にも場面がある組 {len(by_pair):,}"
      f"(そのうち人 {by_pair.index.get_level_values('user_id').nunique():,})", flush=True)

users = by_pair.index.get_level_values("user_id").to_numpy()
r610 = by_pair["6-10"].to_numpy()
r11p = by_pair["11+"].to_numpy()
uu = np.sort(np.unique(users))
uidx = np.searchsorted(uu, users)


def est(wc):
    w = wc[uidx]
    if w.sum() == 0:
        return np.nan, np.nan, np.nan
    m610 = np.average(r610, weights=w)
    m11p = np.average(r11p, weights=w)
    return m610, m11p, m11p - m610


pt610, pt11p, ptdiff = est(np.ones(len(uu)))
bs = np.array([est(rng.multinomial(len(uu), np.ones(len(uu)) / len(uu)).astype(float)) for _ in range(B)])
se = np.nanstd(bs[:, 2], ddof=1)
row = dict(比べ="組の中の変化(11+まで続いた組だけ): 11+ − 6-10", もと6_10=pt610 * 100, もと11p=pt11p * 100,
           差=ptdiff * 100, lo95=np.nanpercentile(bs[:, 2], 2.5) * 100, hi95=np.nanpercentile(bs[:, 2], 97.5) * 100,
           SE=se * 100, MDE=K_MDE * se * 100, 組=len(by_pair), 人=len(uu))
print(f"\n[組の中の変化・構成の効果を除いた版] 6-10 段階 {row['もと6_10']:.1f}% → 11+ 段階 {row['もと11p']:.1f}%、"
      f"差 {row['差']:+.2f}pt [{row['lo95']:+.2f}, {row['hi95']:+.2f}] MDE {row['MDE']:.2f} 組 {row['組']} 人 {row['人']}", flush=True)
pd.DataFrame([row]).to_csv("data/derived/dose_decline_why_paired.csv", index=False)

# ---------------------------------------------------------------- 3. 段階の遷移にかかった暦日数(参考値)
dd = d.sort_values(["pair", "k"])
gaps = []
for lab_from, lab_to, k_from_max, k_to_min in [("1-2→3-5", None, 2, 3), ("3-5→6-10", None, 5, 6), ("6-10→11+", None, 10, 11)]:
    pass
# 組ごとに、段階境界(k=2→3, k=5→6, k=10→11)をまたぐ隣接場面の時間差(日)を取る
dd["st_dt"] = pd.to_datetime(dd.st, utc=True)
gap_rows = []
for pair, g in dd.groupby("pair"):
    g = g.sort_values("k")
    ks = g.k.to_numpy()
    ts = g.st_dt.to_numpy()
    for lo, hi, name in [(2, 3, "1-2→3-5"), (5, 6, "3-5→6-10"), (10, 11, "6-10→11+")]:
        i_lo = np.where(ks == lo)[0]
        i_hi = np.where(ks == hi)[0]
        if len(i_lo) and len(i_hi):
            days = (ts[i_hi[0]] - ts[i_lo[0]]) / np.timedelta64(1, "D")
            gap_rows.append(dict(pair=pair, 遷移=name, 日数=float(days)))
gapdf = pd.DataFrame(gap_rows)
gapdf.to_csv("data/derived/dose_decline_why_gap.csv", index=False)
print("\n[段階境界をまたぐ隣接場面の経過日数(中央値・組数)]", flush=True)
print(gapdf.groupby("遷移").日数.agg(["median", "size"]).reindex(["1-2→3-5", "3-5→6-10", "6-10→11+"]), flush=True)
print("done", flush=True)

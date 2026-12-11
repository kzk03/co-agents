"""2026-12-10: claims #81〜84(本物の GitHub CI 結果)の基盤そのものを検証する正の対照。

背景
  claims #81〜84 は、「テストが落ちたまま commit」「人の介入」「確認画面」「merge の型」のどれも、本物の
  GitHub CI 結果(check-runs)と結びつくかを確かめ、すべて「決められない」(または交絡で説明できる)という
  結果になった。これが「人のやり方とコードの質は本当に結びつきが弱い」のか、それとも「CI のデータ自体に
  信号が無く、何を比べても差が出ない」のかを区別するため、**差が出るはずの素直な正の対照**を 1 本確かめる:
  commit の大きさ(変更ファイル数・変更行数)が大きいほど、実際の CI は落ちやすいか。

何をしたか
  claims #81〜84 で既に GitHub の check-runs API から取得済みの CI 結果(data/derived/ci_posctrl_cmp.csv・
  ci_oversight_cmp.csv・ci_screen_mode_cmp.csv・ci_merge_type_cmp.csv)を (repo_id, sha) で重複を畳んで
  1 つに合わせた(新しい GitHub API 呼び出しは無し)。
  commit の大きさは、git commit の tool_result に出る git 標準の統計行(`N files changed, M insertions(+),
  K deletions(-)`)を正規表現で抜いた(ci_posctrl_size.py と同じ抽出。抽出元の SQL には
  `order by session_id, turn_number, tool_call_id` を付け、行の並びを決定的にした)。
  ファイル数を人を単位にクラスタした 3 分位(小/中/大)に分け、CI 失敗率(conclusion='failure' のみ)の差を
  大 対 小・大 対 中・中 対 小 で、人を単位の bootstrap 2000・seed 0 で比べた(MDE も出した)。
  変更行数(挿入+削除)でも同じ比べをした。

使ったデータ
  data/derived/ci_posctrl_cmp.csv・ci_oversight_cmp.csv・ci_screen_mode_cmp.csv・ci_merge_type_cmp.csv
  (キャッシュ再利用、新しい GitHub API 呼び出しは無し)、
  data/derived/tool_calls_cond.parquet、data/swe-chat/conversations.parquet(tool_result)

出力
  data/derived/ci_size_posctrl_cmp.csv

再現手順
  docker compose run --rm -T app python analyses/outcome_validation/ci_size_posctrl.py(数分、新しい API 呼び出し無し)
"""
import re

import duckdb
import numpy as np
import pandas as pd

SEED, B, K_MDE = 0, 2000, 1.96 + 0.84
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
OUT = []

SHA_RE = re.compile(r"\[\S+\s+([0-9a-f]{7,40})\]")
STAT_RE = re.compile(r"(\d+) files? changed(?:, (\d+) insertions?\(\+\))?(?:, (\d+) deletions?\(-\))?")


def cmp(d, y, g, stratum, cluster, name, scale=100.0, unit="%"):
    """claims #81〜84 系の cmp をそのまま複製(return_signal_busy.py / ci_posctrl_size.py と同じ)。"""
    d = d[d[y].notna() & d[g].notna() & d[stratum].notna() & d[cluster].notna()].copy()
    if stratum == cluster:
        d = d.copy()
        d["_s"] = d[stratum]
        stratum = "_s"
    d = d.sort_values([cluster, stratum, g])
    a = d.groupby([cluster, stratum, g])[y].agg(["size", "sum"]).reset_index()
    if a.empty:
        print(f"  {name}: 件数が足りないので出さない", flush=True)
        return None
    used0 = a.groupby(stratum)[g].transform("nunique") == 2
    if a.loc[used0 & (a[g].astype(int) == 1), "size"].sum() < 10 or \
       a.loc[used0 & (a[g].astype(int) == 0), "size"].sum() < 10:
        print(f"  {name}: 件数が足りないので出さない", flush=True)
        return None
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
        return (float((ww * (s1[okk] / n1[okk] - s0[okk] / n0[okk])).sum() / ww.sum()),
                float((ww * (s0[okk] / n0[okk])).sum() / ww.sum()))

    pt, base = est(np.ones(nC))
    if not np.isfinite(pt):
        print(f"  {name}: 層が足りないので出さない", flush=True)
        return None
    bs = np.array([est(rng.multinomial(nC, np.ones(nC) / nC).astype(float)) for _ in range(B)])
    bd = bs[:, 0][~np.isnan(bs[:, 0])]
    se = bd.std(ddof=1)
    au = a[used0]
    row = dict(比べ=name, n_1=int(au[au[g].astype(int) == 1]["size"].sum()), n_0=int(au[au[g].astype(int) == 0]["size"].sum()),
               人=int(a.loc[used0, cluster].nunique()), もとの率=base * scale, 差=pt * scale,
               lo95=np.percentile(bd, 2.5) * scale, hi95=np.percentile(bd, 97.5) * scale,
               比=1 + pt / base if base > 0 else np.nan, SE=se * scale, MDE=K_MDE * se * scale)
    OUT.append(row)
    print(f"  {name}: もと {row['もとの率']:.2f}{unit} 差 {row['差']:+.2f} [{row['lo95']:+.2f}, {row['hi95']:+.2f}] "
          f"比 {row['比']:.2f} MDE {row['MDE']:.2f} n {row['n_1']}/{row['n_0']} 人 {row['人']}", flush=True)
    return row


# ---------------------------------------------------------------- 1. 既存の CI 結果を 1 つに合わせる
files_cols = {
    "ci_posctrl_cmp.csv": "ci_fail__failureのみ",
    "ci_oversight_cmp.csv": "ci_fail",
    "ci_screen_mode_cmp.csv": "ci_fail",
    "ci_merge_type_cmp.csv": "ci_fail",
}
frames = []
for fn, col in files_cols.items():
    df = pd.read_csv(f"data/derived/{fn}")
    df = df[df.n_checks > 0][["repo_id", "sha", "user_id", col]].rename(columns={col: "ci_fail"})
    frames.append(df)
all_ci = pd.concat(frames, ignore_index=True)
before = len(all_ci)
all_ci = all_ci.sort_values(["repo_id", "sha"]).drop_duplicates(["repo_id", "sha"], keep="first")
print(f"CI 結果つき commit(4 ファイル合算 {before:,} 行 → 重複を畳んで {len(all_ci):,} 件)", flush=True)

# ---------------------------------------------------------------- 2. commit の大きさを抽出(決定的な順序)
c = con.sql("""select t.tool_call_id, t.session_id, t.user_id, t.repo_id, t.turn_number, r.content
               from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                 on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
               where t.action = 'git_commit' and not t.is_entireio and t.outcome = 'ok'
               order by t.session_id, t.turn_number, t.tool_call_id""").df()
c["sha"] = c.content.map(lambda s: m.group(1) if (m := SHA_RE.search(s or "")) else None)
m = c.content.map(lambda s: STAT_RE.search(s or ""))
c["n_files"] = [int(x.group(1)) if x else None for x in m]
c["n_ins"] = [int(x.group(2)) if x and x.group(2) else (0 if x else None) for x in m]
c["n_del"] = [int(x.group(3)) if x and x.group(3) else (0 if x else None) for x in m]
c["n_lines"] = c.n_ins + c.n_del
c = c[c.sha.notna() & c.n_files.notna() & c.repo_id.notna()][["repo_id", "sha", "n_files", "n_lines"]].copy()
c = c.drop_duplicates(["repo_id", "sha"], keep="first")
print(f"大きさが取れた commit {len(c):,}", flush=True)

# ---------------------------------------------------------------- 3. 結合して 3 分位に分ける
joined = all_ci.merge(c, on=["repo_id", "sha"], how="inner")
print(f"CI 結果 × 大きさ が結びついた commit {len(joined):,}・人 {joined.user_id.nunique()}", flush=True)
joined["files_tier"] = pd.qcut(joined.n_files.rank(method="first"), 3, labels=["小", "中", "大"])
joined["lines_tier"] = pd.qcut(joined.n_lines.rank(method="first"), 3, labels=["小", "中", "大"])
print(joined.groupby("files_tier", observed=True).n_files.agg(["min", "max", "size"]), flush=True)

print("\n=== ファイル数の3分位: CI失敗率の差 ===", flush=True)
for a_, b_ in (("大", "小"), ("大", "中"), ("中", "小")):
    sub = joined[joined.files_tier.isin([a_, b_])].copy()
    sub["g"] = (sub.files_tier == a_).astype(int)
    sub["st"] = "全体"
    cmp(sub, "ci_fail", "g", "st", "user_id", f"ファイル数 {a_} 対 {b_}")

print("\n=== 変更行数の3分位: CI失敗率の差 ===", flush=True)
for a_, b_ in (("大", "小"), ("大", "中"), ("中", "小")):
    sub = joined[joined.lines_tier.isin([a_, b_])].copy()
    sub["g"] = (sub.lines_tier == a_).astype(int)
    sub["st"] = "全体"
    cmp(sub, "ci_fail", "g", "st", "user_id", f"変更行数 {a_} 対 {b_}")

pd.DataFrame(OUT).to_csv("data/derived/ci_size_posctrl_cmp.csv", index=False)
print("done", flush=True)

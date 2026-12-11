"""2026-12-10: 主張 81(「テストが落ちたまま commit」の方が本物の CI 失敗率がむしろ低い)の、逆向きの差の理由を探る。

背景
  [[正の対照を本物の CI 結果で確かめ直す]](主張 81)は、直前のテストが失敗していた commit の方が、通ってから
  commit した場合より実際の GitHub CI 失敗率が低い(差 −12.81pt [−22.04, −0.53])という、仮説と逆向きの結果を
  示した。考えられる説明の 1 つ: テストが失敗した直後の commit は、失敗した部分を避けた小さく安全な変更に
  限られがちで、テストが通ってからの commit の方がより大きく踏み込んだ変更をしている。これを commit の大きさ
  (変更したファイル数・行数)で確かめる。

何をしたか
  git commit の tool_result には、git 標準の統計行(`N files changed, M insertions(+), K deletions(-)`)が出る。
  これを正規表現で抜き、ci_posctrl.py がすでに取得した本物の CI 結果(data/derived/ci_posctrl_cmp.csv、repo_id・sha・
  tested_fail・ci_fail つき)に repo_id・sha で結びつけた(新しい API 呼び出しは無し、既存のキャッシュを再利用)。
  (a) tested_fail=True 対 False で、ファイル数・変更行数(挿入+削除)の差を比べた(全体の母集団、人を単位の
      bootstrap 2000・seed 0)。
  (b) 主張 81 の CI サンプル内でも同じ比べをし、commit の大きさをそろえると CI 失敗率の逆転が小さくなるかを見た
      (大きさの中央値でそろえた層別、小さい/大きい 2 層)。

使ったデータ
  data/derived/tool_calls_cond.parquet、data/swe-chat/conversations.parquet(tool_result)、
  data/derived/ci_posctrl_cmp.csv(キャッシュ再利用、新しい GitHub API 呼び出しは無し)

出力
  data/derived/ci_posctrl_size_cmp.csv

再現手順
  docker compose run --rm -T app python analyses/outcome/ci_posctrl_size.py(数分)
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

FAIL_RE = (r"(?m)^\s*Exit code [1-9]|\bFAIL(ED|URE)?\b|\b[1-9]\d* (failed|failing|failures?|errors?)\b|error TS\d+|^\s*error(\[\w+\])?:"
           r"|npm ERR!|ERR_PNPM|Traceback \(most recent|BUILD FAILED|_exit=[1-9]|exit (code|status):? [1-9]|^\s*panic:|ERROR task failed")
SHA_RE = re.compile(r"\[\S+\s+([0-9a-f]{7,40})\]")
STAT_RE = re.compile(r"(\d+) files? changed(?:, (\d+) insertions?\(\+\))?(?:, (\d+) deletions?\(-\))?")


def cmp(d, y, g, stratum, cluster, name, scale=1.0, unit=""):
    """既存の cmp 系をそのまま写した(return_signal_busy.py と同じ)。"""
    d = d[d[y].notna() & d[g].notna() & d[stratum].notna() & d[cluster].notna()].copy()
    if stratum == cluster:
        d["_s"] = d[stratum]
        stratum = "_s"
    d = d.sort_values([cluster, stratum, g])
    a = d.groupby([cluster, stratum, g])[y].agg(["size", "sum"]).reset_index()
    if a.empty:
        return None
    used0 = a.groupby(stratum)[g].transform("nunique") == 2
    if a.loc[used0 & (a[g].astype(int) == 1), "size"].sum() < 20 or \
       a.loc[used0 & (a[g].astype(int) == 0), "size"].sum() < 20:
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
        return None
    bs = np.array([est(rng.multinomial(nC, np.ones(nC) / nC).astype(float)) for _ in range(B)])
    bd = bs[:, 0][~np.isnan(bs[:, 0])]
    se = bd.std(ddof=1)
    au = a[used0]
    row = dict(比べ=name, 尺度=unit,
               n_1=int(au[au[g].astype(int) == 1]["size"].sum()), n_0=int(au[au[g].astype(int) == 0]["size"].sum()),
               人=int(a.loc[used0, cluster].nunique()), 層=int(a.loc[used0, stratum].nunique()),
               もとの値=base * scale, 差=pt * scale, lo95=np.percentile(bd, 2.5) * scale, hi95=np.percentile(bd, 97.5) * scale,
               比=1 + pt / base if base > 0 else np.nan, SE=se * scale, MDE=K_MDE * se * scale)
    OUT.append(row)
    print(f"  {name}: もと {row['もとの値']:.3f}{unit} 差 {row['差']:+.3f} [{row['lo95']:+.3f}, {row['hi95']:+.3f}] "
          f"比 {row['比']:.2f} MDE {row['MDE']:.3f} 人 {row['人']}", flush=True)
    return row


# ---------------------------------------------------------------- 1. commit の大きさ(全体の母集団)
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
c = c[c.sha.notna() & c.n_files.notna() & c.repo_id.notna()].copy()
print(f"大きさが取れた commit {len(c):,}", flush=True)

tb = con.sql("""select t.session_id, t.turn_number, r.content
                from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                  on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
                where t.action = 'test_build' and not t.is_entireio and t.outcome = 'ok'""").df()
tb["fail"] = tb.content.fillna("").str.contains(FAIL_RE, regex=True)
tb_by_sess = {s: g[["turn_number", "fail"]].to_numpy() for s, g in tb.sort_values(["session_id", "turn_number"]).groupby("session_id")}


def last_test_fail(sid, tn):
    arr = tb_by_sess.get(sid)
    if arr is None:
        return None
    before = arr[arr[:, 0] < tn]
    return bool(before[-1, 1]) if len(before) else None


c["tested_fail"] = [last_test_fail(s, t) for s, t in zip(c.session_id, c.turn_number)]
c = c[c.tested_fail.notna()].copy()
c["tested_fail"] = c["tested_fail"].astype(bool)
c["g"] = c.tested_fail.astype(int)
c["st"] = "全体"
print(f"直前にテスト・ビルドがあった commit {len(c):,}(失敗 {int(c.tested_fail.sum())}・通った {int((~c.tested_fail).sum())})", flush=True)

print("\n=== (a) 全体の母集団での commit の大きさの差(失敗群 対 通過群) ===", flush=True)
cmp(c, "n_files", "g", "st", "user_id", "ファイル数(失敗群 対 通過群)")
cmp(c, "n_lines", "g", "st", "user_id", "変更行数、挿入+削除(失敗群 対 通過群)")

# ---------------------------------------------------------------- 2. 主張 81 の CI サンプルの中でも
ci_res = pd.read_csv("data/derived/ci_posctrl_cmp.csv")
ci_res = ci_res[ci_res.n_checks > 0].copy()
joined = ci_res.merge(c[["repo_id", "sha", "n_files", "n_lines"]], on=["repo_id", "sha"], how="left")
print(f"\nCI サンプルのうち大きさが結びついた commit {joined.n_files.notna().sum()} / {len(joined)}", flush=True)
joined["g2"] = joined.tested_fail.astype(int)
joined["st2"] = "全体"
print("\n=== (b) 主張 81 の CI サンプルの中での commit の大きさの差 ===", flush=True)
cmp(joined, "n_files", "g2", "st2", "user_id", "CI サンプル内・ファイル数(失敗群 対 通過群)")
cmp(joined, "n_lines", "g2", "st2", "user_id", "CI サンプル内・変更行数(失敗群 対 通過群)")

# ---------------------------------------------------------------- 3. 大きさでそろえたら CI 失敗率の逆転は小さくなるか
joined["size_tier"] = pd.qcut(joined.n_files.rank(method="first"), 2, labels=["小", "大"])
joined["y"] = joined["ci_fail__failureのみ"].astype(float)
print("\n=== (c) ファイル数の大小 2 層でそろえた CI 失敗率(失敗群 対 通過群) ===", flush=True)
cmp(joined, "y", "g2", "size_tier", "user_id", "大きさの大小でそろえた CI 失敗率", scale=100.0, unit="%")

pd.DataFrame(OUT).to_csv("data/derived/ci_posctrl_size_cmp.csv", index=False)
print("done", flush=True)

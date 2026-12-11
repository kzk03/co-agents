"""2026-12-10: claims #81〜85(ci_posctrl.py 系)の git_commit 抽出 join に見つかったバグを定量化し、
claim 85(commit の大きさの正の対照)が join を直しても結論が変わらないかを確かめる。

背景
  並行エージェント(ファイルの重要さ×本物の CI、claim 87)が、ci_posctrl.py・ci_oversight.py・
  ci_screen_mode.py・ci_merge_type.py が共通で使っている git_commit 抽出の join
  (`tool_calls_cond` と `conversations.parquet` を `tool_call_id` だけで結合、`session_id` を
  条件に含めていない)に水増しを見つけた。`tool_call_id` は一意ではない(プロジェクトの既知の注意点)ため、
  同じ tool_call_id が別のセッション・別の commit で再利用されていると、join 後に行が増え、場合によっては
  **別の commit の tool_result(別の内容・別の SHA)が誤って結びつく**。

何をしたか
  1. 元の join(tool_call_id だけ)と、直した join(tool_call_id + session_id)の両方で git_commit の
     tool_result を取り、行数の水増し・内容が食い違う tool_call_id の数を数えた。
  2. claims #81〜84 の実際のサンプル(ci_posctrl_sample.csv 等)のうち、内容が食い違う疑いのある
     tool_call_id を含む件数を数えた。
  3. 直した join で git_commit の SHA・commit の大きさ(ファイル数)を抜き直し、claims #81〜84 で既に
     取得済みの CI 結果(data/derived/ci_posctrl_cmp.csv 等、新しい API 呼び出し無し)と結びつけ直して、
     claim 85(ファイル数の 3 分位と CI 失敗率)を同じ比べ方(人を単位の bootstrap 2000・seed 0)でやり直した。

使ったデータ
  data/derived/tool_calls_cond.parquet、data/swe-chat/conversations.parquet、
  data/derived/ci_posctrl_cmp.csv・ci_oversight_cmp.csv・ci_screen_mode_cmp.csv・ci_merge_type_cmp.csv
  (キャッシュ再利用、新しい GitHub API 呼び出しは無し)

出力
  data/derived/ci_posctrl_join_fix_cmp.csv

再現手順
  docker compose run --rm -T app python analyses/outcome_validation/ci_posctrl_join_fix.py(数分)
"""
import re

import duckdb
import numpy as np
import pandas as pd

SEED, B, K_MDE = 0, 2000, 1.96 + 0.84
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

SHA_RE = re.compile(r"\[\S+\s+([0-9a-f]{7,40})\]")
STAT_RE = re.compile(r"(\d+) files? changed(?:, (\d+) insertions?\(\+\))?(?:, (\d+) deletions?\(-\))?")

# ---------------------------------------------------------------- 1. バグの定量化
t_count = con.sql("""select count(*) n from 'data/derived/tool_calls_cond.parquet'
                      where action = 'git_commit' and not is_entireio and outcome = 'ok'""").df().n[0]
j_buggy = con.sql("""select t.tool_call_id, r.content
                      from 'data/derived/tool_calls_cond.parquet' t
                      join 'data/swe-chat/conversations.parquet' r
                        on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
                      where t.action = 'git_commit' and not t.is_entireio and t.outcome = 'ok'""").df()
j_fixed = con.sql("""select t.tool_call_id, t.session_id, t.user_id, t.repo_id, t.turn_number, r.content
                      from 'data/derived/tool_calls_cond.parquet' t
                      join 'data/swe-chat/conversations.parquet' r
                        on r.tool_call_id = t.tool_call_id and r.session_id = t.session_id and r.turn_type = 'tool_result'
                      where t.action = 'git_commit' and not t.is_entireio and t.outcome = 'ok'
                      order by t.session_id, t.turn_number, t.tool_call_id, r.content""").df()
# 2026-12-10 追記: session_id を足しても、同じ (session_id, turn_number, tool_call_id) の組に対して
# 内容(content)が複数ある極小数のケースが残る(実際に 48 組で確認; DuckDB は並び替えキーが同じ行同士の
# 順序を保証しないため、content を order by に入れないと実行ごとに違う行が先頭に来て再現しなかった)。
# content まで order by に入れて並びを完全に決定的にした上で、(session_id, turn_number) ごとに
# 最初の 1 行だけ残す。
j_fixed = j_fixed.drop_duplicates(["session_id", "turn_number"], keep="first")
print(f"元の呼び出し数 {t_count:,}・元の join(tool_call_id のみ) {len(j_buggy):,}・"
      f"直した join(+session_id) {len(j_fixed):,}", flush=True)
dup = j_buggy.groupby("tool_call_id").size()
dupids = set(dup[dup > 1].index)
sub = j_buggy[j_buggy.tool_call_id.isin(dupids)]
diffids = set(sub.groupby("tool_call_id").content.nunique()[lambda s: s > 1].index)
print(f"重複する tool_call_id {len(dupids)}・うち内容が食い違うもの {len(diffids)}", flush=True)

for f in ["ci_posctrl_sample.csv", "ci_oversight_sample.csv", "ci_screen_mode_sample.csv", "ci_merge_type_sample.csv"]:
    try:
        s = pd.read_csv(f"data/derived/{f}")
    except FileNotFoundError:
        continue
    if "tool_call_id" in s.columns:
        print(f"  {f}: サンプル {len(s):,} 件中、内容食い違いの疑い {s.tool_call_id.isin(diffids).sum()} 件", flush=True)

# ---------------------------------------------------------------- 2. claim 85 を直した join でやり直す
j_fixed["sha"] = j_fixed.content.map(lambda s: m.group(1) if (m := SHA_RE.search(s or "")) else None)
m = j_fixed.content.map(lambda s: STAT_RE.search(s or ""))
j_fixed["n_files"] = [int(x.group(1)) if x else None for x in m]
c = j_fixed[j_fixed.sha.notna() & j_fixed.n_files.notna() & j_fixed.repo_id.notna()].copy()
print(f"\n直した抽出(SHA・大きさ両方) {len(c):,}", flush=True)

ci_tables = []
for f in ["ci_posctrl_cmp.csv", "ci_oversight_cmp.csv", "ci_screen_mode_cmp.csv", "ci_merge_type_cmp.csv"]:
    df = pd.read_csv(f"data/derived/{f}")
    col = [cc for cc in df.columns if "ci_fail" in cc and ("failure" in cc or cc == "ci_fail")]
    col = col[0] if col else "ci_fail"
    df = df[df.n_checks > 0][["repo_id", "sha", col]].rename(columns={col: "ci_fail"})
    ci_tables.append(df)
allci = pd.concat(ci_tables).drop_duplicates(["repo_id", "sha"])
joined = c.merge(allci, on=["repo_id", "sha"], how="inner")
joined["tercile"] = pd.qcut(joined.n_files.rank(method="first"), 3, labels=["小", "中", "大"])
joined["ci_fail"] = joined.ci_fail.astype(float)
print(f"大きさと CI 結果が両方取れた commit(直した join) {len(joined):,}・人 {joined.user_id.nunique()}", flush=True)


def cmp(d, y, g, cluster, name, scale=100.0):
    d = d[d[y].notna() & d[g].notna() & d[cluster].notna()].copy()
    ci = pd.factorize(d[cluster], sort=True)[0]
    gi = d[g].astype(int).to_numpy() == 1
    yv = d[y].to_numpy(float)
    nC = ci.max() + 1

    def est(wc):
        w = wc[ci]
        n1, s1 = (w[gi]).sum(), (w[gi] * yv[gi]).sum()
        n0, s0 = (w[~gi]).sum(), (w[~gi] * yv[~gi]).sum()
        if n1 == 0 or n0 == 0:
            return np.nan, np.nan
        return s1 / n1 - s0 / n0, s0 / n0

    pt, base = est(np.ones(nC))
    bs = np.array([est(rng.multinomial(nC, np.ones(nC) / nC).astype(float))[0] for _ in range(B)])
    se = np.nanstd(bs, ddof=1)
    row = dict(比べ=name, もとの率=base * scale, 差=pt * scale,
               lo95=np.nanpercentile(bs, 2.5) * scale, hi95=np.nanpercentile(bs, 97.5) * scale,
               MDE=K_MDE * se * scale, 人=int(d[cluster].nunique()))
    print(f"  {name}: もと {row['もとの率']:.2f}% 差 {row['差']:+.2f} [{row['lo95']:+.2f}, {row['hi95']:+.2f}] "
          f"MDE {row['MDE']:.2f} 人 {row['人']}", flush=True)
    return row


OUT = []
for g1, g0 in [("大", "小"), ("大", "中"), ("中", "小")]:
    sub = joined[joined.tercile.isin([g1, g0])].copy()
    sub["g"] = (sub.tercile == g1).astype(int)
    OUT.append(cmp(sub, "ci_fail", "g", "user_id", f"{g1} 対 {g0}(join を直した版)"))

pd.DataFrame(OUT).to_csv("data/derived/ci_posctrl_join_fix_cmp.csv", index=False)
print("done", flush=True)

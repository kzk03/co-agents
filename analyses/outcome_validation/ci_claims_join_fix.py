"""2026-12-10: claims #81〜84(ci_posctrl.py・ci_oversight.py・ci_screen_mode.py・ci_merge_type.py)自体に、
claim 85 で見つけた join バグ(行の水増し・曖昧な tool_call_id)がどれだけ効いているかを確かめる。

背景
  [[CI データ自体に信号があるかの土台確認]](主張 85)の頑健性確認で、ci_posctrl.py 系が共通で使う
  git_commit 抽出の join(`tool_calls_cond` と `conversations.parquet` を `tool_call_id` だけで結合、
  `session_id` を条件に含めていない)が、行を約 4% 水増しし、264 個の重複 tool_call_id のうち 41 個は
  本当に内容(content)が食い違うと分かった。claim 85 自体は join を直してやり直し、大 対 小は結論が変わらず、
  大 対 中の有意差は水増しの影響だった可能性が高いと確認した。claims #81〜84 自身はまだやり直していない
  (worklog の「自走の続き」に残っていた積み残し)。

何をしたか
  1. claim 85 の頑健性確認と同じ方法で、曖昧な tool_call_id の集合(同じ (session_id, tool_call_id) の組に
     対して conversations.parquet の content が複数ある組)を再計算した。
  2. claims #81〜84 の既存サンプル(ci_posctrl_sample.csv・ci_oversight_sample.csv・ci_screen_mode_sample.csv・
     ci_merge_type_sample.csv、どれも tool_call_id・repo_id・sha・群ラベルを持つ)から、曖昧な tool_call_id を
     含む行を特定し、対応する (repo_id, sha, user_id) を既存の CI 結果(ci_*_cmp.csv、新しい API 呼び出し無し)
     から除いた。
  3. 除いた後のデータで、各 claim の元のスクリプトと同じ比べ方(素の比べ・リポジトリでそろえた比べ、人を単位の
     bootstrap 2000・seed 0)をやり直し、台帳に載っている元の数字と比べた。
  4. claim 81(ci_posctrl.py)は元のスクリプトでは素の比べのみだったが、claim 82〜84 と同じリポジトリでそろえた
     版も合わせて出した(claim 81 の教訓を他の 3 つに適用したのと同じ比べ方にそろえるため)。claim 84(merge
     type)はリポジトリ単位の属性のため元から原理的にリポジトリでそろえられない(台帳にも明記済み)ので、
     素の比べのみ出す。

使ったデータ
  data/derived/ci_posctrl_sample.csv・ci_oversight_sample.csv・ci_screen_mode_sample.csv・ci_merge_type_sample.csv、
  data/derived/ci_posctrl_cmp.csv・ci_oversight_cmp.csv・ci_screen_mode_cmp.csv・ci_merge_type_cmp.csv
  (すべてキャッシュ再利用、新しい GitHub API 呼び出しは無し)、
  data/derived/tool_calls_cond.parquet、data/swe-chat/conversations.parquet(曖昧な tool_call_id の再計算用)

出力
  data/derived/ci_claims_join_fix_cmp.csv

再現手順
  docker compose run --rm -T app python analyses/outcome_validation/ci_claims_join_fix.py(数分、新しい API 呼び出し無し)
"""
import duckdb
import numpy as np
import pandas as pd

SEED, B, K_MDE = 0, 2000, 1.96 + 0.84
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

# ---------------------------------------------------------------- 1. 曖昧な tool_call_id を再計算(claim 85 と同じ)
j_buggy = con.sql("""select t.tool_call_id, r.content
                      from 'data/derived/tool_calls_cond.parquet' t
                      join 'data/swe-chat/conversations.parquet' r
                        on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
                      where t.action = 'git_commit' and not t.is_entireio and t.outcome = 'ok'""").df()
dup = j_buggy.groupby("tool_call_id").size()
dupids = set(dup[dup > 1].index)
sub = j_buggy[j_buggy.tool_call_id.isin(dupids)]
diffids = set(sub.groupby("tool_call_id").content.nunique()[lambda s: s > 1].index)
print(f"重複する tool_call_id {len(dupids)}・うち内容が食い違うもの(曖昧) {len(diffids)}", flush=True)


def cmp(d, y, g, stratum, cluster, name):
    """claims #81〜85 系の cmp をそのまま複製(ci_oversight.py 等と同じ)。"""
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
               人=int(a.loc[used0, cluster].nunique()), もとの率=base * 100, 差=pt * 100,
               lo95=np.percentile(bd, 2.5) * 100, hi95=np.percentile(bd, 97.5) * 100,
               比=1 + pt / base if base > 0 else np.nan, SE=se * 100, MDE=K_MDE * se * 100)
    print(f"  {name}: もと {row['もとの率']:.2f}% 差 {row['差']:+.2f} [{row['lo95']:+.2f}, {row['hi95']:+.2f}] "
          f"比 {row['比']:.2f} MDE {row['MDE']:.2f} n {row['n_1']}/{row['n_0']} 人 {row['人']}", flush=True)
    return row


OUT = []
# g1_val: g=1 に割り当てる値。元のスクリプトの比べの向き(claims #81〜84 の台帳の書き方)にそろえる。
CLAIMS = [
    ("ci_posctrl_sample.csv", "ci_posctrl_cmp.csv", "tested_fail", True, "ci_fail__failureのみ",
     "claim81 失敗群 対 通過群(tested_fail)", True),
    ("ci_oversight_sample.csv", "ci_oversight_cmp.csv", "had_veto", True, "ci_fail",
     "claim82 介入あり 対 無し(had_veto)", True),
    ("ci_screen_mode_sample.csv", "ci_screen_mode_cmp.csv", "grp", "screen", "ci_fail",
     "claim83 screen 対 auto", True),
    ("ci_merge_type_sample.csv", "ci_merge_type_cmp.csv", "grp", "持つ", "ci_fail",
     "claim84 持つ 対 任せる", False),
]

for samp_f, cmp_f, gcol, g1_val, ycol, label, do_repo in CLAIMS:
    print(f"\n=== {label} ===", flush=True)
    samp = pd.read_csv(f"data/derived/{samp_f}")
    cmp_df = pd.read_csv(f"data/derived/{cmp_f}")
    n_before = len(cmp_df)
    amb_keys = set(zip(samp.loc[samp.tool_call_id.isin(diffids), "repo_id"],
                        samp.loc[samp.tool_call_id.isin(diffids), "sha"],
                        samp.loc[samp.tool_call_id.isin(diffids), "user_id"]))
    print(f"  サンプル {len(samp):,} 件中、曖昧な tool_call_id を含む行 {len(amb_keys)} 件を除く", flush=True)
    keep = ~cmp_df.apply(lambda r: (r.repo_id, r.sha, r.user_id) in amb_keys, axis=1)
    cmp_fixed = cmp_df[keep].copy()
    print(f"  CI 結果つき commit: 元 {n_before:,} 件 → 曖昧な行を除いて {len(cmp_fixed):,} 件", flush=True)

    d = cmp_fixed[cmp_fixed.n_checks > 0].copy()
    d["g"] = (d[gcol] == g1_val).astype(int)
    d["st_all"] = "全体"
    d["ci_fail"] = d[ycol].astype(float)

    r1 = cmp(d, "ci_fail", "g", "st_all", "user_id", f"{label}(素・join 直した版)")
    if r1:
        OUT.append(r1)
    if do_repo:
        r2 = cmp(d, "ci_fail", "g", "repo_id", "user_id", f"{label}(リポジトリでそろえ・join 直した版)")
        if r2:
            OUT.append(r2)

pd.DataFrame(OUT).to_csv("data/derived/ci_claims_join_fix_cmp.csv", index=False)
print("\ndone", flush=True)

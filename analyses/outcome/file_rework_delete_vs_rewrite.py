"""[[ファイル単位の手戻り]] の次の問い: 手戻りを「消しただけ」(置き換え無し)と「書き換え」(同じ呼び出しで新しい行も足した)
に分けると、正の対照(テストが落ちたまま commit)で差が出るか。

背景
  AAA4(file_rework_validity.py)は 16 版(失敗の後・近さ・割合・ファイル単位 等)を試しても、正の対照で差を
  出す版が無かった。「消した行と書き換えられた行を分ける」はまだ試していなかった最後の切り口。
  仮説: 書き換え(すぐに別の内容に直された)はエージェントが気づいて直した「質の問題」に近く、消しただけ
  (置き換え無しで消えた、後で要らなくなった・移した等)は質と関係が薄いかもしれない。分けた方が正の対照で
  差が出るなら、「書き換え」だけを質の印として使う価値がある。

何をしたか
  (1) file_rework_items.parquet の「手戻り」(セッションをまたぐ手戻り、52,268 行)を、消した呼び出し(rem_call)が
      同じ呼び出しで新しい行も足していたか(その tool_call_id が、どこかの行の add_call としても出てくるか)で、
      書き換え(is_rewrite=True、91.6%)と消しただけ(is_rewrite=False、8.4%)に分ける。
  (2) file_rework_compare.py の (6) 正の対照の作り(テストが落ちたまま commit 対 通ってから commit、commit が
      足した行のうち後で手戻りになった行があるか)をそのまま複製し、"rw" の判定を "rw_rewrite"・"rw_delete" の
      2 つに分けて同じ比べ(素・人×リポジトリの中)をやり直す。

使ったデータ
  data/derived/file_rework_items.parquet、data/derived/tool_calls_cond.parquet、data/swe-chat/conversations.parquet

出力
  data/derived/file_rework_delete_vs_rewrite_cmp.csv

再現手順
  docker compose run --rm -T app python analyses/outcome/file_rework_delete_vs_rewrite.py
  前提: file_rework.py・file_rework_compare.py が既に出力済み(file_rework_items.parquet)
"""
import numpy as np
import pandas as pd
import duckdb

SEED, B, K_MDE = 0, 2000, 1.96 + 0.84
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
OUT = []


def cmp(d, y, g, stratum, cluster, sec, name, ver, scale=100.0, unit="%"):
    """g=1 − g=0 の層の中の差(outcome_power.py / parallel_oversight.py の cmp を写した)。"""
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
        print(f"  [{sec}] {name} / {ver}: 件数が足りないので出さない", flush=True)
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
    row = dict(節=sec, 比べ=name, 版=ver, 尺度=unit,
               n_1=int(au[au[g].astype(int) == 1]["size"].sum()), k_1=int(au[au[g].astype(int) == 1]["sum"].sum()),
               n_0=int(au[au[g].astype(int) == 0]["size"].sum()), k_0=int(au[au[g].astype(int) == 0]["sum"].sum()),
               クラスタ=int(a.loc[used0, cluster].nunique()), 層=int(a.loc[used0, stratum].nunique()),
               もとの率=base * scale, 差=pt * scale,
               lo95=np.percentile(bd, 2.5) * scale, hi95=np.percentile(bd, 97.5) * scale,
               比=1 + pt / base if base > 0 else np.nan, SE=se * scale, MDE=K_MDE * se * scale,
               MDE相対=K_MDE * se / base if base > 0 else np.nan)
    OUT.append(row)
    print(f"  [{sec}] {name} / {ver}: もと {row['もとの率']:.3f}{unit} 差 {row['差']:+.3f} "
          f"[{row['lo95']:+.3f}, {row['hi95']:+.3f}] 比 {row['比']:.2f} MDE {row['MDE']:.3f}"
          f"({row['MDE相対'] * 100:.0f}%) n {row['k_1']}/{row['n_1']} 対 {row['k_0']}/{row['n_0']} クラスタ {row['クラスタ']}", flush=True)
    return row


# ---------------------------------------------------------------- (1) 書き換え 対 消しただけ
I = pd.read_parquet("data/derived/file_rework_items.parquet")
add_calls = set(I.add_call.dropna())
I["is_rewrite"] = I.rem_call.isin(add_calls)
rw = I[I.kind == "手戻り"]
print(f"手戻り {len(rw):,} 行。書き換え(同じ呼び出しで新しい行も足した) {rw.is_rewrite.mean() * 100:.1f}%、"
      f"消しただけ {(~rw.is_rewrite).mean() * 100:.1f}%", flush=True)

# ---------------------------------------------------------------- (2) 正の対照(file_rework_compare.py (6) を複製)
calls = con.sql("""select session_id, user_id, lower(repo_id) repo, timestamp ts, turn_number, tool_call_id, action, outcome
                   from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
calls = calls.sort_values(["session_id", "ts", "turn_number", "tool_call_id", "action", "outcome"], kind="stable").drop_duplicates("tool_call_id").reset_index(drop=True)
calls["idx"] = calls.groupby("session_id").cumcount()
FAIL_RE = (r"(?m)^\s*Exit code [1-9]|\bFAIL(ED|URE)?\b|\b[1-9]\d* (failed|failing|failures?|errors?)\b|error TS\d+|^\s*error(\[\w+\])?:"
           r"|npm ERR!|ERR_PNPM|Traceback \(most recent|BUILD FAILED|_exit=[1-9]|exit (code|status):? [1-9]|^\s*panic:|ERROR task failed")
tb = con.sql("""select t.tool_call_id, min(r.content) content
                from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                  on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
                where t.action = 'test_build' and not t.is_entireio and t.outcome = 'ok' group by 1""").df()
tb["tfail"] = tb.content.fillna("").str.contains(FAIL_RE, regex=True).astype(float)
T = calls[(calls.action == "test_build") & (calls.outcome == "ok")].merge(tb[["tool_call_id", "tfail"]], on="tool_call_id")
del tb
C = calls[(calls.action == "git_commit") & (calls.outcome == "ok")][["session_id", "user_id", "tool_call_id", "idx"]].copy()
t_ = T[["session_id", "idx", "tfail"]].sort_values(["idx", "session_id"])
C = C.sort_values(["idx", "session_id"])
C["prev_fail"] = pd.merge_asof(C[["session_id", "idx"]], t_, on="idx", by="session_id", direction="backward", allow_exact_matches=False).tfail.to_numpy()
C = C.sort_values(["session_id", "idx"]).reset_index(drop=True)
J = I[["item_id", "session_id", "ur", "add_idx", "rem_session", "rem_idx", "kind", "is_rewrite"]].copy()
J["add_idx"] = J.add_idx.astype("int64")
J = J.sort_values(["add_idx", "session_id"])
c_ = C[["session_id", "idx", "tool_call_id"]].rename(columns={"idx": "c_idx"}).sort_values(["c_idx", "session_id"])
J = pd.merge_asof(J, c_, left_on="add_idx", right_on="c_idx", by="session_id", direction="forward")
J = J[J.c_idx.notna()]
J = J[~((J.kind == "その場の書き直し") & (J.rem_idx <= J.c_idx))]
J["rw"] = (J.kind == "手戻り").astype(int)
J["rw_rewrite"] = ((J.kind == "手戻り") & J.is_rewrite).astype(int)
J["rw_delete"] = ((J.kind == "手戻り") & ~J.is_rewrite).astype(int)
CC = J.groupby("tool_call_id").agg(n_line=("item_id", "size"), n_rw=("rw", "sum"),
                                    n_rwr=("rw_rewrite", "sum"), n_rwd=("rw_delete", "sum"), ur=("ur", "first"))
C = C.join(CC, on="tool_call_id")
C = C[C.n_line.notna() & C.prev_fail.notna()].copy()
C["any_rw"] = (C.n_rw > 0).astype(int)
C["any_rw_rewrite"] = (C.n_rwr > 0).astype(int)
C["any_rw_delete"] = (C.n_rwd > 0).astype(int)
C["g"] = C.prev_fail.astype(int)
C["one"] = "all"
print(f"\n通った commit(観測窓あり・前にテストあり・足した行あり) {len(C):,}: 落ちたまま {int(C.g.sum())}・通ってから {int((1 - C.g).sum())}、人 {C.user_id.nunique()}", flush=True)

nm = "正の対照: テストが落ちたまま commit(1)/通ってから commit(0)"
for y, lab in [("any_rw", "手戻り(元の合算)"), ("any_rw_rewrite", "書き換え型の手戻りだけ"), ("any_rw_delete", "消しただけの手戻りだけ")]:
    cmp(C, y, "g", "one", "user_id", "6", f"{nm}・{lab}", "素")
    cmp(C, y, "g", "ur", "user_id", "6", f"{nm}・{lab}", "人×リポジトリの中")

pd.DataFrame(OUT).to_csv("data/derived/file_rework_delete_vs_rewrite_cmp.csv", index=False)
print("done", flush=True)

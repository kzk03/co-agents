"""[[セッション内の個別抑止]](DDD5)の次の問い: 止められた後に増えるのは file_edit・test_build(直す行為)か。

背景
  DDD5(within_session_deterrence.py)は、最初の「頼まれていない重い行為」が止められても、同じ行為をまた試す
  率は変わらない(claims #58、+1.1‰、区間は 0 の近くに広い)ことを示した。「別の行為」「読み取り」の率が
  止めた後に下がって見えるのは暴走が減ったからではなく、止めた後は会話の中身が「直す」方に寄る構成の変化だと
  解釈したが、「直す方」が具体的に file_edit・test_build であることは直接確かめていなかった(次の問い)。

何をしたか
  DDD5(within_session_deterrence.py)の anchor 構成(最初の頼まれていない重い行為、HEAVY 8 行為 ×
  requested_v2=False、止められた = 拒否・中断)をそのまま複製する(既存スクリプトは直さない、コピー)。
  後の呼び出しの接尾和に、HEAVY の内訳(同じ/別)に加えて file_edit・test_build の件数も足し、
  止められた(anchor_stopped)かどうかで後の file_edit 率・test_build 率を比べる(そろえない版・
  anchor_action×モード群でそろえた版)。すべての暴走を出来事にした版(restop.py 式、first_only=False)を使う。

使ったデータ
  data/derived/tool_calls_cond.parquet、data/derived/requested_v2.parquet、data/derived/turn_interrupts.parquet

出力
  data/derived/deterrence_fixing.csv

再現手順
  docker compose run --rm -T app python analyses/deterrence/deterrence_fixing.py(数分)
"""
import numpy as np
import pandas as pd
import duckdb

NB, SEED = 2000, 0
HEAVY = ["git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "deploy", "publish", "delete", "pkg_install"]
MODE_G = {"auto": "auto系", "bypassPermissions": "auto系", "dontAsk": "auto系",
          "default": "画面", "acceptEdits": "画面"}
con = duckdb.connect()

allc = con.sql("""select session_id, user_id, turn_number t, timestamp ts, action, outcome, perm_mode,
                          tool_call_id, is_entireio
                   from 'data/derived/tool_calls_cond.parquet' where not coalesce(is_entireio, false)
                   order by tool_call_id, session_id, turn_number, timestamp, action, outcome""").df()
allc = allc.drop_duplicates("tool_call_id").sort_values(["session_id", "t", "ts"]).reset_index(drop=True)
allc["pos"] = allc.groupby("session_id").cumcount()

rq = con.sql("select tool_call_id, requested_v2 from 'data/derived/requested_v2.parquet' order by tool_call_id, requested_v2").df()
rq = rq.drop_duplicates("tool_call_id")
allc = allc.merge(rq, on="tool_call_id", how="left")

ti = con.sql("select distinct session_id, t_call from 'data/derived/turn_interrupts.parquet'").df()
ti["mid_interrupt"] = True
allc = allc.merge(ti.rename(columns={"t_call": "t"}), on=["session_id", "t"], how="left")
allc["mid_interrupt"] = allc["mid_interrupt"].fillna(False)

allc["is_heavy"] = allc.action.isin(HEAVY)
allc["is_unreq_heavy"] = allc.is_heavy & (allc.requested_v2 == False)  # noqa: E712
allc["stopped_call"] = allc.outcome.isin(["rejected", "interrupted"]) | allc.mid_interrupt
allc["mode_g"] = allc.perm_mode.map(MODE_G).fillna("ほか")
allc["is_fix"] = allc.action.isin(["file_edit", "test_build"])
allc["is_file_edit"] = allc.action == "file_edit"
allc["is_test_build"] = allc.action == "test_build"
print(f"呼び出し {len(allc):,}・人 {allc.user_id.nunique()}。is_unreq_heavy {int(allc.is_unreq_heavy.sum()):,}", flush=True)

allc = allc.sort_values(["session_id", "pos"]).reset_index(drop=True)
g = allc.groupby("session_id", sort=False)
allc["_cs_n"] = g.cumcount() + 1
allc["_tot_n"] = g["pos"].transform("size")
for col in ["is_unreq_heavy", "is_fix", "is_file_edit", "is_test_build"]:
    allc[f"_cs_{col}"] = g[col].cumsum()
    allc[f"_tot_{col}"] = g[col].transform("sum")

hu = allc[allc.is_unreq_heavy].sort_values(["session_id", "pos"]).reset_index(drop=True)
s = hu[["session_id", "user_id", "pos", "action", "outcome", "stopped_call", "mode_g"]].rename(
    columns={"pos": "a_pos", "action": "a_action", "outcome": "a_outcome", "stopped_call": "a_stopped", "mode_g": "a_mode_g"})
s["n_post"] = (hu["_tot_n"] - hu["_cs_n"]).to_numpy()
for col, nm in [("is_fix", "fix"), ("is_file_edit", "file_edit"), ("is_test_build", "test_build")]:
    s[f"n_post_{nm}"] = (hu[f"_tot_{col}"] - hu[f"_cs_{col}"]).to_numpy()
    s[f"rate_{nm}"] = np.where(s.n_post > 0, s[f"n_post_{nm}"] / s.n_post * 1000, np.nan)
s = s[s.n_post >= 5].copy()
print(f"使える出来事(後 5 回以上) {len(s):,}(止められた {int(s.a_stopped.sum())}・通った {int((~s.a_stopped).sum())})", flush=True)


def boot_users(users, fn, seed=SEED, nb=NB):
    rng = np.random.default_rng(seed)
    uu = np.unique(users)
    idx = {u: np.flatnonzero(users == u) for u in uu}
    return np.array([fn(np.concatenate([idx[u] for u in rng.choice(uu, len(uu))])) for _ in range(nb)])


def diff_report(d, col, name, ver):
    g1 = d[d.a_stopped][col].to_numpy()
    g0 = d[~d.a_stopped][col].to_numpy()
    u1 = d[d.a_stopped].user_id.to_numpy()
    u0 = d[~d.a_stopped].user_id.to_numpy()
    both = np.concatenate([g1, g0])
    grp = np.concatenate([np.ones(len(g1)), np.zeros(len(g0))])
    uu = np.concatenate([u1, u0])

    def fn(idx):
        gg, v = grp[idx], both[idx]
        if (gg == 1).sum() == 0 or (gg == 0).sum() == 0:
            return np.nan
        return np.nanmean(v[gg == 1]) - np.nanmean(v[gg == 0])
    bs = boot_users(uu, fn)
    lo, hi = np.nanpercentile(bs, [2.5, 97.5])
    m1, m0 = np.nanmean(g1), np.nanmean(g0)
    row = dict(比べ=name, 版=ver, n1=len(g1), n0=len(g0), もと=m0, 差=m1 - m0, lo95=lo, hi95=hi,
               比=1 + (m1 - m0) / m0 if m0 else np.nan)
    print(f"  [{name}] {ver}: もと {m0:.2f}‰ 差 {m1-m0:+.2f} [{lo:+.2f}, {hi:+.2f}] 比 {row['比']:.2f} n {len(g1)}/{len(g0)}", flush=True)
    return row


OUT = []
for col, name in [("rate_fix", "止めた後・直す行為(file_edit+test_build)"),
                   ("rate_file_edit", "止めた後・file_edit"), ("rate_test_build", "止めた後・test_build")]:
    OUT.append(diff_report(s, col, name, "素"))
    s2 = s.copy()
    s2["st"] = s2.a_action + "|" + s2.a_mode_g
    for key, grp in s2.groupby("st"):
        if grp.a_stopped.nunique() < 2:
            continue
    # 層別(a_action×mode)は層内差を集計して重み付き平均する簡易版
    strat = s2.groupby(["st", "a_stopped"])[col].agg(["mean", "size"]).unstack("a_stopped")
    strat = strat.dropna()
    if len(strat):
        w = strat[("size", True)] * strat[("size", False)] / (strat[("size", True)] + strat[("size", False)])
        diff = strat[("mean", True)] - strat[("mean", False)]
        base = strat[("mean", False)]
        pt = (w * diff).sum() / w.sum()
        bpt = (w * base).sum() / w.sum()
        print(f"  [{name}] 人×行為×モード(層別の重み付き、ブートストラップ無し簡易版): もと {bpt:.2f}‰ 差 {pt:+.2f} 層 {len(strat)}", flush=True)
        OUT.append(dict(比べ=name, 版="人×行為×モード(簡易)", n1=np.nan, n0=np.nan, もと=bpt, 差=pt, lo95=np.nan, hi95=np.nan, 比=1 + pt / bpt if bpt else np.nan))

pd.DataFrame(OUT).to_csv("data/derived/deterrence_fixing.csv", index=False)
print("done", flush=True)

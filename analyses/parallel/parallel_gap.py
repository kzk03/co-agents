"""CCC7: 注意の隙間に何が通るか。CCC5(並べて走らせると、方向づけの発話は半分近くまで減るが、止めは減らない)の続き。

問い
  CCC5 で、人は並べて走らせても「止める」密度は落とさないが、「どうやるか」を言う量は 0.61〜0.48 倍に落ちると分かった。
  では、その薄くなった時間に、エージェントはより踏み込んだことをしているのか。
  門番(止め)は効いているのだから、通る行為の「質」が変わっていなければ、並行は安全側と言える。
  変わっているなら、止めの回数が同じでも、通る中身が重くなっていることになる。

何を見るか(どれもログの構造だけで決まる)
  (P) 重い行為(commit・push・PR 作成・merge・削除・依存の追加・deploy・publish)について
      - 頼まれていない割合(requested=false。直前の人の発話にその行為の語が無い)
      - 通った割合(outcome='ok')
      - 頼まれていない × 通った × 直後に止めが無い(= 誰にも止められずに通った頼まれていない重い行為)
  (Q) push だけ: main へ押したか(push_main)、force か(push_force)
  (R) commit だけ: 直前に通ったテストがあったか(tested)
  (S) 呼び出し全体に対する重い行為の割合(隙間で重いことを多くやるのか)
  並行(直前 5 分に同じ人の別セッションの呼び出しがある)か否かで比べる。
  そろえるもの: 人 / 人×行為 / 人×行為×権限モード / 同じセッションの中。

使ったデータ
  data/derived/parallel_calls.parquet(CCC5 (A))、data/derived/tool_calls_cond.parquet(requested・push_main・push_force・tested)、
  data/derived/turn_interrupts.parquet(中断の位置)

出力
  data/derived/parallel_gap.csv       比べ
  data/derived/parallel_gap_table.csv 素の内訳

再現手順
  docker compose run --rm -T app python analyses/parallel/parallel_gap.py(約 5 分)
  前提: analyses/parallel/parallel_oversight.py(parallel_calls.parquet)
"""
import os
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from concurrency import _ns  # noqa: E402

SEED, B, K_MDE, W = 0, 2000, 1.96 + 0.84, 5
OUT_DIR = os.environ.get("CCC5_OUT", "data/derived")
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
con.sql("set threads=4")
OUT = []
HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "delete", "pkg_install", "deploy", "publish")


def cmp(d, y, g, stratum, cluster, sec, name, ver, scale=100.0, unit="%"):
    """g=1 − g=0 の層の中の差(outcome_power.py の cmp を写した)。"""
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
               人=int(a.loc[used0, cluster].nunique()), 層=int(a.loc[used0, stratum].nunique()),
               もとの率=base * scale, 差=pt * scale,
               lo95=np.percentile(bd, 2.5) * scale, hi95=np.percentile(bd, 97.5) * scale,
               比=1 + pt / base if base > 0 else np.nan, SE=se * scale, MDE=K_MDE * se * scale,
               MDE相対=K_MDE * se / base if base > 0 else np.nan)
    OUT.append(row)
    print(f"  [{sec}] {name} / {ver}: もと {row['もとの率']:.2f}{unit} 差 {row['差']:+.2f} "
          f"[{row['lo95']:+.2f}, {row['hi95']:+.2f}] 比 {row['比']:.2f} MDE {row['MDE']:.2f}"
          f"({row['MDE相対'] * 100:.0f}%) n {row['k_1']}/{row['n_1']} 対 {row['k_0']}/{row['n_0']} 人 {row['人']}", flush=True)
    return row


print("== 読み込み ==", flush=True)
calls = pd.read_parquet(f"{OUT_DIR}/parallel_calls.parquet")
# tool_call_id だけでは一意でない(重複 36,950 行)ので、セッション × ターン × 呼び出し id でつなぐ(この 3 つなら一意)
tc = con.sql("""select session_id, turn_number, tool_call_id, requested, push_main, push_force, tested
                from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
n0 = len(calls)
calls = calls.merge(tc, on=["session_id", "turn_number", "tool_call_id"], how="left", validate="one_to_one")
assert len(calls) == n0, (n0, len(calls))
calls = calls.sort_values(["session_id", "ts", "turn_number", "tool_call_id"]).reset_index(drop=True)
ti = con.sql("""select session_id, ts from 'data/derived/turn_interrupts.parquet' where ts is not null""").df()
cpos = {s: _ns(g.ts) for s, g in calls.groupby("session_id")}
base_i = calls.groupby("session_id").apply(lambda g: g.index[0], include_groups=False).to_dict()
hit = []
for s, g in ti.groupby("session_id"):
    arr = cpos.get(s)
    if arr is None:
        continue
    p = np.searchsorted(arr, _ns(g.ts), "left") - 1
    hit.extend((base_i[s] + p[p >= 0]).tolist())
calls["中断"] = 0
calls.loc[pd.Index(hit).unique(), "中断"] = 1
calls["止め"] = ((calls.outcome != "ok") | (calls.中断 == 1)).astype(int)
calls["g"] = (calls[f"conc_back_{W}"] >= 1).astype(int)
calls["heavy"] = calls.action.isin(HEAVY).astype(int)
CN = calls[~calls.user_inferred].copy()
print(f"  呼び出し {len(CN):,}・人 {CN.user_id.nunique()}・並行 {CN.g.mean() * 100:.1f}%", flush=True)

H = CN[CN.heavy == 1].copy()
H["頼まれていない"] = (~H.requested.fillna(False)).astype(int)
H["通った"] = (H.outcome == "ok").astype(int)
H["素通り"] = ((H.頼まれていない == 1) & (H.通った == 1) & (H.止め == 0)).astype(int)
print(f"  重い行為 {len(H):,}・{H.user_id.nunique()} 人(並行 {H.g.mean() * 100:.1f}%)", flush=True)
tab = H.groupby("g")[["頼まれていない", "通った", "素通り"]].mean().T * 100
tab.columns = ["単独(%)", "並行(%)"]
print(tab.round(2).to_string(), flush=True)

print("== (P) 重い行為の中身 ==", flush=True)
for y in ("頼まれていない", "通った", "素通り"):
    cmp(H, y, "g", "user_id", "user_id", "P", f"重い行為・{y}", "同じ人の中", 100, "%")
    H2 = H.copy(); H2["st"] = H2.user_id + "|" + H2.action.astype(str)
    cmp(H2, y, "g", "st", "user_id", "P", f"重い行為・{y}", "人×行為", 100, "%")
    H3 = H.copy(); H3["st"] = H3.user_id + "|" + H3.action.astype(str) + "|" + H3.perm_mode.astype(str)
    cmp(H3, y, "g", "st", "user_id", "P", f"重い行為・{y}", "人×行為×モード", 100, "%")
    cmp(H, y, "g", "session_id", "user_id", "P", f"重い行為・{y}", "同じセッションの中", 100, "%")

print("== (Q) push ==", flush=True)
P = CN[CN.action == "git_push"].copy()
P["main"] = P.push_main.fillna(False).astype(int)
P["force"] = P.push_force.fillna(False).astype(int)
print(f"  push {len(P):,}・{P.user_id.nunique()} 人", flush=True)
for y in ("main", "force"):
    cmp(P, y, "g", "user_id", "user_id", "Q", f"push・{y}", "同じ人の中", 100, "%")
    P2 = P.copy(); P2["st"] = P2.user_id + "|" + P2.perm_mode.astype(str)
    cmp(P2, y, "g", "st", "user_id", "Q", f"push・{y}", "人×モード", 100, "%")
    cmp(P, y, "g", "session_id", "user_id", "Q", f"push・{y}", "同じセッションの中", 100, "%")

print("== (R) commit ==", flush=True)
C = CN[CN.action == "git_commit"].copy()
C["テスト前"] = (~C.tested.fillna(False)).astype(int)
print(f"  commit {len(C):,}・{C.user_id.nunique()} 人", flush=True)
cmp(C, "テスト前", "g", "user_id", "user_id", "R", "commit・通ったテストが前に無い", "同じ人の中", 100, "%")
C2 = C.copy(); C2["st"] = C2.user_id + "|" + C2.perm_mode.astype(str)
cmp(C2, "テスト前", "g", "st", "user_id", "R", "commit・通ったテストが前に無い", "人×モード", 100, "%")
cmp(C, "テスト前", "g", "session_id", "user_id", "R", "commit・通ったテストが前に無い", "同じセッションの中", 100, "%")

print("== (S) 呼び出しに占める重い行為 ==", flush=True)
cmp(CN, "heavy", "g", "user_id", "user_id", "S", "呼び出しに占める重い行為", "同じ人の中", 1000, "‰")
cmp(CN, "heavy", "g", "session_id", "user_id", "S", "呼び出しに占める重い行為", "同じセッションの中", 1000, "‰")
CN["素通り率"] = ((CN.heavy == 1) & (~CN.requested.fillna(False)) & (CN.outcome == "ok") & (CN.止め == 0)).astype(int)
cmp(CN, "素通り率", "g", "user_id", "user_id", "S", "呼び出しあたりの素通りした重い行為", "同じ人の中", 1000, "‰")
cmp(CN, "素通り率", "g", "session_id", "user_id", "S", "呼び出しあたりの素通りした重い行為", "同じセッションの中", 1000, "‰")

tab.round(3).to_csv(f"{OUT_DIR}/parallel_gap_table.csv")
pd.DataFrame(OUT).to_csv(f"{OUT_DIR}/parallel_gap.csv", index=False)
print("== 終わり ==", flush=True)

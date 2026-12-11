"""CCC6: 注意が薄まった分を、仕組みが埋めているか。CCC5(並べて走らせると行為あたりの人の関与が 0.64〜0.53 倍)の続き。

問い
  並べて走らせると、行為 1 つあたりの人の手数は薄まる。では、その分を何が埋めているのか。
  ログで見える「人の代わりに止めるもの」は 3 つある。
    hook(PreToolUse)… 人が前もって書いた仕組みが止める
    自動モードの分類器 … Claude Code 側の仕組みが止める
    サブエージェント   … 別のエージェントに見させる(人ではないが、人の手数を肩代わりする)
  これらが並行のときに増えるなら、「人は判断を前もって書き出す方へ移っている」ことになり、
  この研究の主題(人に残す判断を前もって定める)に直につながる。増えないなら、薄まった分は埋まっていない。

何をしたか
  (N) 呼び出しごとに「誰が止めたか」を分ける。
      人      … outcome <> 'ok'(確認画面での拒否)、またはその呼び出しの直後のすき間に中断がある
      hook    … tool_result の文が 'PreToolUse:…hook' を含む / 'blocked by …hook'
      分類器  … tool_result の文に 'auto mode classifier' / 'Auto mode could not evaluate'
      (hook・分類器 は tool_call_id で呼び出しにつなぐ。人の拒否と重なる行は hook・分類器 を優先して数え、重なりも出す)
      並行(直前 5 分に同じ人の別セッションの呼び出しがある)か否かで、呼び出しあたりの率を比べる。
      そろえるもの: 人 / 人×行為 / 人×行為×権限モード。
      止め全体の中で仕組みが占める割合(人 対 仕組み)も出す。
  (O) セッションを単位に、並行の多いセッション(並行の呼び出しが半分以上)と単独のセッション(並行 0)を同じ人の中で比べる。
      自動系モードの呼び出しの割合、skill の起動(skill_invocations)1,000 呼び出しあたり、
      サブエージェントの起動(action='subagent')の割合、人の発話 1 回あたりの呼び出し数。

使ったデータ
  data/derived/parallel_calls.parquet(CCC5 (A))、data/swe-chat/conversations.parquet(tool_result の文)、
  data/swe-chat/skill_invocations.parquet、data/derived/turn_interrupts.parquet

出力
  data/derived/parallel_mech.csv       (N) の比べ
  data/derived/parallel_mech_table.csv (N) の内訳の表
  data/derived/parallel_mech_session.csv (O) の比べ

再現手順
  docker compose run --rm -T app python analyses/parallel/parallel_mechanisms.py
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
calls = calls.sort_values(["session_id", "ts", "turn_number", "tool_call_id"]).reset_index(drop=True)
hook = con.sql("""select distinct tool_call_id from 'data/swe-chat/conversations.parquet'
                  where agent = 'Claude Code' and turn_type = 'tool_result' and tool_call_id is not null
                    and (content like 'PreToolUse:%hook%' or content ilike '%blocked by%hook%')""").df()
cls = con.sql("""select distinct tool_call_id from 'data/swe-chat/conversations.parquet'
                 where agent = 'Claude Code' and turn_type = 'tool_result' and tool_call_id is not null
                   and (content ilike '%auto mode classifier%'
                        or content ilike '%Auto mode could not evaluate%')""").df()
ti = con.sql("""select session_id, ts from 'data/derived/turn_interrupts.parquet' where ts is not null""").df()
cpos = {s: _ns(g.ts) for s, g in calls.groupby("session_id")}
base = calls.groupby("session_id").apply(lambda g: g.index[0], include_groups=False).to_dict()
hit = []
for s, g in ti.groupby("session_id"):
    arr = cpos.get(s)
    if arr is None:
        continue
    p = np.searchsorted(arr, _ns(g.ts), "left") - 1
    hit.extend((base[s] + p[p >= 0]).tolist())
calls["中断"] = 0
calls.loc[pd.Index(hit).unique(), "中断"] = 1
calls["hook"] = calls.tool_call_id.isin(set(hook.tool_call_id)).astype(int)
calls["分類器"] = calls.tool_call_id.isin(set(cls.tool_call_id)).astype(int)
calls["人"] = (((calls.outcome != "ok") | (calls.中断 == 1)) & (calls.hook == 0) & (calls.分類器 == 0)).astype(int)
calls["仕組み"] = ((calls.hook == 1) | (calls.分類器 == 1)).astype(int)
calls["止め"] = ((calls.人 == 1) | (calls.仕組み == 1)).astype(int)
calls["g"] = (calls[f"conc_back_{W}"] >= 1).astype(int)
CN = calls[~calls.user_inferred].copy()
print(f"  呼び出し {len(CN):,}・人 {CN.user_id.nunique()}。hook {int(CN.hook.sum())}・分類器 {int(CN.分類器.sum())}・"
      f"人 {int(CN.人.sum())}(重なり hook×人の拒否 "
      f"{int(((CN.hook == 1) & (CN.outcome != 'ok')).sum())})", flush=True)

tab = CN.groupby("g")[["人", "hook", "分類器", "仕組み", "止め"]].mean().T * 1000
tab.columns = ["単独(‰)", "並行(‰)"]
sh = CN[CN.止め == 1].groupby("g").仕組み.mean() * 100
tab.loc["止めのうち仕組みの割合(%)"] = [sh.get(0, np.nan), sh.get(1, np.nan)]
tab.round(3).to_csv(f"{OUT_DIR}/parallel_mech_table.csv")
print(tab.round(3).to_string(), flush=True)

print("== (N) 誰が止めたか ==", flush=True)
for y in ("人", "hook", "分類器", "仕組み", "止め"):
    cmp(CN, y, "g", "user_id", "user_id", "N", f"止めたのは誰か・{y}", "同じ人の中", 1000, "‰")
    C2 = CN.copy(); C2["st"] = C2.user_id + "|" + C2.action_c.astype(str)
    cmp(C2, y, "g", "st", "user_id", "N", f"止めたのは誰か・{y}", "人×行為", 1000, "‰")
    C3 = CN.copy(); C3["st"] = C3.user_id + "|" + C3.action_c.astype(str) + "|" + C3.perm_mode.astype(str)
    cmp(C3, y, "g", "st", "user_id", "N", f"止めたのは誰か・{y}", "人×行為×モード", 1000, "‰")
st = CN[CN.止め == 1].copy()
cmp(st, "仕組み", "g", "user_id", "user_id", "N", "止めのうち仕組みの割合", "同じ人の中", 100, "%")
pd.DataFrame(OUT).to_csv(f"{OUT_DIR}/parallel_mech.csv", index=False)

print("== (O) セッションを単位に ==", flush=True)
sk = con.sql("""select session_id, count(*) n from 'data/swe-chat/skill_invocations.parquet'
                group by 1""").df().set_index("session_id").n
AUTO = ("auto", "bypassPermissions", "dontAsk")
ses = CN.groupby("session_id").agg(user_id=("user_id", "first"), 呼び出し=("ts", "size"),
                                   並行率=("g", "mean"),
                                   自動系=("perm_mode", lambda x: x.isin(AUTO).mean()),
                                   サブ=("action", lambda x: (x == "subagent").mean()),
                                   止め=("止め", "sum"), 仕組み=("仕組み", "sum")).reset_index()
ses["skill"] = ses.session_id.map(sk).fillna(0)
ses = ses[ses.呼び出し >= 30]
ses["gg"] = np.where(ses.並行率 >= 0.5, 1, np.where(ses.並行率 == 0, 0, np.nan))
print(f"  セッション {len(ses):,}(並行が半分以上 {int((ses.gg == 1).sum())}・単独 {int((ses.gg == 0).sum())})", flush=True)
for y, sc, u, dn in (("自動系", 100, "%", None), ("サブ", 1000, "‰", None),
                     ("skill", 1000, "‰", "呼び出し"), ("仕組み", 1000, "‰", "呼び出し"),
                     ("止め", 1000, "‰", "呼び出し")):
    d = ses.dropna(subset=["gg"]).copy()
    if dn:
        d["_y"] = d[y] / d[dn]
    else:
        d["_y"] = d[y]
    cmp(d, "_y", "gg", "user_id", "user_id", "O", f"セッション単位・{y}", "同じ人の中", sc, u)
pd.DataFrame(OUT).to_csv(f"{OUT_DIR}/parallel_mech_session.csv", index=False)
print("== 終わり ==", flush=True)

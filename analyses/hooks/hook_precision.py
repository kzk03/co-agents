"""2026-12-09: CCC6(薄まった見張りを何が埋めるか)の hook 検出に誤検出が多いことを見つけ、直した版で主張 54 を確かめ直す。

背景
  CCC6(`analyses/parallel/parallel_mechanisms.py`)は、並行して走らせているときに人の代わりに止めているものとして
  hook(PreToolUse)・自動モードの分類器・サブエージェントを数え、hook の止める率が並行のとき 1.66 倍になる(claims #54)
  と報告した。hook の中身が何を止めているか(CCC6 の「次の問い」)を調べる途中で、hook の検出条件
  (`content like 'PreToolUse:%hook%' or content ilike '%blocked by%hook%'`)の後半が、SQL の `%` が任意の距離を
  許すせいで、長い文章(スペック・issue 一覧・コードのダンプ)の中に「blocked by」と「hook」という語がたまたま
  別の場所に出てくるだけの行まで拾ってしまうことに気づいた(例: 「[blocked by #5]」という issue の依存関係の記法と、
  何千文字も先にある「hooks/」というディレクトリ名が、同じ行の中にあるだけで一致してしまう)。

何をしたか
  (1) `PreToolUse:%hook%`(文字列の先頭、信頼できる方)と `blocked by%hook%`(問題の方)を別々に数え、重なりを見た。
  (2) `blocked by%hook%` 側だけに当たる行から seed 0 で 20 件読み、本物の hook 拒否かどうかを判定した。
  (3) hook の検出を `PreToolUse:%hook%` だけに絞った版(hook_strict)を作り、CCC6 の (N) 節(誰が止めたか、並行度で比べる)
      をそのまま複製して、もとの hook(hook_loose、CCC6 がそのまま使った版)と比べ、claims #54 の数字がどれだけ動くか見た。
  (4) 本物の hook(PreToolUse:、348 件)のうち、呼び出しが実際に拒否された(tool_calls_cond で outcome <> 'ok')行の割合も確かめた。

使ったデータ
  data/derived/parallel_calls.parquet(CCC5)、data/swe-chat/conversations.parquet、data/derived/tool_calls_cond.parquet、
  data/derived/turn_interrupts.parquet

出力
  data/derived/hook_precision_audit.csv   blocked-by-only 20 件の判定
  data/derived/hook_precision_compare.csv hook_loose(もと) 対 hook_strict(直した版)の (N) の比べ

再現手順
  docker compose run --rm -T app python analyses/hooks/hook_precision.py(数分)
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from concurrency import _ns  # noqa: E402

SEED, B, K_MDE, W = 0, 2000, 1.96 + 0.84, 5
OUT_DIR = "data/derived"
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
con.sql("set threads=4")
OUT = []


def cmp(d, y, g, stratum, cluster, sec, name, ver, scale=1000.0, unit="‰"):
    """g=1 − g=0 の層の中の差(outcome_power.py / parallel_mechanisms.py の cmp を写した)。"""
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
    print(f"  [{sec}] {name} / {ver}: もと {row['もとの率']:.3f}{unit} 差 {row['差']:+.3f} "
          f"[{row['lo95']:+.3f}, {row['hi95']:+.3f}] 比 {row['比']:.2f} MDE {row['MDE']:.3f}"
          f"({row['MDE相対'] * 100:.0f}%) n {row['k_1']}/{row['n_1']} 対 {row['k_0']}/{row['n_0']} 人 {row['人']}", flush=True)
    return row


# ---------------------------------------------------------------- (1)(2) 検出条件ごとの件数と、blocked-by-only の読み
strict = con.sql("""select distinct tool_call_id from 'data/swe-chat/conversations.parquet'
                     where agent='Claude Code' and turn_type='tool_result' and tool_call_id is not null
                       and content like 'PreToolUse:%hook%' """).df()
loose_only = con.sql("""select content, tool_call_id from 'data/swe-chat/conversations.parquet'
                         where agent='Claude Code' and turn_type='tool_result' and tool_call_id is not null
                           and content ilike '%blocked by%hook%' and content not like 'PreToolUse:%hook%' """).df()
print(f"PreToolUse:%hook%(信頼できる方): {len(strict)}", flush=True)
print(f"blocked by%hook%だけ(問題の方): {len(loose_only)}", flush=True)

rngA = np.random.default_rng(0)
samp = loose_only.sample(min(20, len(loose_only)), random_state=0)
audit = []
for _, r in samp.iterrows():
    t = re.sub(r"\s+", " ", str(r.content).replace("\\n", " "))
    m1 = re.search(r"(?i)blocked by", t)
    m2 = re.search(r"(?i)hook", t)
    dist = abs(m1.start() - m2.start()) if (m1 and m2) else None
    audit.append(dict(tool_call_id=r.tool_call_id, len=len(t), dist_blockedby_hook=dist,
                       blockedby_ctx=t[max(0, m1.start() - 60):m1.start() + 100] if m1 else "",
                       hook_ctx=t[max(0, m2.start() - 60):m2.start() + 100] if m2 else ""))
pd.DataFrame(audit).to_csv(f"{OUT_DIR}/hook_precision_audit.csv", index=False)
print(f"読んだ 20 件(data/derived/hook_precision_audit.csv): 距離の中央値 {np.median([a['dist_blockedby_hook'] for a in audit if a['dist_blockedby_hook'] is not None]):.0f} 文字", flush=True)

# (4) 本物の hook のうち、実際に拒否(outcome<>'ok')になっている割合
tc = con.sql("""select tool_call_id, outcome from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
tc_strict = tc[tc.tool_call_id.isin(set(strict.tool_call_id))]
tc_looseonly = tc[tc.tool_call_id.isin(set(loose_only.tool_call_id))]
print(f"PreToolUse: 側がつながる呼び出し {len(tc_strict)}、うち拒否(outcome<>ok) {(tc_strict.outcome != 'ok').mean() * 100:.1f}%", flush=True)
print(f"blocked-by-only 側がつながる呼び出し {len(tc_looseonly)}、うち拒否(outcome<>ok) {(tc_looseonly.outcome != 'ok').mean() * 100:.1f}%(本物でないなら ok が多いはず)", flush=True)

# ---------------------------------------------------------------- (3) CCC6 の (N) を hook_strict / hook_loose の両方で比べる
print("== (3) hook_loose(もと) 対 hook_strict(直した版)で CCC6 の (N) を再計算 ==", flush=True)
calls = pd.read_parquet("data/derived/parallel_calls.parquet")
calls = calls.sort_values(["session_id", "ts", "turn_number", "tool_call_id"]).reset_index(drop=True)
cls = con.sql("""select distinct tool_call_id from 'data/swe-chat/conversations.parquet'
                  where agent='Claude Code' and turn_type='tool_result' and tool_call_id is not null
                    and (content ilike '%auto mode classifier%' or content ilike '%Auto mode could not evaluate%')""").df()
ti = con.sql("select session_id, ts from 'data/derived/turn_interrupts.parquet' where ts is not null").df()
cpos = {s: _ns(g.ts) for s, g in calls.groupby("session_id")}
cbase = calls.groupby("session_id").apply(lambda g: g.index[0], include_groups=False).to_dict()
hit = []
for s, g in ti.groupby("session_id"):
    arr = cpos.get(s)
    if arr is None:
        continue
    p = np.searchsorted(arr, _ns(g.ts), "left") - 1
    hit.extend((cbase[s] + p[p >= 0]).tolist())
calls["中断"] = 0
calls.loc[pd.Index(hit).unique(), "中断"] = 1
calls["分類器"] = calls.tool_call_id.isin(set(cls.tool_call_id)).astype(int)
calls["g"] = (calls[f"conc_back_{W}"] >= 1).astype(int)

for label, hookset in (("hook_loose(もと、誤検出を含む)", set(strict.tool_call_id) | set(loose_only.tool_call_id)),
                        ("hook_strict(直した版)", set(strict.tool_call_id))):
    c = calls.copy()
    c["hook"] = c.tool_call_id.isin(hookset).astype(int)
    c["人"] = (((c.outcome != "ok") | (c.中断 == 1)) & (c.hook == 0) & (c.分類器 == 0)).astype(int)
    c["仕組み"] = ((c.hook == 1) | (c.分類器 == 1)).astype(int)
    c["止め"] = ((c.人 == 1) | (c.仕組み == 1)).astype(int)
    CN = c[~c.user_inferred].copy()
    print(f"-- {label}: hook {int(CN.hook.sum())} --", flush=True)
    for y in ("hook", "仕組み"):
        cmp(CN, y, "g", "user_id", "user_id", "N", f"{label}・{y}", "同じ人の中", 1000, "‰")
        C3 = CN.copy(); C3["st"] = C3.user_id + "|" + C3.action_c.astype(str) + "|" + C3.perm_mode.astype(str)
        cmp(C3, y, "g", "st", "user_id", "N", f"{label}・{y}", "人×行為×モード", 1000, "‰")
    st = CN[CN.止め == 1].copy()
    cmp(st, "仕組み", "g", "user_id", "user_id", "N", f"{label}・止めのうち仕組みの割合", "同じ人の中", 100, "%")

pd.DataFrame(OUT).to_csv(f"{OUT_DIR}/hook_precision_compare.csv", index=False)
print("done", flush=True)

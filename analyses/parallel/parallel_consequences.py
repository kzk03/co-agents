"""CCC5b: 並行して走るセッションの、結果と切り分け。parallel_oversight.py(CCC5)の続き。

CCC5 で分かったこと(前提): 同じ人の別のセッションが同時に動いている呼び出しは全体の約 8 割で、
3 割は同時に 9 本以上。並行は例外ではなく既定の使い方だった。ここでは次の 3 つを見る。

  (J) 書いた行の手戻り: エージェントがその行を書いた瞬間に、人の注意が別のセッションに割れていたか。
      割れていた間に書かれた行は、後のセッションで直される(手戻り)ことが多いか。
      行単位なので、同じセッションの中で「並行だった時間に書かれた行」と「単独だった時間に書かれた行」を比べられる
      (セッション・作業・人をそろえた比べになる)。これが CCC5 でいちばん強い作り。
  (K) 待たせる相手の選び方: 人が複数のセッションに呼ばれているとき、重い行為(commit・push・削除など)が控えている方に
      先に返すか。返さないなら、人はその場では「重さ」で優先順位を付けていないことになり、
      何を人に残すかを前もって決めておく必要がある、という話につながる。
  (L) 深さと並行の切り分け: WWW4 は「人の発話からの呼び出し数が倍で中断 0.73」としたが、
      その「任せている時間」の正体が「人が別のセッションにいる」ことなのかを、深さと並行を交差させて見る。

使ったデータ
  data/derived/parallel_calls.parquet   CCC5 (A) の呼び出し × 並行度
  data/derived/file_rework_items.parquet UUU3(file_rework.py)の行単位の出来事
  data/swe-chat/conversations.parquet    人の発話(待ちの終わり)
  data/derived/tool_calls_cond.parquet   呼び出し

出力
  data/derived/parallel_rework.csv   (J)
  data/derived/parallel_triage.csv   (K)
  data/derived/parallel_depth.csv    (L)

再現手順
  docker compose run --rm -T app python analyses/parallel/parallel_consequences.py
  前提: analyses/parallel/parallel_oversight.py(parallel_calls.parquet)
"""
import os
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")

import concurrency as cc  # noqa: E402
from concurrency import _ns  # noqa: E402

SEED = 0
B = 2000
K_MDE = 1.96 + 0.84
W = 5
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
        p1, p0 = s1[okk] / n1[okk], s0[okk] / n0[okk]
        return float((ww * (p1 - p0)).sum() / ww.sum()), float((ww * p0).sum() / ww.sum())

    pt, base = est(np.ones(nC))
    if not np.isfinite(pt):
        return None
    bs = np.array([est(rng.multinomial(nC, np.ones(nC) / nC).astype(float)) for _ in range(B)])
    bd = bs[:, 0][~np.isnan(bs[:, 0])]
    se = bd.std(ddof=1)
    used = a.groupby(stratum)[g].transform("nunique") == 2
    au = a[used]
    row = dict(節=sec, 比べ=name, 版=ver, 尺度=unit,
               n_1=int(au[au[g].astype(int) == 1]["size"].sum()), k_1=int(au[au[g].astype(int) == 1]["sum"].sum()),
               n_0=int(au[au[g].astype(int) == 0]["size"].sum()), k_0=int(au[au[g].astype(int) == 0]["sum"].sum()),
               人=int(a.loc[used, cluster].nunique()), 層=int(a.loc[used, stratum].nunique()),
               もとの率=base * scale, 差=pt * scale,
               lo95=np.percentile(bd, 2.5) * scale, hi95=np.percentile(bd, 97.5) * scale,
               比=1 + pt / base if base > 0 else np.nan, SE=se * scale, MDE=K_MDE * se * scale,
               MDE相対=K_MDE * se / base if base > 0 else np.nan)
    OUT.append(row)
    print(f"  [{sec}] {name} / {ver}: もと {row['もとの率']:.2f}{unit} 差 {row['差']:+.2f} "
          f"[{row['lo95']:+.2f}, {row['hi95']:+.2f}] 比 {row['比']:.2f} MDE {row['MDE']:.2f}"
          f"({row['MDE相対'] * 100:.0f}%) n {row['k_1']}/{row['n_1']} 対 {row['k_0']}/{row['n_0']} 人 {row['人']}", flush=True)
    return row


print("== 呼び出しと並行度を読む ==", flush=True)
calls = pd.read_parquet(f"{OUT_DIR}/parallel_calls.parquet")
print(f"  呼び出し {len(calls):,}", flush=True)
TMAX = calls.ts.max()
smap = calls.groupby("session_id").agg(user_id=("user_id", "first"), user_inferred=("user_inferred", "first"))


# ---------------------------------------------------------------- (J) 書いた行の手戻り
print("== (J) 書いた行の手戻り ==", flush=True)
it = con.sql("""select session_id, user_id, repo, add_ts ts, kind, en
                 from 'data/derived/file_rework_items.parquet' where add_ts is not null""").df()
print(f"  行 {len(it):,}・セッション {it.session_id.nunique():,}・人 {it.user_id.nunique():,}", flush=True)
it = it[it.en.notna() & (it.en + pd.Timedelta(days=14) <= TMAX)].copy()   # 観測窓のあるセッションだけ
print(f"  観測窓あり {len(it):,}", flush=True)
it = it.join(smap[["user_inferred"]], on="session_id", how="left")
IC = f"{OUT_DIR}/parallel_rework_items.parquet"
if os.environ.get("CCC5_CACHE") == "1" and os.path.exists(IC):
    it = pd.read_parquet(IC)
else:
    it = cc.for_points(it, calls, windows=(2, 5, 10))
    it.to_parquet(IC, index=False)
it["g"] = (it[f"conc_back_{W}"] >= 1).astype(int)
surv = it[it.kind.isin(["生きている", "手戻り", "14日より後"])].copy()
surv["rw"] = (surv.kind == "手戻り").astype(int)
wi = it[it.kind != "移動"].copy()
wi["within"] = (wi.kind == "その場の書き直し").astype(int)
SN, WN_ = surv[~surv.user_inferred.fillna(True)], wi[~wi.user_inferred.fillna(True)]
print(f"  生き残った行 {len(SN):,}(手戻り {int(SN.rw.sum()):,})・{SN.user_id.nunique()} 人。"
      f"並行で書かれた行 {SN.g.mean() * 100:.1f}%", flush=True)
for d, y, nm in ((SN, "rw", "後のセッションの手戻り"), (WN_, "within", "その場の書き直し")):
    cmp(d, y, "g", "user_id", "user_id", "J", nm, "同じ人の中", 1000, "‰")
    cmp(d, y, "g", "session_id", "user_id", "J", nm, "同じセッションの中", 1000, "‰")
    d2 = d.copy()
    d2["st"] = d2.session_id + "|" + d2.repo.astype(str)
    cmp(d2, y, "g", "st", "user_id", "J", nm, "同じセッション×リポジトリ", 1000, "‰")
# 度合い
SN2 = SN.copy()
SN2["cat"] = pd.cut(SN2[f"conc_back_{W}"], [-1, 0, 1, 3, 8, 10 ** 9], labels=["0", "1", "2-3", "4-8", "9+"])
for lv in ("1", "2-3", "4-8", "9+"):
    dd = SN2[SN2.cat.isin(["0", lv])].copy()
    dd["g"] = (dd.cat == lv).astype(int)
    cmp(dd, "rw", "g", "session_id", "user_id", "J", "後のセッションの手戻り・度合い", f"{lv} 対 0", 1000, "‰")
cmp(surv, "rw", "g", "session_id", "user_id", "J", "後のセッションの手戻り", "補った人も入れる", 1000, "‰")
pd.DataFrame(OUT).to_csv(f"{OUT_DIR}/parallel_rework.csv", index=False)


# ---------------------------------------------------------------- (K) 待たせる相手の選び方
print("== (K) 待たせる相手の選び方 ==", flush=True)
ent = set(calls.loc[calls.is_entireio, "session_id"]) if "is_entireio" in calls else set()
pr = con.sql("""select session_id, timestamp ts, char_count,
                       row_number() over (partition by session_id order by timestamp, turn_number) rn
                from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' and timestamp is not null
                  and content not like '[Request interrupted%' and content not like '<%'""").df()
pr = pr[(pr.rn > 1) & pr.session_id.isin(set(calls.session_id))].sort_values("ts", kind="mergesort")
ag = con.sql("""select session_id, timestamp ts from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and timestamp is not null
                  and turn_type in ('tool_result', 'assistant_response')""").df()
ag = ag[ag.session_id.isin(set(calls.session_id))].sort_values("ts", kind="mergesort")
lat = pd.merge_asof(pr, ag.rename(columns={"ts": "wait_ts"}), left_on="ts", right_on="wait_ts",
                    by="session_id", allow_exact_matches=False)
lat = lat[lat.wait_ts.notna()].copy()
lat["sec"] = (lat.ts - lat.wait_ts).dt.total_seconds()
lat = lat[(lat.sec > 0) & (lat.sec <= 6 * 3600)].copy()
# 待ちの直前の呼び出し(何が控えているか)
cs = calls.sort_values("ts", kind="mergesort")[["session_id", "ts", "action", "outcome"]]
lat = lat.sort_values("wait_ts", kind="mergesort")
lat = pd.merge_asof(lat, cs.rename(columns={"ts": "ct"}), left_on="wait_ts", right_on="ct",
                    by="session_id", allow_exact_matches=True)
lat = lat[lat.action.notna()].copy()
lat = lat.join(smap, on="session_id", how="inner")
lat["ts"] = lat["wait_ts"]
KC = f"{OUT_DIR}/parallel_waits_k.parquet"
if os.environ.get("CCC5_CACHE") == "1" and os.path.exists(KC):
    lat = pd.read_parquet(KC)
else:
    lat = cc.for_points(lat, calls, windows=(5,))
    lat.to_parquet(KC, index=False)
lat["g"] = (lat[f"conc_back_{W}"] >= 1).astype(int)
HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "delete", "pkg_install", "deploy", "publish")
lat["heavy"] = lat.action.isin(HEAVY).astype(int)
lat["y60"] = (lat.sec <= 60).astype(int)
LN = lat[~lat.user_inferred].copy()
print(f"  待ち {len(LN):,}・{LN.user_id.nunique()} 人。重い行為が控えている {LN.heavy.mean() * 100:.1f}%", flush=True)
for lab, sub in (("並行", LN[LN.g == 1]), ("単独", LN[LN.g == 0])):
    cmp(sub, "y60", "heavy", "user_id", "user_id", "K", f"重い行為が控えている・{lab}", "同じ人の中", 100, "%")
# 遅いのは「考えている」からか「後回し」か: 返事の長さ
LN["len"] = LN.char_count.fillna(0).astype(float)
LN["long"] = (LN.char_count.fillna(0) >= 200).astype(int)
for lab, sub in (("並行", LN[LN.g == 1]), ("単独", LN[LN.g == 0])):
    cmp(sub, "len", "heavy", "user_id", "user_id", "K", f"返事の長さ・{lab}", "同じ人の中", 1, "文字")
    cmp(sub, "long", "heavy", "user_id", "user_id", "K", f"長い返事(200 字以上)・{lab}", "同じ人の中", 100, "%")

# 重さの差が並行で変わるか(差の差)。重い行為が控えていると人は遅く・長く返す(考えている)。
# その「長く返す」が並行で消えるなら、考える手間の方が先に削られていることになる。
def did_heavy(y, sc, u):
    a = LN.groupby(["user_id", "g", "heavy"])[y].agg(["size", "sum"]).reset_index()
    users = np.sort(a.user_id.unique())
    ui_ = pd.factorize(a.user_id.to_numpy(), sort=True)[0]

    def est(wc):
        w = wc[ui_]
        o = {}
        for gg in (0, 1):
            for hh in (0, 1):
                m = (a.g.to_numpy() == gg) & (a.heavy.to_numpy() == hh)
                nn = (a["size"].to_numpy() * w)[m].sum()
                ss = (a["sum"].to_numpy() * w)[m].sum()
                o[(gg, hh)] = ss / nn if nn > 0 else np.nan
        return (o[(1, 1)] - o[(1, 0)]) - (o[(0, 1)] - o[(0, 0)]), o[(1, 1)] - o[(1, 0)], o[(0, 1)] - o[(0, 0)]

    p0 = est(np.ones(len(users)))
    bs = np.array([est(rng.multinomial(len(users), np.ones(len(users)) / len(users)).astype(float))
                   for _ in range(B)])
    row = dict(節="K", 比べ=f"重さの差が並行で変わるか・{y}", 版="並行 − 単独", 尺度=u,
               並行の重さの差=p0[1] * sc, 単独の重さの差=p0[2] * sc, 差=p0[0] * sc,
               lo95=np.nanpercentile(bs[:, 0], 2.5) * sc, hi95=np.nanpercentile(bs[:, 0], 97.5) * sc,
               SE=np.nanstd(bs[:, 0], ddof=1) * sc, MDE=K_MDE * np.nanstd(bs[:, 0], ddof=1) * sc,
               人=int(LN.user_id.nunique()))
    OUT.append(row)
    print(f"  [K] 重さの差({y}): 並行 {row['並行の重さの差']:+.2f}  単独 {row['単独の重さの差']:+.2f}  "
          f"差の差 {row['差']:+.2f} [{row['lo95']:+.2f}, {row['hi95']:+.2f}]  人 {row['人']}", flush=True)
    return row


for y, sc, u in (("y60", 100, "pt"), ("long", 100, "pt")):
    did_heavy(y, sc, u)
pd.DataFrame(OUT).to_csv(f"{OUT_DIR}/parallel_triage.csv", index=False)


# ---------------------------------------------------------------- (L) 深さと並行の切り分け
print("== (L) 深さと並行の切り分け ==", flush=True)
ti = con.sql("""select session_id, ts from 'data/derived/turn_interrupts.parquet' where ts is not null""").df()
calls = calls.sort_values(["session_id", "ts", "turn_number", "tool_call_id"]).reset_index(drop=True)
base = calls.groupby("session_id").apply(lambda g: g.index[0], include_groups=False).to_dict()
cpos = {s: _ns(g.ts) for s, g in calls.groupby("session_id")}
hit = []
for s, g in ti.groupby("session_id"):
    arr = cpos.get(s)
    if arr is None:
        continue
    p = np.searchsorted(arr, _ns(g.ts), "left") - 1
    hit.extend((base[s] + p[p >= 0]).tolist())
calls["interrupted_after"] = 0
calls.loc[pd.Index(hit).unique(), "interrupted_after"] = 1
calls["reject"] = (calls.outcome != "ok").astype(int)
calls["stop"] = ((calls.reject == 1) | (calls.interrupted_after == 1)).astype(int)
calls["dep"] = pd.cut(calls.depth_n.fillna(-1), [-2, 1, 5, 30, 10 ** 9], labels=["0-1", "2-5", "6-30", "31+"])
calls["cat"] = pd.cut(calls[f"conc_back_{W}"], [-1, 0, 1, 3, 8, 10 ** 9], labels=["0", "1", "2-3", "4-8", "9+"])
CN = calls[~calls.user_inferred]
tab = CN.groupby(["dep", "cat"], observed=True).agg(呼び出し=("stop", "size"), 止め=("stop", "mean"),
                                                    中断=("interrupted_after", "mean"),
                                                    拒否=("reject", "mean")).reset_index()
for c in ("止め", "中断", "拒否"):
    tab[c] = (tab[c] * 1000).round(2)
print(tab.to_string(), flush=True)
tab.to_csv(f"{OUT_DIR}/parallel_depth_table.csv", index=False)
for dep in ("0-1", "2-5", "6-30", "31+"):
    d = CN[(CN.dep == dep) & CN.cat.isin(["0", "1", "2-3", "4-8", "9+"])].copy()
    d["g"] = (d[f"conc_back_{W}"] >= 1).astype(int)
    cmp(d, "stop", "g", "user_id", "user_id", "L", f"止める率・深さ {dep}", "同じ人の中", 1000, "‰")
for ct in ("0", "1", "2-3", "4-8", "9+"):
    d = CN[CN.cat == ct].copy()
    d["g"] = (d.dep.isin(["6-30", "31+"])).astype(int)
    cmp(d, "stop", "g", "user_id", "user_id", "L", f"止める率・並行 {ct} の中での深さ(6+ 対 0-5)", "同じ人の中", 1000, "‰")
pd.DataFrame(OUT).to_csv(f"{OUT_DIR}/parallel_depth.csv", index=False)


# ---------------------------------------------------------------- (M) 止めた中身は並行で変わるか
# 注意が割れていても止める回数は同じでも、止める「中身」が変わるかもしれない。
# 粗いずれ(場所・対象の取り違え)だけが残り、やり方・方針の直しが落ちるなら、
# 落ちる方こそ前もって書いておくべき判断になる。
print("== (M) 止めた中身 ==", flush=True)
KINDS = ["先に別の作業", "対象の指定", "場所の指定", "文面の指定", "やり方の指定", "不要",
         "待って・自分で", "誤りの指摘", "質問", "続けて", "中身なし"]
rt = con.sql(f"""select tool_call_id, label_k3, {', '.join('"' + k + '"' for k in KINDS)}
                 from 'data/derived/reason_types.parquet'""").df()
rj = calls[calls.reject == 1][["session_id", "user_id", "user_inferred", "turn_number", "tool_call_id",
                               f"conc_back_{W}"]]
# reason_types は tool_call_id が一意でない(1,874 行 / 1,813 id)ので、並べてから 1 つに絞る。
# 呼び出しの側にも、別のセッションで同じ tool_call_id が出ることがあるので many_to_one でつなぐ
# (その場合、理由の行はどちらの呼び出しにも同じものが付く。件数はごく少ない)
rt = rt.sort_values(["tool_call_id", "label_k3"]).drop_duplicates("tool_call_id", keep="first")
rj = rj.sort_values(["session_id", "turn_number", "tool_call_id"])
rj = rj.merge(rt, on="tool_call_id", how="inner", validate="many_to_one")
il = con.sql(f"""select session_id, ts, label_k3, {', '.join('"' + k + '"' for k in KINDS)}
                 from 'data/derived/interrupt_labels.parquet' where ts is not null""").df()
il = il.join(smap, on="session_id", how="inner")
il = cc.for_points(il, calls, windows=(W,))
st = pd.concat([rj.assign(経路="拒否"), il.assign(経路="中断")], ignore_index=True)
st["g"] = (st[f"conc_back_{W}"] >= 1).astype(int)
st["user_inferred"] = st.user_inferred.astype(bool)
SNM = st[~st.user_inferred & (st.label_k3 != "除外")]
print(f"  止め {len(SNM):,}(拒否 {int((SNM.経路 == '拒否').sum()):,}・中断 {int((SNM.経路 == '中断').sum()):,})"
      f"・{SNM.user_id.nunique()} 人。並行 {SNM.g.mean() * 100:.1f}%", flush=True)
mix = SNM.groupby("g")[KINDS].mean().T
mix.columns = ["単独", "並行"]
print((mix * 100).round(1).to_string(), flush=True)
mix.reset_index().to_csv(f"{OUT_DIR}/parallel_stopmix_table.csv", index=False)
for k in KINDS:
    SNM[k] = SNM[k].astype(float)
    cmp(SNM, k, "g", "user_id", "user_id", "M", f"止めた中身・{k}", "同じ人の中", 100, "%")
for lab in ("やめさせた", "直させた", "確認してから通した"):
    SNM["y"] = (SNM.label_k3 == lab).astype(int)
    cmp(SNM, "y", "g", "user_id", "user_id", "M", f"止めた後の形・{lab}", "同じ人の中", 100, "%")
# 11 の型を一度に見ているので、1 つだけ区間が 0 を外れるのは偶然でも起こりうる。
# 同じ人の中で並行の印を入れ替えた並べ替え(2,000 回)で、11 型の差の最大値の散らばりと比べる。
def within_diff(d, y, lab):
    a = d.groupby(["user_id", lab])[y].agg(["size", "sum"]).reset_index()
    n1 = a[a[lab] == 1].set_index("user_id")["size"]; s1 = a[a[lab] == 1].set_index("user_id")["sum"]
    n0 = a[a[lab] == 0].set_index("user_id")["size"]; s0 = a[a[lab] == 0].set_index("user_id")["sum"]
    u = n1.index.intersection(n0.index)
    if len(u) == 0:
        return np.nan
    w = (n1[u] * n0[u] / (n1[u] + n0[u])).to_numpy()
    p1 = (s1[u] / n1[u]).to_numpy(); p0 = (s0[u] / n0[u]).to_numpy()
    return float((w * (p1 - p0)).sum() / w.sum())


obs = np.array([abs(within_diff(SNM, k, "g")) for k in KINDS])
rngp = np.random.default_rng(SEED)
perm = SNM.copy()
mx = np.zeros(B)
for b in range(B):
    perm["gp"] = perm.groupby("user_id")["g"].transform(lambda x: rngp.permutation(x.to_numpy()))
    mx[b] = np.nanmax([abs(within_diff(perm, k, "gp")) for k in KINDS])
fw = {k: float((mx >= o).mean()) for k, o in zip(KINDS, obs)}
print("  11 型をまとめて見たときの p(最大統計量の並べ替え、2,000 回):", flush=True)
for k in KINDS:
    print(f"    {k}: 差 {within_diff(SNM, k, 'g') * 100:+.2f}pt  p_fw {fw[k]:.3f}", flush=True)
pd.DataFrame([dict(型=k, 差pt=within_diff(SNM, k, "g") * 100, p_familywise=fw[k]) for k in KINDS]).to_csv(
    f"{OUT_DIR}/parallel_stopmix_fw.csv", index=False)
pd.DataFrame(OUT).to_csv(f"{OUT_DIR}/parallel_stopmix.csv", index=False)
print("== 終わり(CCC5b)==", flush=True)

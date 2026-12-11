"""UUU3 の 2 本目: ファイル単位の手戻り(file_rework.py の出力)で、判定の精度を読み、人のやり方の比べ・正の対照・前の印との検出力の比べを出す。

何をしたか・使ったデータ・出力・再現手順・結果は file_rework.py の docstring にまとめた(この 2 本で 1 つの分析)。
  入力: data/derived/file_rework_items.parquet・file_rework_sessions.csv(file_rework.py)、data/derived/tool_calls_cond.parquet、
        data/swe-chat/conversations.parquet(テスト・ビルドの結果、読む例の前後の編集)、data/derived/outcome_power.csv
  出力: data/derived/file_rework.csv・file_rework_power.csv・file_rework_pos.csv、data/derived/audit_samples/file_rework_2026-12-07.csv
  再現: file_rework.py の後に docker compose run --rm -T app python analyses/outcome/file_rework_compare.py(seed 0)
"""
import difflib
import json
import warnings
import re

import duckdb

warnings.filterwarnings("ignore", "This pattern is interpreted")
import numpy as np
import pandas as pd

B, SEED = 2000, 0
K_MDE = 1.959964 + 0.841621
WIN = pd.Timedelta(days=14)
pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 500)
pd.set_option("display.max_columns", 40)
pd.set_option("display.max_colwidth", 90)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
rng = np.random.default_rng(SEED)

I = pd.read_parquet("data/derived/file_rework_items.parquet")
S = pd.read_csv("data/derived/file_rework_sessions.csv")
for c in ["st", "en", "next_st"]:
    S[c] = pd.to_datetime(S[c], utc=True, format="ISO8601")
S["window_ok"] = S.window_ok.astype(bool)
S["has_next"] = S.has_next.astype(bool)
for c in ["fix", "clean"]:
    S[c] = S[c].astype(bool)
print(f"足した行 {len(I)}、セッション {len(S)}", flush=True)

# ======================================================================
# (4) 判定の精度: 読む例
# ======================================================================
WS = re.compile(r"\s+")


def nl(x):
    return WS.sub(" ", x).strip()


def snippet(text, line, k=3):
    raw = (text or "").split("\n")
    for i, x in enumerate(raw):
        if nl(x) == line:
            return "\n".join(raw[max(0, i - k): i + k + 1])
    return "(行が見つからない)"


def near(text, line, k=3):
    """消した後の文字列の中で、消した行にいちばん近い行のまわり(読むため)。"""
    raw = (text or "").split("\n")
    nn = [nl(x) for x in raw]
    m = difflib.get_close_matches(line, nn, n=1, cutoff=0.4)
    if not m:
        return "(近い行なし) " + (text or "")[:600]
    i = nn.index(m[0])
    return "\n".join(raw[max(0, i - k): i + k + 1])


def call_inputs(ids):
    ids = sorted(set(i for i in ids if isinstance(i, str)))
    if not ids:
        return {}
    df = con.sql(f"""select tool_call_id, min(tool_name) tn, min(tool_input_json) j from 'data/swe-chat/conversations.parquet'
                     where turn_type = 'tool_use' and tool_call_id in ({','.join("'" + i + "'" for i in ids)}) group by 1""").df()
    out = {}
    for r in df.itertuples():
        d = json.loads(r.j)
        if r.tn == "Write":
            out[r.tool_call_id] = ("Write", "", d.get("content", ""), d.get("file_path"))
        elif r.tn == "Edit":
            out[r.tool_call_id] = ("Edit", d.get("old_string", ""), d.get("new_string", ""), d.get("file_path"))
        else:
            es = d.get("edits") or []
            out[r.tool_call_id] = ("MultiEdit", "\n".join(e.get("old_string", "") for e in es), "\n".join(e.get("new_string", "") for e in es), d.get("file_path"))
    return out


Sw = S.set_index("session_id")
okses = set(S[S.window_ok].session_id)
hits = I[(I.kind == "手戻り") & I.session_id.isin(okses)].sort_values("item_id")
h20 = hits.sample(20, random_state=0).sort_values("item_id")
# 当たらなかった例: 生きている足した行のうち、後 14 日以内に別のセッションが同じファイルに書き込んだもの(書き込みの跡 = 足し・消しの呼び出し)
live = I[(I.kind == "生きている") & I.session_id.isin(okses)].sort_values("item_id")
cand = live.sample(4000, random_state=0).sort_values("item_id")
evk = pd.concat([I[["key", "session_id", "add_call", "add_ts"]].rename(columns={"add_call": "call", "add_ts": "ts"}),
                 I[I.rem_call.notna()][["key", "rem_session", "rem_call", "rem_ts"]].rename(columns={"rem_session": "session_id", "rem_call": "call", "rem_ts": "ts"})])
evk = evk[evk.key.isin(set(cand.key))].drop_duplicates("call")
evk = evk.merge(S[["session_id", "st"]].rename(columns={"session_id": "s2", "st": "st2"}), left_on="session_id", right_on="s2")
cc = cand.merge(evk[["key", "s2", "call", "ts", "st2"]], on="key")
cc = cc[(cc.s2 != cc.session_id) & (cc.st2 > cc.st) & (cc.ts > cc.add_ts) & ((cc.ts - cc.en) <= WIN)]
later = cc.sort_values(["item_id", "ts", "call"]).groupby("item_id").call.agg(list)
n20 = cand[cand.item_id.isin(later.index)].head(20)
print(f"読む例: 手戻り {len(h20)}(全 {len(hits)})、当たらなかった {len(n20)}(候補 4,000 のうち後に同じファイルへの書き込みがある {later.size})")
ins = call_inputs(list(h20.add_call) + list(h20.rem_call) + list(n20.add_call) + [c for i in n20.item_id for c in later[i][:8]])

# 2026-12-07 に下の例を読んだ判断(item_id → (読み, 注))。読みは 正しい(本当に前の行を直した・消した / 当たらない例では本当に残っている)・誤り・不明
_C = "正しい"
JUDGED = {k: (_C, "") for k in [90852, 93376, 164734, 340094, 444276, 509045, 523422, 567375, 655331, 655939, 767531, 955655,
                                 1158515, 1301202, 1324200, 1842548, 2019800, 2052627]}
JUDGED.update({
    1726736: ("不明", "同じ行(observation_ctx.__enter__())がファイルに複数あり、消されたのが S の足した箇所か分からない(前後の文が違う)"),
    1928629: ("不明", "後の Write でファイルを薄い入口に書き直した。行が別のファイルへ移されたのか(移動)、消されたのか、ログからは分からない"),
})
# 当たらなかった例: 後の 14 日以内の別のセッションの Edit・Write はどれもその行に触れていないか、行を残していた(エージェントの Bash による書き換え・人の手の編集はログに見えない)
JUDGED.update({k: (_C, "後の書き込みは行に触れていない・行を残している") for k in [
    7898, 8851, 9162, 9424, 11285, 13052, 13511, 15179, 17380, 17444, 17579, 20426, 20711, 23276, 23310, 23375, 23912, 28052, 33296, 35049]})
aud = []
for r in h20.itertuples():
    a, rm = ins.get(r.add_call), ins.get(r.rem_call)
    aud.append(dict(種類="手戻り", item_id=r.item_id, key=r.key, 行=r.line, 足した=r.add_call, 消した=r.rem_call,
                    日数=round((r.rem_ts - r.add_ts).total_seconds() / 86400, 2),
                    足した時=snippet(a[2], r.line) if a else "", 後の_old=snippet(rm[1], r.line) if rm else "",
                    後の_new=f"[{rm[0]}] " + near(rm[2], r.line) if rm else ""))
for r in n20.itertuples():
    a = ins.get(r.add_call)
    ls = later[r.item_id]
    txt = []
    for c in ls[:8]:
        x = ins.get(c)
        if x is None:
            continue
        kind_, o, n, _ = x
        has_o = r.line in {nl(y) for y in o.split("\n")}
        has_n = r.line in {nl(y) for y in n.split("\n")}
        txt.append(f"[{kind_} {c}] old に行あり={has_o} new に行あり={has_n}")
        if has_o or has_n:
            txt.append("  old: " + snippet(o, r.line, 2).replace("\n", "⏎")[:400])
            txt.append("  new: " + (snippet(n, r.line, 2) if has_n else n[:600]).replace("\n", "⏎")[:600])
    aud.append(dict(種類="当たらなかった", item_id=r.item_id, key=r.key, 行=r.line, 足した=r.add_call, 消した="",
                    日数=np.nan, 足した時=snippet(a[2], r.line) if a else "", 後の_old="", 後の_new="\n".join(txt)[:3000]))
AUD = pd.DataFrame(aud)
AUD["読み"] = AUD.item_id.map(lambda x: JUDGED.get(x, ("", ""))[0])
AUD["注"] = AUD.item_id.map(lambda x: JUDGED.get(x, ("", ""))[1])
AUD.to_csv("data/derived/audit_samples/file_rework_2026-12-07.csv", index=False)
if JUDGED:
    print("精度:", AUD.groupby("種類").読み.value_counts().to_dict())

# ======================================================================
# 比べの道具(outcome_power.py の cmp を写し、件数の列 ncol を取れるように広げた)
# ======================================================================
OUT = []


def cmp(d, y, g, stratum, cluster, sec, name, ver, scale=100.0, unit="%", ncol=None):
    """g=1 − g=0 の層の中の差(重み n1*n0/(n1+n0))。y は和、ncol は件数(無ければ 1 行 1 件)。人を単位の bootstrap。"""
    d = d[d[y].notna() & d[g].notna() & d[stratum].notna() & d[cluster].notna()].copy()
    d["_n"] = 1.0 if ncol is None else d[ncol].astype(float)
    if stratum == cluster:
        d["_s"] = d[stratum]
        stratum = "_s"
    d = d.sort_values([cluster, stratum, g])
    a = d.groupby([cluster, stratum, g]).agg(size=("_n", "sum"), sum=(y, "sum")).reset_index()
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
    bs = np.array([est(rng.multinomial(nC, np.ones(nC) / nC).astype(float)) for _ in range(B)])
    bd, bb = bs[:, 0], bs[:, 1]
    keep = ~np.isnan(bd)
    bd, bb = bd[keep], bb[keep]
    with np.errstate(divide="ignore", invalid="ignore"):
        br = np.where(bb > 0, 1 + bd / np.where(bb > 0, bb, 1), np.where(bd > 0, np.inf, 1.0))
    br = np.sort(br)
    pct = lambda q: float(np.percentile(br, q, method="nearest"))  # noqa: E731
    se = bd.std(ddof=1)
    used = a.groupby(stratum)[g].transform("nunique") == 2
    au = a[used]
    u1 = au[au[g].astype(int) == 1]
    u0 = au[au[g].astype(int) == 0]
    lo90, hi90 = np.percentile(bd, [5, 95])
    eqm = max(abs(lo90), abs(hi90))
    row = dict(節=sec, 比べ=name, 版=ver, 尺度=unit,
               n_1=int(u1["size"].sum()), k_1=int(u1["sum"].sum()), n_0=int(u0["size"].sum()), k_0=int(u0["sum"].sum()),
               単位_1=int(d[d[g].astype(int) == 1].pipe(lambda x: x[x[stratum].isin(au[stratum])]).shape[0]),
               単位_0=int(d[d[g].astype(int) == 0].pipe(lambda x: x[x[stratum].isin(au[stratum])]).shape[0]),
               人=int(a.loc[used, cluster].nunique()), 層=int(a.loc[used, stratum].nunique()),
               もとの率=base * scale, 差=pt * scale, lo95=np.percentile(bd, 2.5) * scale, hi95=np.percentile(bd, 97.5) * scale,
               比=1 + pt / base if base > 0 else np.nan, 比lo95=pct(2.5), 比hi95=pct(97.5),
               lo90=lo90 * scale, hi90=hi90 * scale, SE=se * scale, MDE=K_MDE * se * scale,
               MDE相対=K_MDE * se / base if base > 0 else np.nan,
               同等25=bool(base > 0 and lo90 > -0.25 * base and hi90 < 0.25 * base),
               同等50=bool(base > 0 and lo90 > -0.5 * base and hi90 < 0.5 * base),
               同等の最小幅=eqm * scale, 同等の最小幅相対=eqm / base if base > 0 else np.nan)
    OUT.append(row)
    print(f"  [{sec}] {name} / {ver}: もと {row['もとの率']:.2f}{unit} 差 {row['差']:+.2f} [{row['lo95']:+.2f}, {row['hi95']:+.2f}] "
          f"比 {row['比']:.2f} [{row['比lo95']:.2f}, {row['比hi95']:.2f}] MDE {row['MDE']:.2f}({row['MDE相対'] * 100:.0f}%) "
          f"同等の最小幅 ±{row['同等の最小幅相対'] * 100:.0f}%  単位 {row['単位_1']} 対 {row['単位_0']} 人 {row['人']}", flush=True)
    return row


# ======================================================================
# (5) 人のやり方の比べ
# ======================================================================
print("\n========== (5) 人のやり方の比べ(結果 = ファイル単位の手戻り) ==========")
E0 = S[S.window_ok & (S.n_surv > 0) & S.user_id.notna() & S.repo.notna()].sort_values("session_id").reset_index(drop=True)
E0["ur"] = E0.user_id + "::" + E0.repo
E0["one"] = "all"
E0["eb"] = pd.qcut(E0.n_edit.rank(method="first"), 4, labels=False).astype(str)
E0["lb"] = pd.qcut(E0.n_surv.rank(method="first"), 3, labels=False).astype(str)
print(f"比べに使うセッション {len(E0)}(人 {E0.user_id.nunique()})、手戻りを受けた {E0.any_rw.mean() * 100:.1f}%、"
      f"後がある {int(E0.has_next.sum())}(その中 {E0[E0.has_next].any_rw.mean() * 100:.1f}%)")
YS = [("any_rw", None, 100, "%", "手戻りを受けたか(セッション)"), ("n_rw", "n_surv", 1000, "‰", "生き残った行のうち手戻りの割合(行)")]
for pop, D0 in [("全セッション", E0), ("後があるセッション", E0[E0.has_next])]:
    # 直させた 対 黙って通した
    d = D0[D0.fix | D0.clean].copy()
    d["g"] = d.fix.astype(int)
    d["st"] = d.ur + "|" + d.eb + "|" + d.lb
    for y, nc, sc_, u, lab in YS:
        nm = f"直させた・中断して指示(1)/黙って通した(0)・{lab}・{pop}"
        cmp(d, y, "g", "one", "user_id", "5", nm, "素", sc_, u, nc)
        cmp(d, y, "g", "ur", "user_id", "5", nm, "人×リポジトリの中", sc_, u, nc)
        cmp(d, y, "g", "st", "user_id", "5", nm, "人×リポジトリ×作業の大きさ", sc_, u, nc)
    # 画面 対 auto系
    d = D0[D0.modeg.isin(["画面", "auto系"])].copy()
    d["g"] = (d.modeg == "画面").astype(int)
    bu = d.groupby("user_id").g.nunique()
    db = d[d.user_id.isin(bu[bu == 2].index)]
    for y, nc, sc_, u, lab in YS:
        nm = f"確認画面の出うるモード(1)/auto系(0)・{lab}・{pop}"
        cmp(db, y, "g", "one", "user_id", "5", nm, "両方のモードの人・素", sc_, u, nc)
        cmp(d, y, "g", "user_id", "user_id", "5", nm, "同じ人の中", sc_, u, nc)
        cmp(d, y, "g", "ur", "user_id", "5", nm, "人×リポジトリの中", sc_, u, nc)
        cmp(d.assign(st=d.user_id + "|" + d.eb + "|" + d.lb), y, "g", "st", "user_id", "5", nm, "同じ人×作業の大きさ", sc_, u, nc)
    # merge の型
    d = D0[D0.mtype.isin(["人が持つ", "任せる"])].copy()
    d["g"] = (d.mtype == "人が持つ").astype(int)
    d["st"] = d.eb + "|" + d.lb
    print(f"  merge: リポジトリ 人が持つ {d[d.g == 1].mrepo.nunique()}・任せる {d[d.g == 0].mrepo.nunique()}、"
          f"両方の型を持つ人 {int((d.groupby('user_id').g.nunique() == 2).sum())}")
    for y, nc, sc_, u, lab in YS:
        nm = f"merge 人が持つ(1)/任せる(0)・{lab}・{pop}"
        cmp(d, y, "g", "one", "user_id", "5", nm, "素", sc_, u, nc)
        cmp(d, y, "g", "st", "user_id", "5", nm, "編集数×行数の層", sc_, u, nc)

# ======================================================================
# (6) 正の対照: テストが落ちたまま commit 対 通ってから commit
# ======================================================================
print("\n========== (6) 正の対照 ==========")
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
C = C[C.session_id.isin(okses)].sort_values(["idx", "session_id"]).reset_index(drop=True)
t_ = T[["session_id", "idx", "tfail"]].sort_values(["idx", "session_id"])
C["prev_fail"] = pd.merge_asof(C[["session_id", "idx"]], t_, on="idx", by="session_id", direction="backward", allow_exact_matches=False).tfail.to_numpy()
C = C.sort_values(["session_id", "idx"]).reset_index(drop=True)
C["prev_idx"] = C.groupby("session_id").idx.shift(1).fillna(-1).astype(int)
# 足した行 → 次の commit(同じセッション、足した呼び出しより後で最初の commit)
J = I[I.session_id.isin(set(C.session_id))][["item_id", "session_id", "ur", "add_idx", "rem_session", "rem_idx", "kind"]].copy()
J["add_idx"] = J.add_idx.astype("int64")
J = J.sort_values(["add_idx", "session_id"])
c_ = C[["session_id", "idx", "tool_call_id"]].rename(columns={"idx": "c_idx"}).sort_values(["c_idx", "session_id"])
J = pd.merge_asof(J, c_, left_on="add_idx", right_on="c_idx", by="session_id", direction="forward")
J = J[J.c_idx.notna()]
# commit の時点で生きていた行(その場の書き直しで commit より前に消えたものを除く)
J = J[~((J.kind == "その場の書き直し") & (J.rem_idx <= J.c_idx))]
J["rw"] = (J.kind == "手戻り").astype(int)
J["within_after"] = (J.kind == "その場の書き直し").astype(int)
CC = J.groupby("tool_call_id").agg(n_line=("item_id", "size"), n_rw=("rw", "sum"), n_wa=("within_after", "sum"), ur=("ur", "first"))
C = C.join(CC, on="tool_call_id")
C = C[C.n_line.notna() & C.prev_fail.notna()].copy()
C["any_rw"] = (C.n_rw > 0).astype(int)
C["any_wa"] = (C.n_wa > 0).astype(int)
C["g"] = C.prev_fail.astype(int)
C["one"] = "all"
C = C.sort_values("tool_call_id").reset_index(drop=True)
C["lb"] = pd.qcut(C.n_line.rank(method="first"), 3, labels=False).astype(str)
print(f"通った commit(観測窓あり・前にテストあり・足した行あり){len(C)}: 落ちたまま {int(C.g.sum())}・通ってから {int((1 - C.g).sum())}、人 {C.user_id.nunique()}")
C.to_csv("data/derived/file_rework_pos.csv", index=False)
nm = "正の対照: テストが落ちたまま commit(1)/通ってから commit(0)"
for y, nc, sc_, u, lab in [("any_rw", None, 100, "%", "後のセッションの手戻りを受けたか(commit)"),
                           ("n_rw", "n_line", 1000, "‰", "commit の行のうち後のセッションの手戻りの割合(行)"),
                           ("any_wa", None, 100, "%", "参考: 同じセッションで commit の後の書き直し(commit)")]:
    cmp(C, y, "g", "one", "user_id", "6", f"{nm}・{lab}", "素", sc_, u, nc)
    cmp(C, y, "g", "ur", "user_id", "6", f"{nm}・{lab}", "人×リポジトリの中", sc_, u, nc)
    cmp(C.assign(st=C.ur + "|" + C.lb), y, "g", "st", "user_id", "6", f"{nm}・{lab}", "人×リポジトリ×行数", sc_, u, nc)

R = pd.DataFrame(OUT)
R.to_csv("data/derived/file_rework.csv", index=False)

# ======================================================================
# (7) 前の印との検出力の比べ
# ======================================================================
print("\n========== (7) 前の印(負債・次のセッションのテスト失敗)との比べ ==========")
OP = pd.read_csv("data/derived/outcome_power.csv")
pick = [
    ("直させた", "直させた・中断して指示(1)/黙って通した(0)・負債 debt_strict(agent_only の書き込み)", ["人×リポジトリの中", "人×リポジトリ×作業の大きさ"]),
    ("直させた", "直させた・中断して指示(1)/黙って通した(0)・次のセッションの最初のテスト・ビルドの失敗", ["人×リポジトリの中", "人×リポジトリ×編集数×テスト回数"]),
    ("画面", "確認画面で通した(1)/auto系(0)・commit の負債(commit 単位)", ["同じ人の中"]),
    ("画面", "確認画面で通した(1)/auto系(0)(セッションの最頻モード)・次のセッションの最初のテスト・ビルドの失敗", ["素", "人×リポジトリの中"]),
    ("merge", "merge 人が持つ(1)/任せる(0)・負債 debt_strict(agent_only の書き込み)", ["素", "規模・期間・エージェント割合・言語の層"]),
    ("merge", "merge 人が持つ(1)/任せる(0)・次のセッションの最初のテスト・ビルドの失敗", ["素", "編集数×ファイル数×テスト回数の層"]),
    ("正の対照", "正の対照: テストが落ちたまま commit(1)/通ってから commit(0)・負債 debt_strict(件名・発話、気づきに頼る)", ["素", "人×リポジトリの中"]),
    ("正の対照", "正の対照: テストが落ちたまま commit(1)/通ってから commit(0)・次のセッションの最初のテストの失敗(気づきに頼らない)", ["素", "人×リポジトリの中"]),
]
old = []
for k, nm, vers in pick:
    x = OP[(OP.比べ == nm) & OP.版.isin(vers)].copy()
    x.insert(0, "やり方", k)
    x.insert(1, "印", "前の印(負債)" if "負債" in nm else "前の印(次のセッションのテスト失敗)")
    old.append(x)
new = R.copy()
new.insert(0, "やり方", np.select([new.比べ.str.startswith("直させた"), new.比べ.str.startswith("確認画面"), new.比べ.str.startswith("merge"),
                                    new.比べ.str.startswith("正の対照")], ["直させた", "画面", "merge", "正の対照"], ""))
new.insert(1, "印", np.where(new.比べ.str.contains("行のうち"), "手戻り(行)", np.where(new.比べ.str.contains("参考"), "参考", "手戻り(セッション・commit)")))
PW = pd.concat(old + [new], ignore_index=True)
PW = PW[PW["MDE相対"].notna()].copy()
for tgt in [0.25, 0.5]:
    PW[f"要る人数_{int(tgt * 100)}"] = np.ceil(PW["人"] * (PW["MDE相対"] / tgt) ** 2).astype(int)
cols = ["やり方", "印", "比べ", "版", "尺度", "人", "n_1", "n_0", "もとの率", "差", "lo95", "hi95", "比", "MDE相対", "同等の最小幅相対", "要る人数_25", "要る人数_50"]
PW = PW[cols]
PW.to_csv("data/derived/file_rework_power.csv", index=False)
print(PW.drop(columns=["比べ"]).round(3).to_string(index=False))

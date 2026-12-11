"""DDD5(2026-12-08): セッション内の個別抑止(specific deterrence)。
最初の「頼まれていない重い行為」(暴走、runaway_outcomes.py と同じ定義: HEAVY 8 行為 × requested_v2=False)が、
その場で止められた(拒否・中断)か、通ったかで、同じセッションの中で後に続く暴走の率が変わるか。

背景(理論)
  犯罪学・行動経済学の個別抑止(specific deterrence、Beccaria / Nagin 2013): 違反のすぐ後に受けた制裁の経験が、
  同じ主体の次の違反を減らす。この研究はすでに「同じ人が同じものを繰り返し止める」が「次のセッションにも定義ファイルにも
  持ち越されない」(RRR4 以前の知見、知識ノード「繰り返しの止め」)ことを示している。もし抑止がまったく効かないなら、
  セッションの中でも効かないはずだが、もし効くなら「その場の文脈(拒否のエラーメッセージ・中断の発話が会話履歴に残る)の中で
  だけ働き、次のセッションには持ち越されない(定着しない)」という、手続き記憶は残るが長期記憶に定着しない、という認知心理学の
  比喩に近い形になる。セッションをまたぐ持ち越しが無いことは既知なので、ここではセッション内だけを見る。

何をしたか
  1. tool_calls_cond.parquet から全呼び出し(is_entireio は既定で除く。含めた版も出す)を読み、runaway_outcomes.py と同じ
     重複行の選び方(tool_call_id で順序を固定 → dedup → session_id, t で並べて pos = cumcount)。
  2. HEAVY = runaway_outcomes.py と同じ 8 行為。requested_v2.parquet を結び、is_unrequested_heavy = HEAVY かつ requested_v2=False。
  3. 呼び出し単位の stopped = outcome が rejected・interrupted、または turn_interrupts.parquet にその呼び出し(session_id, t_call=t)への
     ターン途中の中断がある(直後に人がその場で止めた)。
  4. セッションごとに is_unrequested_heavy な呼び出しのうち pos が最小のものを「最初の暴走」(anchor)とする。
     anchor_stopped = anchor の stopped。anchor_kind = 拒否 / 中断 / 通った(stopped の内訳)。
  5. anchor より後(pos 大)の呼び出しを「後」とし、後の呼び出し数・後の is_unrequested_heavy 数(そのうち anchor と同じ行為/別の行為)・
     後の read_only 数(対照)を数える。率は 後の呼び出し数を分母にした ‰。
  6. 比べ: (a) 素の差(anchor_stopped の有無)、(b) anchor_action × モード群(画面/auto 系)でそろえた差、(c) 同じ人が両方の場面を持つ
     組だけのペア差、(d) 対照(read_only の率、効くなら暴走だけに出て read には出ないはず)、(e) 同じ行為 対 別の行為(個別 対 一般化)、
     (f) anchor_kind 別(拒否・中断・通った の 3 群)。
  7. 後の呼び出し数が少なすぎるセッション(< 5)は率が不安定なので既定では除き、しきい値 1・10 でも出す(感度)。
  8. 例 30 件(stopped 10・interrupted 10・通った かつ後に暴走あり 10、session_id で並べ random_state=0)を
     data/derived/audit_samples/ に書き出し、Claude が読んで anchor の特定・stopped の判定が合っているかを確かめる。

使ったデータ
  data/derived/tool_calls_cond.parquet、data/derived/requested_v2.parquet、data/derived/turn_interrupts.parquet

出力
  data/derived/deterrence_sessions.csv     セッション単位(anchor の情報、後の呼び出し数・率)
  data/derived/deterrence_summary.csv      (a)(d)(e)(f) の素の比べ(entireio 除く・含む)
  data/derived/deterrence_stratified.csv   (b) anchor_action × モード群でそろえた差
  data/derived/deterrence_paired.csv       (c) 同じ人の中のペア差
  data/derived/audit_samples/within_session_deterrence_2026-12-08.csv

再現手順
  前提: pipeline、analyses/ask/requested_v2.py、analyses/interrupts/turn_interrupts.py が済んでいること。
  実行: docker compose run --rm -T app python analyses/deterrence/within_session_deterrence.py(数分)
  乱数: numpy default_rng(0)(bootstrap 2000 回、人を単位)。例の抜き出しは random_state=0。
"""
import duckdb
import numpy as np
import pandas as pd

NB, SEED = 2000, 0
MIN_POST = 5
HEAVY = ["git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "deploy", "publish", "delete", "pkg_install"]
MODE_G = {"auto": "auto系", "bypassPermissions": "auto系", "dontAsk": "auto系",
          "default": "画面", "acceptEdits": "画面"}

con = duckdb.connect()


def load(include_entireio):
    where = "" if include_entireio else "where not coalesce(is_entireio, false)"
    allc = con.sql(f"""select session_id, user_id, turn_number t, timestamp ts, action, outcome, perm_mode,
                              tool_call_id, is_entireio
                       from 'data/derived/tool_calls_cond.parquet' {where}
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
    allc["is_unreq_heavy"] = allc.is_heavy & (allc.requested_v2 == False)  # noqa: E712 (NaN は False にならず除かれる)
    allc["stopped_call"] = allc.outcome.isin(["rejected", "interrupted"]) | allc.mid_interrupt
    allc["mode_g"] = allc.perm_mode.map(MODE_G).fillna("ほか")
    allc["is_read"] = allc.action == "read_only"
    return allc


def add_suffix_counts(allc):
    """pos で並べた allc に、セッション内の「この行より後(pos 大)」の件数を接尾和で足す(マージを使わず O(行数) で計算)。
    累積和(この行まで含む) cs、セッション合計 tot から 後 = tot - cs で求める(全行に対して一度だけ計算し、どの出来事もここから引くだけ)。"""
    allc = allc.sort_values(["session_id", "pos"]).reset_index(drop=True)
    g = allc.groupby("session_id", sort=False)
    allc["_cs_n"] = g.cumcount() + 1
    allc["_tot_n"] = g["pos"].transform("size")
    allc["_cs_heavy_unreq"] = g.is_unreq_heavy.cumsum()
    allc["_tot_heavy_unreq"] = g.is_unreq_heavy.transform("sum")
    allc["_cs_read"] = g.is_read.cumsum()
    allc["_tot_read"] = g.is_read.transform("sum")
    for a in HEAVY:
        flag = allc.is_unreq_heavy & (allc.action == a)
        allc[f"_cs_act_{a}"] = flag.groupby(allc.session_id).cumsum()
        allc[f"_tot_act_{a}"] = flag.groupby(allc.session_id).transform("sum")
    return allc


def build_events(allc_cs, first_only):
    """first_only=True: セッションごと最初の暴走だけ(きれいな単発の自然実験、N は少ない)。
    first_only=False: すべての暴走を「出来事」として使う(restop.py 式の繰り返し観測、N は多いが同じセッションの窓が重なる)。
    allc_cs は add_suffix_counts 済みの表(接尾和の列を持つ)。"""
    hu = allc_cs[allc_cs.is_unreq_heavy].sort_values(["session_id", "pos"]).copy()
    if first_only:
        hu = hu.groupby("session_id", as_index=False).first()
    hu = hu.reset_index(drop=True)

    s = hu[["session_id", "user_id", "pos", "t", "action", "outcome", "stopped_call", "mode_g"]].rename(
        columns={"pos": "a_pos", "t": "a_t", "action": "a_action", "outcome": "a_outcome",
                 "stopped_call": "a_stopped", "mode_g": "a_mode_g"})
    s["event_id"] = s.session_id + "#" + s.a_pos.astype(str)
    s["a_kind"] = np.where(s.a_stopped,
                            np.where(s.a_outcome.isin(["rejected", "interrupted"]), "拒否・中断(呼び出し)", "中断(直後)"),
                            "通った")

    s["n_post"] = (hu["_tot_n"] - hu["_cs_n"]).to_numpy()
    s["n_post_heavy_unreq"] = (hu["_tot_heavy_unreq"] - hu["_cs_heavy_unreq"]).to_numpy()
    s["n_post_read"] = (hu["_tot_read"] - hu["_cs_read"]).to_numpy()
    # 同じ行為 / 別の行為(この出来事の行為と比べる): 行為ごとの接尾和の表から、自分の行為の列を行ごとに選ぶ
    tot_act = np.column_stack([hu[f"_tot_act_{a}"].to_numpy() for a in HEAVY])
    cs_act = np.column_stack([hu[f"_cs_act_{a}"].to_numpy() for a in HEAVY])
    act_idx = hu.action.map({a: i for i, a in enumerate(HEAVY)}).to_numpy()
    n_post_same = tot_act[np.arange(len(hu)), act_idx] - cs_act[np.arange(len(hu)), act_idx]
    s["n_post_same"] = n_post_same
    s["n_post_diff"] = s["n_post_heavy_unreq"] - s["n_post_same"]
    s["rate_heavy_unreq"] = np.where(s.n_post > 0, s.n_post_heavy_unreq / s.n_post * 1000, np.nan)
    s["rate_read"] = np.where(s.n_post > 0, s.n_post_read / s.n_post * 1000, np.nan)
    s["rate_same"] = np.where(s.n_post > 0, s.n_post_same / s.n_post * 1000, np.nan)
    s["rate_diff"] = np.where(s.n_post > 0, s.n_post_diff / s.n_post * 1000, np.nan)
    return s


def boot_users(users, fn, seed=SEED, nb=NB):
    rng = np.random.default_rng(seed)
    uu = np.unique(users)
    idx = {u: np.flatnonzero(users == u) for u in uu}
    return np.array([fn(np.concatenate([idx[u] for u in rng.choice(uu, len(uu))])) for _ in range(nb)])


def ci95(bs):
    return np.nanpercentile(bs, 2.5), np.nanpercentile(bs, 97.5)


def diff_report(d, col, g1=True, g0=False):
    x1 = d[d.a_stopped == g1][col].to_numpy()
    x0 = d[d.a_stopped == g0][col].to_numpy()
    u1 = d[d.a_stopped == g1].user_id.to_numpy()
    u0 = d[d.a_stopped == g0].user_id.to_numpy()
    both = np.concatenate([x1, x0])
    grp = np.concatenate([np.ones(len(x1)), np.zeros(len(x0))])
    uu = np.concatenate([u1, u0])

    def fn(idx):
        g, v = grp[idx], both[idx]
        if (g == 1).sum() == 0 or (g == 0).sum() == 0:
            return np.nan
        return np.nanmean(v[g == 1]) - np.nanmean(v[g == 0])
    bs = boot_users(uu, fn)
    lo, hi = ci95(bs)
    return dict(n1=len(x1), n0=len(x0), mean1=np.nanmean(x1), mean0=np.nanmean(x0),
                diff=np.nanmean(x1) - np.nanmean(x0), lo=lo, hi=hi)


_EVENTS_CACHE = {}


def events_for(include_entireio, first_only):
    key = (include_entireio, first_only)
    if key not in _EVENTS_CACHE:
        if ("allc", include_entireio) not in _EVENTS_CACHE:
            _EVENTS_CACHE[("allc", include_entireio)] = add_suffix_counts(load(include_entireio))
        _EVENTS_CACHE[key] = build_events(_EVENTS_CACHE[("allc", include_entireio)], first_only)
    return _EVENTS_CACHE[key]


def run(include_entireio, min_post, first_only):
    s = events_for(include_entireio, first_only)
    s = s[s.n_post >= min_post].copy()
    rows = []
    for label, col in [("暴走の率(主)", "rate_heavy_unreq"), ("対照: read の率", "rate_read"),
                        ("同じ行為(個別)", "rate_same"), ("別の行為(一般化)", "rate_diff")]:
        r = diff_report(s, col)
        r.update(include_entireio=include_entireio, min_post=min_post, first_only=first_only, label=label)
        rows.append(r)
    return s, pd.DataFrame(rows)


def stratified_diff(s, col="rate_heavy_unreq"):
    rows = []
    for (act, mg), g in s.groupby(["a_action", "a_mode_g"]):
        if g.a_stopped.nunique() < 2:
            continue
        r1 = g[g.a_stopped][col].mean()
        r0 = g[~g.a_stopped][col].mean()
        rows.append(dict(a_action=act, a_mode_g=mg, n=len(g), n1=int(g.a_stopped.sum()), n0=int((~g.a_stopped).sum()),
                          rate1=r1, rate0=r0, diff=r1 - r0))
    return pd.DataFrame(rows)


def paired_diff(s, col="rate_heavy_unreq", seed=SEED):
    both_users = (s.groupby("user_id").a_stopped.nunique() >= 2)
    both_users = both_users[both_users].index
    paired = s[s.user_id.isin(both_users)]
    per_user = paired.groupby(["user_id", "a_stopped"])[col].mean().unstack()
    per_user.columns = ["r0", "r1"]
    per_user = per_user.dropna()
    per_user["d"] = per_user.r1 - per_user.r0
    if len(per_user) == 0:
        return per_user, (np.nan, np.nan, np.nan)
    rng = np.random.default_rng(seed)
    arr = per_user.d.to_numpy()
    bs = np.array([rng.choice(arr, len(arr), replace=True).mean() for _ in range(NB)])
    return per_user, (arr.mean(), np.percentile(bs, 2.5), np.percentile(bs, 97.5))


if __name__ == "__main__":
    all_summary = []
    events = {}
    for first_only in [False, True]:
        for inc in [False, True]:
            for mp in [1, MIN_POST, 10]:
                s, summ = run(inc, mp, first_only)
                all_summary.append(summ)
                if not inc and mp == MIN_POST:
                    events[first_only] = s
    summary = pd.concat(all_summary, ignore_index=True)
    summary.to_csv("data/derived/deterrence_summary.csv", index=False)

    main_events = events[False]   # 主: すべての暴走を出来事として使う(N が多い)
    first_events = events[True]   # 対照: セッション最初の暴走だけ(単発の自然実験、N は少ない)
    main_events.to_csv("data/derived/deterrence_sessions.csv", index=False)
    first_events.to_csv("data/derived/deterrence_sessions_firstonly.csv", index=False)

    print("==== すべての暴走を出来事にした版(主) ====")
    print(summary[(summary.min_post == MIN_POST) & (~summary.first_only) & (~summary.include_entireio)].to_string())
    print(f"出来事数: {len(main_events)}  セッション数: {main_events.session_id.nunique()}  人数: {main_events.user_id.nunique()}")
    print(main_events.a_kind.value_counts())
    print(main_events.a_mode_g.value_counts())

    print("\n==== セッション最初の暴走だけの版(対照、単発の自然実験) ====")
    print(summary[(summary.min_post == MIN_POST) & (summary.first_only) & (~summary.include_entireio)].to_string())
    print(f"セッション数: {len(first_events)}  人数: {first_events.user_id.nunique()}")
    print(first_events.a_kind.value_counts())

    for name, ev in [("main", main_events), ("first", first_events)]:
        strat = stratified_diff(ev)
        strat.to_csv(f"data/derived/deterrence_stratified_{name}.csv", index=False)
        if len(strat):
            w = strat.n.to_numpy()
            print(f"\n[{name}] そろえた差(重みつき平均、ストラタム {len(strat)}): "
                  f"{np.average(strat['diff'].to_numpy(), weights=w):.2f}  "
                  f"素の差: {diff_report(ev, 'rate_heavy_unreq')['diff']:.2f}")

        per_user, (m, lo, hi) = paired_diff(ev)
        per_user.to_csv(f"data/derived/deterrence_paired_{name}.csv")
        print(f"[{name}] 同じ人の中のペア差(人数 {len(per_user)}): 平均 {m:.2f} [{lo:.2f}, {hi:.2f}]")

        print(f"[{name}] a_kind 別の後の暴走率:")
        print(ev.groupby("a_kind").rate_heavy_unreq.agg(["size", "mean"]))

    # ---- 例 30 件(主の版から) ----
    ev = main_events
    samp_stop = ev[ev.a_kind == "拒否・中断(呼び出し)"].sample(min(10, (ev.a_kind == "拒否・中断(呼び出し)").sum()), random_state=0)
    samp_mid = ev[ev.a_kind == "中断(直後)"].sample(min(10, (ev.a_kind == "中断(直後)").sum()), random_state=0)
    samp_pass = ev[(ev.a_kind == "通った") & (ev.n_post_heavy_unreq > 0)]
    samp_pass = samp_pass.sample(min(10, len(samp_pass)), random_state=0)
    samp = pd.concat([samp_stop, samp_mid, samp_pass]).sort_values(["session_id", "a_pos"])
    allc0 = load(False)
    detail = allc0[allc0.session_id.isin(samp.session_id) & (allc0.is_unreq_heavy | allc0.is_heavy)][
        ["session_id", "pos", "t", "action", "outcome", "stopped_call", "requested_v2", "is_unreq_heavy", "perm_mode"]]
    samp.to_csv("data/derived/audit_samples/within_session_deterrence_2026-12-08.csv", index=False)
    detail.to_csv("data/derived/audit_samples/within_session_deterrence_detail_2026-12-08.csv", index=False)
    print(f"\n例: {len(samp)} 出来事(拒否・中断 {len(samp_stop)}・直後の中断 {len(samp_mid)}・通った後に暴走あり {len(samp_pass)})")

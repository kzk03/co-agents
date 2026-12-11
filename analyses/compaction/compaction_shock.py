"""AAA5: 会話の要約(compaction)をエージェントの記憶を切る衝撃として使い、人の介入が増えるか・前に止めた行為をまたやるかを見る。

問い: 文脈があふれて自動で要約されると、エージェントはそれまでの会話を要約文でしか持たない。そのとき
  (a) 人が前に止めた行為を、エージェントがまたやるか(人の判断が要約をまたいで残るか)
  (b) 人の止め(拒否・ツール中の中断)・ターン途中の中断・人の発話が増えるか(人が言い直す必要が出るか)
を、同じセッションの要約の前後で比べ、要約の無いセッションの同じ位置(偽の要約)の前後の差を引く(差の差)。

何をするか:
  1. 要約の印: conversations の system_event の compact_boundary(compactMetadata.trigger = auto / manual、preTokens)。
     自動(auto)は文脈の長さで起きるので人が時機を選んでいない。人の /compact(manual)は別に出す。
  2. 呼び出しの並び: tool_calls_cond(entireio を除く)をセッションごとに turn_number で並べ、k = 0, 1, 2, ...。
     要約の位置 k_e = その要約より前の呼び出しの数。窓は前後 W=40 呼び出し。窓の中に別の要約がある所は切る。
     前・後とも 10 呼び出し以上ある要約だけ使う。
  3. 呼び出しごとの印:
     止め = outcome が rejected / interrupted(確認画面での拒否・ツール中の中断)
     ターン途中の中断 = turn_interrupts の t_call がその呼び出し(その呼び出しの後に人が中断)
     人の発話 = 直前の呼び出しとの間に人の発話(user_prompt のうち、中断の印・コマンドの出力・差し込みの形を除く)がある
     読み直し(衝撃の確かめ) = Read で、同じセッションでもう読んだ(か編集した)ファイルを読む
     前に止めた行為 = 同じセッションで、それより前に人が止めた action_c と同じ action_c の呼び出し
       (前に止めがある要約だけ。止めの後 W 呼び出しは数えない場合も出す)
  4. 偽の要約: 要約が 1 回も無いセッションで、本物の k_e ごとに、呼び出しが k_e + 10 以上あるセッションを 1 つ選び(seed 0)、
     その k_e を偽の位置にする(本物と同じ位置の分布)。
  5. 差: 要約ごとに(後の率 − 前の率)、それを本物と偽で平均して引く。区間は人を単位に 2000 回の bootstrap(seed 0)。
     出来事の図(前後 10 呼び出しずつの区間の率)も出す。
  6. 仕組み: 前に止めた行為があった要約について、要約文にその行為の語が出るか(決まった語の表)と、人の拒否・中断を書いた語
     (rejected・declined・interrupted・"user said"・"do not"・"don't"・"instead")が出るかで分け、後にまたやる率を比べる。
  7. 例: 前に止めた行為を要約の後にまたやった呼び出しを 15 件(seed 0)、止めの時の人の言葉と要約文の該当部分と一緒に書き出す。

使ったデータ: data/swe-chat/conversations.parquet、data/derived/tool_calls_cond.parquet、data/derived/turn_interrupts.parquet
出力: data/derived/compaction_events.parquet(要約 1 回 1 行)、compaction_did.csv(差の差)、compaction_eventstudy.csv(図の点)、
      compaction_mechanism.csv、data/derived/audit_samples/compaction_repeat_2026-12-08.csv(読む例)
再現: docker compose run --rm -T app python analyses/compaction/compaction_shock.py
"""
import re

import duckdb
import numpy as np
import pandas as pd

W = 40
MIN_SIDE = 10
B = 2000
con = duckdb.connect()
con.sql("set threads=8")

# ---------- 1. 要約の印 ----------
cp = con.sql(r"""select session_id, turn_number tc,
    regexp_extract(content, '"trigger": ?"(\w+)"', 1) trig,
    try_cast(regexp_extract(content, '"preTokens": ?(\d+)', 1) as bigint) pre_tokens
  from 'data/swe-chat/conversations.parquet'
  where agent = 'Claude Code' and turn_type = 'system_event' and content like '%compactMetadata%'""").df()
summ = con.sql("""select session_id, turn_number ts_, content summary from 'data/swe-chat/conversations.parquet'
  where agent = 'Claude Code' and turn_type = 'system_injected'
    and content like 'This session is being continued from a previous conversation%'""").df()

# ---------- 2. 呼び出しの並び ----------
calls = con.sql("""select session_id, user_id, turn_number t, tool_name, file_path, action_c, outcome, perm_mode, feedback, command
  from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
calls = calls.sort_values(["session_id", "t"], kind="stable").reset_index(drop=True)
calls["k"] = calls.groupby("session_id").cumcount()
calls["stop"] = calls.outcome.isin(["rejected", "interrupted"])

ti = con.sql("select session_id, t_call from 'data/derived/turn_interrupts.parquet' where t_call is not null").df()
ti = ti.groupby(["session_id", "t_call"]).size().rename("n_ti").reset_index()
calls = calls.merge(ti, left_on=["session_id", "t"], right_on=["session_id", "t_call"], how="left").drop(columns="t_call")
calls["turn_int"] = calls.n_ti.fillna(0) > 0

up = con.sql(r"""select session_id, turn_number tp from 'data/swe-chat/conversations.parquet'
  where agent = 'Claude Code' and role = 'user' and turn_type = 'user_prompt'
    and not regexp_matches(ltrim(content), '^(\[Request interrupted|<command-|<local-command|<system-reminder>|<task-notification>|<bash-|Caveat:)')""").df()
# 直前の呼び出しとの間に人の発話があるか
calls["t_prev"] = calls.groupby("session_id").t.shift(1).fillna(-1)
upd = {s: np.sort(g.tp.to_numpy()) for s, g in up.groupby("session_id")}


def has_prompt(s, a, b):
    x = upd.get(s)
    if x is None:
        return False
    i = np.searchsorted(x, a, side="right")
    return i < len(x) and x[i] < b


calls["human_msg"] = [has_prompt(s, a, b) for s, a, b in zip(calls.session_id, calls.t_prev, calls.t)]

# 読み直し: Read で同じセッションでもう触ったファイル
fp = calls.file_path.where(calls.tool_name.isin(["Read", "Edit", "Write", "MultiEdit", "NotebookEdit"]))
seen = calls.assign(fp=fp).dropna(subset=["fp"]).groupby(["session_id", "fp"]).cumcount()
calls["reread"] = False
idx = seen.index
calls.loc[idx, "reread"] = (seen > 0).to_numpy() & (calls.loc[idx, "tool_name"] == "Read").to_numpy()

# 前に止めた行為: それより前にこのセッションで止められた action_c
calls["prior_stopped"] = False
calls["since_stop"] = np.nan
for s, g in calls[calls.session_id.isin(calls.loc[calls.stop, "session_id"].unique())].groupby("session_id"):
    stopped = {}
    ps, ss = [], []
    for k, a, st in zip(g.k, g.action_c, g.stop):
        ps.append(a in stopped)
        ss.append(k - stopped[a] if a in stopped else np.nan)
        if st:
            stopped[a] = k
    calls.loc[g.index, "prior_stopped"] = ps
    calls.loc[g.index, "since_stop"] = ss

# 要約の位置
cp = cp.merge(calls.groupby("session_id").size().rename("n_calls"), on="session_id")
tk = {s: g.t.to_numpy() for s, g in calls.groupby("session_id")}
cp["k_e"] = [int(np.searchsorted(tk[s], tc)) for s, tc in zip(cp.session_id, cp.tc)]
cp = cp.sort_values(["session_id", "tc"]).reset_index(drop=True)
cp["k_prev"] = cp.groupby("session_id").k_e.shift(1).fillna(-1e9)
cp["k_next"] = cp.groupby("session_id").k_e.shift(-1).fillna(1e9)
cp["lo"] = np.maximum(cp.k_e - W, np.maximum(cp.k_prev, 0))
cp["hi"] = np.minimum(cp.k_e + W, np.minimum(cp.k_next, cp.n_calls))
cp["n_before"] = cp.k_e - cp.lo
cp["n_after"] = cp.hi - cp.k_e
uid = calls.groupby("session_id").user_id.first()
cp["user_id"] = cp.session_id.map(uid)
# 要約文(境目の直後の差し込み)
sm = summ.sort_values(["session_id", "ts_"])
cp = pd.merge_asof(cp.sort_values("tc"), sm.sort_values("ts_"), left_on="tc", right_on="ts_", by="session_id",
                   direction="forward", tolerance=5)
cp = cp.sort_values(["session_id", "tc"]).reset_index(drop=True)

# ---------- 4. 偽の要約 ----------
comp_sessions = set(cp.session_id)
nc = calls[~calls.session_id.isin(comp_sessions)].groupby("session_id").size()
rng = np.random.default_rng(0)
ev = cp[(cp.n_before >= MIN_SIDE) & (cp.n_after >= MIN_SIDE)].copy()
ev["kind"] = ev.trig
fake = []
nc_ids, nc_n = nc.index.to_numpy(), nc.to_numpy()
for r in ev.itertuples():
    pool = nc_ids[nc_n >= r.k_e + MIN_SIDE]
    if len(pool) == 0:
        continue
    s = pool[rng.integers(len(pool))]
    fake.append(dict(session_id=s, k_e=r.k_e, lo=max(r.k_e - W, 0), hi=min(r.k_e + W, nc[s]), kind="偽(" + r.trig + ")",
                     user_id=uid[s], trig=r.trig))
fake = pd.DataFrame(fake)
fake = fake[(fake.k_e - fake.lo >= MIN_SIDE) & (fake.hi - fake.k_e >= MIN_SIDE)]
allev = pd.concat([ev[["session_id", "k_e", "lo", "hi", "kind", "user_id", "trig"]], fake], ignore_index=True)
allev["eid"] = np.arange(len(allev))

# 窓の中の呼び出し
cs = calls.set_index(["session_id", "k"])
rows = []
for r in allev.itertuples():
    g = calls.iloc[0:0]
for s, evs in allev.groupby("session_id"):
    g = calls[calls.session_id == s] if False else None
calls_by = {s: g for s, g in calls[calls.session_id.isin(set(allev.session_id))].groupby("session_id")}
win = []
for r in allev.itertuples():
    g = calls_by[r.session_id]
    w = g[(g.k >= r.lo) & (g.k < r.hi)].copy()
    w["rel"] = w.k - r.k_e
    w["after"] = w.rel >= 0
    w["eid"], w["kind"], w["ev_user"] = r.eid, r.kind, r.user_id
    win.append(w)
win = pd.concat(win, ignore_index=True)
OUT = ["stop", "turn_int", "human_msg", "reread", "prior_stopped"]
win[OUT] = win[OUT].astype(float)
win[["session_id", "user_id", "k", "rel", "after", "eid", "kind", "tool_name", "action_c", "perm_mode", "outcome"] + OUT].to_parquet("data/derived/compaction_windows.parquet")
# 前に止めがある窓: 要約より前に止めがあったか(前に止めた行為の比べはこの窓だけ)
had_prior = win[(~win.after)].groupby("eid").apply(lambda g: (g.since_stop.notna() | g.stop.astype(bool)).any(), include_groups=False)
# 要約より前に、そのセッションで止めがあったかは窓の外も含めて見る
first_stop_k = calls[calls.stop].groupby("session_id").k.min()
allev["prior_stop"] = [first_stop_k.get(s, 1e9) < k for s, k in zip(allev.session_id, allev.k_e)]


allev.to_parquet("data/derived/compaction_allevents.parquet")

# ---------- 5. 差の差 ----------
def ev_diff(win, out, eids=None):
    w = win if eids is None else win[win.eid.isin(eids)]
    m = w.groupby(["eid", "after"])[out].mean().unstack()
    m = m.dropna()
    return (m[True] - m[False]), m


res = []
ES = []
for out in OUT:
    for base in ["auto", "manual"]:
        sel_real = allev[(allev.kind == base)]
        sel_fake = allev[(allev.kind == f"偽({base})")]
        if out == "prior_stopped":
            sel_real = sel_real[sel_real.prior_stop]
            sel_fake = sel_fake[sel_fake.prior_stop]
        dr, mr = ev_diff(win, out, set(sel_real.eid))
        df_, mf = ev_diff(win, out, set(sel_fake.eid))
        er = allev.set_index("eid").loc[dr.index, "user_id"]
        ef = allev.set_index("eid").loc[df_.index, "user_id"]
        users = np.array(sorted(set(er) | set(ef)))
        # 人ごとにまとめた和と数で bootstrap
        def agg(d, e):
            t = pd.DataFrame({"d": d.values, "u": e.values}).groupby("u").d.agg(["sum", "count"])
            return t.reindex(users).fillna(0)
        ar, af = agg(dr, er), agg(df_, ef)
        est = ar["sum"].sum() / ar["count"].sum() - af["sum"].sum() / af["count"].sum()
        bs = []
        for _ in range(B):
            ii = rng.integers(len(users), size=len(users))
            a, f = ar.iloc[ii], af.iloc[ii]
            if a["count"].sum() == 0 or f["count"].sum() == 0:
                continue
            bs.append(a["sum"].sum() / a["count"].sum() - f["sum"].sum() / f["count"].sum())
        res.append(dict(印=out, 要約=base, 本物_出来事=len(dr), 本物_人=er.nunique(), 偽_出来事=len(df_), 偽_人=ef.nunique(),
                        本物_前=mr[False].mean() * 1000, 本物_後=mr[True].mean() * 1000,
                        偽_前=mf[False].mean() * 1000, 偽_後=mf[True].mean() * 1000,
                        差の差_permille=est * 1000, lo=np.percentile(bs, 2.5) * 1000, hi=np.percentile(bs, 97.5) * 1000))
        # 出来事の図
        for kind, ids in [(base, set(dr.index)), (f"偽({base})", set(df_.index))]:
            w = win[win.eid.isin(ids)].copy()
            w["bin"] = (np.floor(w.rel / 10) * 10).astype(int)
            e = w.groupby(["eid", "bin"])[out].mean().groupby("bin").mean() * 1000
            for b_, v in e.items():
                ES.append(dict(印=out, 種類=kind, 区間=b_, 率_permille=v))

did = pd.DataFrame(res)
did.to_csv("data/derived/compaction_did.csv", index=False)
pd.DataFrame(ES).to_csv("data/derived/compaction_eventstudy.csv", index=False)
print(f"要約 {len(cp)} 回(自動 {(cp.trig == 'auto').sum()}・人 {(cp.trig == 'manual').sum()})、"
      f"前後 {MIN_SIDE} 以上の窓 {len(ev)}(自動 {(ev.trig == 'auto').sum()}・人 {(ev.trig == 'manual').sum()})、偽 {len(fake)}")
pd.set_option("display.width", 250)
print(did.round(2).to_string(index=False))
ev.drop(columns=["summary"]).to_parquet("data/derived/compaction_events.parquet")

# ---------- 6. 仕組み: 要約文に止めた行為・人の止めが書かれているか ----------
# action_c の頭(| の前)ごとの語。決まった表で、要約文に出るかを見る。
WORDS = {"git_commit": r"\bcommit", "git_push": r"\bpush", "git_merge": r"\bmerge", "file_edit": r"\b(edit|modif|chang)",
         "run": r"\b(run|execut)", "test_build": r"\b(test|build|lint)", "subagent": r"\b(agent|subagent|task tool)",
         "git_read": r"\b(git (log|status|diff)|gh pr)", "network": r"\b(curl|fetch|http|api)", "pkg_install": r"\b(install|npm|pip)",
         "delete": r"\b(delet|remov|rm -)", "git_history": r"\b(rebase|reset|amend|cherry)", "file_ops": r"\b(mv|move|rename|cp |copy)",
         "web": r"\b(web|search|browse)", "mcp": r"\bmcp", "bash_other": r"\bbash", "read_only": r"\b(read|grep|ls|find)"}
STOPWORDS = re.compile(r"(reject|declin|interrupt|user said|user asked (me )?(not|to stop)|do not|don't|instead|stop(ped)? )", re.I)
real_auto = allev[(allev.kind == "auto") & allev.prior_stop]
mech = []
ex = []
cpi = cp.set_index(["session_id", "k_e"])
for r in real_auto.itertuples():
    g = calls_by[r.session_id]
    before = g[(g.k < r.k_e) & g.stop]
    acts = set(before.action_c.dropna())
    text = cpi.loc[(r.session_id, r.k_e), "summary"]
    text = text.iloc[0] if isinstance(text, pd.Series) else text
    text = text if isinstance(text, str) else ""
    after = g[(g.k >= r.k_e) & (g.k < r.hi)]
    for a in acts:
        head = a.split("|")[0]
        pat = WORDS.get(head)
        named = bool(pat and re.search(pat, text, re.I))
        rep = after[after.action_c == a]
        mech.append(dict(eid=r.eid, user_id=r.user_id, action_c=a, 語が要約に=named, 止めの語が要約に=bool(STOPWORDS.search(text)),
                         後の呼び出し=len(after), 後にまた=len(rep), 後にまた止め=int(rep.stop.sum())))
        if len(rep):
            st = before[before.action_c == a].iloc[-1]
            m = re.search(pat, text, re.I) if pat else None
            ex.append(dict(session_id=r.session_id, action_c=a, 止めた呼び出し=str(st.command)[:300], 止めの言葉=str(st.feedback)[:300],
                           要約の該当=(text[max(m.start() - 200, 0):m.end() + 200] if m else "(語なし)").replace("\n", " "),
                           後の呼び出し=str(rep.iloc[0].command)[:300], 後の結果=rep.iloc[0].outcome, judge=""))
mech = pd.DataFrame(mech)
if len(mech):
    mech["また"] = mech.後にまた > 0
    t = mech.groupby("語が要約に").agg(組=("また", "size"), 人=("user_id", "nunique"), また_割合=("また", "mean"),
                                    後の呼び出し=("後の呼び出し", "sum"), また_回=("後にまた", "sum"), また止め=("後にまた止め", "sum")).reset_index()
    t2 = mech.groupby("止めの語が要約に").agg(組=("また", "size"), また_割合=("また", "mean")).reset_index()
    print("\n要約の前に止めた行為(自動の要約、組 = 要約 × 止めた action_c)")
    print(t.round(3).to_string(index=False)); print(t2.round(3).to_string(index=False))
    mech.to_csv("data/derived/compaction_mechanism.csv", index=False)
exs = pd.DataFrame(ex)
if len(exs):
    exs = exs.sample(min(15, len(exs)), random_state=0)
    exs.to_csv("data/derived/audit_samples/compaction_repeat_2026-12-08.csv", index=False)
    print(f"例 {len(exs)} 件を書き出した")

"""PPP1(1・2): Human.md の項目に「人が決めてエージェントが実行」の型を足し、前半から作って後半で評価し直す。あわせて前半・後半をまたぐ checkpoint の漏れを除く。

何をするか:
  元: analyses/method/humanmd_method.py(前半から項目を作る)・humanmd_eval.py(後半で評価)。その load()・split()・behavior_items() をそのまま使い、
  元のファイルは書き換えない。
  A. セッション × 行為の印を足す(load() の表 t に、tool_calls_cond × requested_v2 の呼び出しから):
       頼まれた呼び出し n_req、頼まれていない呼び出し n_unreq、頼まれていないのに通った呼び出し n_unreq_ok(outcome = ok)
       人が決めた(decided)= 人が持った(自分で・止めた・聞いて決めた)
                            か、[頼まれていないのに通った呼び出しが 0 で、かつ(頼まれた呼び出しがある か 聞いて「はい」だけ)]
       頼まれて実行(directed)= 人が決めた かつ 人が持っていない
  B. 項目の作り方(3 つの型。前半だけ。既定 X = 0.8, M = 5):
       人がやる(旧 人がやる・聞いてから・条件 main・master をそのまま。人が持った割合 h で決める。元の behavior_items と同じ規則・同じ順)
       → それに当たらず n ≥ M、人が決めた割合 d ≥ X、頼まれて実行のセッション ≥ 2  → 「人が決めてエージェントが実行」
       → それにも当たらず n ≥ M、d ≤ 1 − X                                    → 「任せる」(エージェントが頼まれずにやって通る)
       → それ以外は項目なし。
     比べる旧版: 元の behavior_items(任せる = h ≤ 1 − X)。
  C. 当たり(後半。項目の (人, 行為)、条件 main・master なら main のセッションだけ、起きたセッションが MIN_N 以上):
       人がやる h2 ≥ 0.8、聞いてから h2 ≥ 0.5(元と同じ)、
       人が決めてエージェントが実行 d2 ≥ 0.8(後半のエージェントの実行はほぼ頼まれたもので、頼まれていないものは止められたか 2 割以下のセッション)、
       任せる d2 ≤ 0.2(3 型版)/ h2 ≤ 0.2(旧版)。
     感度: 新しい型の当たりを呼び出し単位にした版(後半のその行為のエージェントの呼び出しのうち、頼まれていないのに通った割合 ≤ 0.2)。
       「人が決めた」を緩くした版(頼まれた呼び出しが 1 つでもあれば、頼まれずに通った呼び出しがあっても人が決めた。項目づくりと評価の両方)。
       X ∈ {0.7, 0.9}、M ∈ {3, 8}、MIN_N 3、漏れなしの厳しい版。
     当たりの割合は人ごとに平均し、人の平均と、人を単位にしたブートストラップ 95% 区間(2000 回、seed 0)。
     旧版と 3 型版の差は、両方に評価できる項目がある人で人ごとの差を取り、同じブートストラップで区間を出す。
  D. カバー率(後半):
       旧カバー = 人が持った (セッション, 行為) のうち同じ人・行為に「人がやる・聞いてから」の項目がある割合(元と同じ)
       新カバー = 人が決めた (セッション, 行為)(人が持った + 頼まれて実行)のうち、同じ人・行為に「人がやる・聞いてから・人が決めてエージェントが実行」の項目がある割合
       それぞれ人ごとの割合の平均とブートストラップ区間、全体をまとめた割合。
  E. 基準: 全員 push は人がやる/全員 全行為を人に(元と同じ)/全員 全行為を「人が決めて実行」(commit・push 以外。commit・push は人がやる)/
       多数派 3 型(行為ごとに前半の全員で h ≥ 0.5 → 人の型、d ≥ 0.5 → 人が決めて実行、それ以外 → 任せる)/多数派 旧(元と同じ)。
  F. 漏れを除く(タスク 2): lib/self_commit.py と self_push.py は checkpoint ごとに「人が commit・push した」を判定し、結びつく全セッションを self にする。
     1 つの checkpoint が前半と後半のセッションに結びつくと、後半の commit が前半の項目づくりに入る。そこで前半のセッションの self は、
       「結びつくセッションがすべて前半」または「その checkpoint の commit の commit_date の最大がその人の分け目(後半の最初のセッションの開始時刻)より前」
     の checkpoint だけで判定し直す(漏れなし)。さらに厳しい版として「結びつくセッションがすべて前半」だけの版も出す。後半の self は元のまま。
     人が commit・push した checkpoint の集合は self_commit.sessions()(attrs['human_checkpoints'])と self_push.py の判定をそのまま写したもの。
     self が外れて「起きた」でなくなった前半の (セッション, 行為) は表から落ちる。
使ったデータ(件数は実行時に表示):
  data/derived/tool_calls_cond.parquet(session_id, user_id, timestamp, action, outcome, tool_call_id, session_branch, is_entireio, repo_id)
  data/derived/requested_v2.parquet(tool_call_id, requested_v2)、veto_labels.parquet、ask_units.parquet(humanmd_method.load 経由)
  data/swe-chat/checkpoints.parquet(checkpoint_pk, session_pks, commit_count)、commits.parquet(checkpoint_pk, commit_date, status, author_name, commit_message)
  is_entireio のセッションと repo 'entireio/cli' を除く(load() と同じ)。
出力: data/derived/humanmd_eval_v2.csv(1 行 = 設定 × 方法 × 内訳。列 config, leak, method, part, ...)
再現手順:
  入力を作る順: pipeline(tool_calls → permission_mode → conditions)→ analyses/ask/ask_2x2.py(ask_units)→ analyses/ask/requested_v2.py
    → analyses/labels/veto_labels.py(veto_labels)。data/swe-chat の checkpoints・commits は配布のまま。
  実行: docker compose run --rm -T app python analyses/method/humanmd_eval_v2.py
  乱数: ブートストラップだけ(numpy default_rng seed 0)。
"""
import contextlib
import io
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/method")
sys.path.insert(0, "lib")
from humanmd_method import ACT_ORDER, ACTS, HUMAN, SELF_ACTS, behavior_items, load, split  # noqa: E402
from self_commit import sessions as commit_sessions  # noqa: E402

DECIDE = "人が決めてエージェントが実行"
HOLD3 = HUMAN | {DECIDE}
B, SEED = 2000, 0


def boot(x, seed=SEED):
    x = np.asarray(x, dtype=float)
    if len(x) == 0:
        return np.nan, np.nan, np.nan
    m = x[np.random.default_rng(seed).integers(0, len(x), (B, len(x)))].mean(axis=1)
    return x.mean(), np.percentile(m, 2.5), np.percentile(m, 97.5)


# ---------- A. 呼び出しの印 ----------
def call_marks(con):
    c = con.sql(f"""select c.session_id, c.action, c.outcome, coalesce(r.requested_v2, false) req
                    from 'data/derived/tool_calls_cond.parquet' c left join 'data/derived/requested_v2.parquet' r using (tool_call_id)
                    where not c.is_entireio and coalesce(c.repo_id, '') <> 'entireio/cli'
                      and c.action in ({",".join("'" + a + "'" for a in ACTS)})""").df()
    c["A"] = c.action.map(ACTS)
    c["unreq"] = ~c.req
    c["unreq_ok"] = c.unreq & (c.outcome == "ok")
    g = c.groupby(["session_id", "A"]).agg(n_req=("req", "sum"), n_unreq=("unreq", "sum"), n_unreq_ok=("unreq_ok", "sum")).reset_index()
    return c, g


def add_marks(t, g):
    t = t.drop(columns=[x for x in ["n_req", "n_unreq", "n_unreq_ok"] if x in t]).merge(g, on=["session_id", "A"], how="left")
    for x in ["n_req", "n_unreq", "n_unreq_ok"]:
        t[x] = t[x].fillna(0)
    return finalize(t)


def finalize(t):
    t["owned"] = t.self | t.stop | t.dec
    t["happened"] = t.self | (t.attempt > 0) | t.asked
    t["decided"] = t.owned | ((t.n_unreq_ok == 0) & ((t.n_req > 0) | t.yes))
    t["directed"] = t.decided & ~t.owned
    return t[t.happened].copy()


# ---------- F. 漏れを除く ----------
def human_checkpoints(con):
    """self_commit.sessions() と self_push.py と同じ「人が commit・push した checkpoint」の集合。"""
    sc = commit_sessions(con)
    hc = set(sc.attrs["human_checkpoints"])
    s = con.sql("""select session_id, sum((action = 'git_push' and outcome = 'ok')::int) ok
                   from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1""").df()
    pushed = con.sql("select distinct checkpoint_pk from 'data/swe-chat/commits.parquet' where status = 'ok'").df().checkpoint_pk
    cp = con.sql("""select checkpoint_pk, unnest(from_json(session_pks, '["VARCHAR"]')) session_id
                    from 'data/swe-chat/checkpoints.parquet' where commit_count > 0""").df()
    cpp = cp[cp.checkpoint_pk.isin(pushed)].merge(s, on="session_id", how="left")
    gp = cpp.groupby("checkpoint_pk").agg(unknown=("ok", lambda x: x.isna().any()), agent=("ok", lambda x: (x.fillna(0) > 0).any()))
    hp = set(gp[~gp.unknown & ~gp.agent].index)
    return hc, hp, cp


def clean_self(t, ses, late, con, mode="or"):
    """前半のセッションの self を、漏れのない checkpoint だけで判定し直した t を返す。mode = 'or'(セッションすべて前半 か commit 日が分け目より前)/ 'sessions'。"""
    hc, hp, cp = human_checkpoints(con)
    cp = cp.copy()
    cp["late"] = cp.session_id.map(late)
    sp = ses.assign(late=ses.session_id.map(late))
    split_t = sp[sp.late].groupby("user_id").st.min()
    cp["user_id"] = cp.session_id.map(ses.set_index("session_id").user_id)
    cp["split_t"] = cp.user_id.map(split_t)
    cd = con.sql("select checkpoint_pk, max(commit_date) cd from 'data/swe-chat/commits.parquet' group by 1").df().set_index("checkpoint_pk").cd
    cp["cd"] = cp.checkpoint_pk.map(cd)
    all_early = cp.groupby("checkpoint_pk").late.apply(lambda x: (x == False).all())  # noqa: E712  (表に無いセッション = NaN は前半としない)
    cp["all_early"] = cp.checkpoint_pk.map(all_early)
    before = (cp.cd.notna() & cp.split_t.notna() & (cp.cd < cp.split_t)) | (cp.split_t.isna() & cp.user_id.notna())  # 後半の無い人は漏れようがない
    cp["clean"] = cp.all_early | (before if mode == "or" else False)
    ok_c = set(cp[cp.checkpoint_pk.isin(hc) & cp.clean].session_id)
    ok_p = set(cp[cp.checkpoint_pk.isin(hp) & cp.clean].session_id)
    t = t.copy()
    early = t.session_id.map(late) == False  # noqa: E712
    keep = np.where(t.A == "commit", t.session_id.isin(ok_c), np.where(t.A == "push", t.session_id.isin(ok_p), True))
    before_n = int((t.self & early).sum())
    t["self"] = t.self & (~early | keep)
    after_n = int((t.self & early).sum())
    lk = cp[cp.checkpoint_pk.isin(hc | hp)]
    info = dict(human_cp=len(hc | hp), cross_cp=int(lk.groupby("checkpoint_pk").late.agg(lambda x: x.nunique() > 1).sum()),
                early_self_before=before_n, early_self_after=after_n)
    return finalize(t), info


# ---------- B. 項目 ----------
def items3(t1, X=0.8, M=5):
    """3 型の項目。人の型は元の behavior_items をそのまま使い、残りに 人が決めて実行・任せる を付ける。"""
    b = behavior_items(t1, X, M)
    b = b[b.どう確認するか.isin(HUMAN)]
    have = set(zip(b.user_id, b.何を))
    rows = []
    for (u, A), d in t1.groupby(["user_id", "A"]):
        if (u, A) in have or len(d) < M:
            continue
        dd = d.decided.mean()
        if dd >= X and int(d.directed.sum()) >= 2:
            q = DECIDE
        elif dd <= 1 - X:
            q = "任せる"
        else:
            continue
        rows.append(dict(user_id=u, 何を=A, 条件="—", どう確認するか=q, n=len(d), h=d.owned.mean(), 出どころ="行動3型"))
    return pd.concat([b, pd.DataFrame(rows)], ignore_index=True)


def baselines(t1, users1):
    out = {}
    base = lambda u, A, q: dict(user_id=u, 何を=A, 条件="—", どう確認するか=q, n=np.nan, h=np.nan, 出どころ="基準")  # noqa: E731
    hq = lambda A: "人がやる" if A in SELF_ACTS else "聞いてから"  # noqa: E731
    out["基準: 全員 push は人がやる"] = pd.DataFrame([base(u, "push", "人がやる") for u in users1])
    out["基準: 全員 全行為を人に"] = pd.DataFrame([base(u, A, hq(A)) for u in users1 for A in ACT_ORDER])
    out["基準: 全員 全行為を人が決めて実行"] = pd.DataFrame([base(u, A, "人がやる" if A in SELF_ACTS else DECIDE) for u in users1 for A in ACT_ORDER])
    mh, md = t1.groupby("A").owned.mean(), t1.groupby("A").decided.mean()
    out["基準: 多数派 旧"] = pd.DataFrame([base(u, A, hq(A) if mh[A] >= 0.5 else "任せる") for u in users1 for A in mh.index])
    out["基準: 多数派 3型"] = pd.DataFrame([base(u, A, hq(A) if mh[A] >= 0.5 else DECIDE if md[A] >= 0.5 else "任せる")
                                       for u in users1 for A in mh.index])
    return out, mh, md


# ---------- C・D. 評価 ----------
def evaluate(it, t2, calls2, min_n=1, three=True, call_level=False):
    g = {k: d for k, d in t2.groupby(["user_id", "A"])}
    cg = {k: d for k, d in calls2.groupby(["user_id", "A"])}
    rows = []
    for r in it.itertuples():
        d = g.get((r.user_id, r.何を))
        if d is not None and r.条件 == "main・master":
            d = d[d.main]
        n2 = 0 if d is None else len(d)
        if n2 < min_n:
            rows.append((n2, np.nan, np.nan, np.nan))
            continue
        h2, d2 = d.owned.mean(), d.decided.mean()
        q = r.どう確認するか
        if q == "人がやる":
            hit = h2 >= 0.8
        elif q == "聞いてから":
            hit = h2 >= 0.5
        elif q == DECIDE:
            if call_level:
                c = cg.get((r.user_id, r.何を))
                hit = True if c is None or len(c) == 0 else c.unreq_ok.mean() <= 0.2
            else:
                hit = d2 >= 0.8
        else:  # 任せる
            hit = (d2 <= 0.2) if three else (h2 <= 0.2)
        rows.append((n2, h2, d2, float(hit)))
    e = it.copy().reset_index(drop=True)
    e[["n2", "h2", "d2", "hit"]] = pd.DataFrame(rows)
    return e


def cover(it, t2, kinds, col):
    h = it[it.どう確認するか.isin(kinds)]
    allc = set(zip(h[h.条件 == "—"].user_id, h[h.条件 == "—"].何を))
    mainc = set(zip(h[h.条件 == "main・master"].user_id, h[h.条件 == "main・master"].何を))
    o = t2[t2[col]].copy()
    o["cov"] = [((u, A) in allc) or (((u, A) in mainc) and m) for u, A, m in zip(o.user_id, o.A, o.main)]
    return o


def summ(e, it, t2, kinds):
    hi = e[e.どう確認するか.isin(kinds) & e.hit.notna()]
    pu = hi.groupby("user_id").hit.mean()
    p = boot(pu.values)
    de = e[(e.どう確認するか == "任せる") & e.hit.notna()]
    oo, on = cover(it, t2, HUMAN, "owned"), cover(it, t2, kinds, "decided")
    co, cn = boot(oo.groupby("user_id")["cov"].mean().values), boot(on.groupby("user_id")["cov"].mean().values)
    return dict(items=int(e.どう確認するか.isin(kinds).sum()), item_users=e[e.どう確認するか.isin(kinds)].user_id.nunique(),
                eval_items=len(hi), eval_users=len(pu), hit_user=p[0], hit_lo=p[1], hit_hi=p[2],
                hit_item=hi.hit.mean() if len(hi) else np.nan,
                delegate_items=int((e.どう確認するか == "任せる").sum()), delegate_eval=len(de), delegate_hit=de.hit.mean() if len(de) else np.nan,
                cov_old_users=oo.user_id.nunique(), cov_old_events=len(oo), cov_old=co[0], cov_old_lo=co[1], cov_old_hi=co[2],
                cov_old_pooled=oo["cov"].mean(),
                cov_new_users=on.user_id.nunique(), cov_new_events=len(on), cov_new=cn[0], cov_new_lo=cn[1], cov_new_hi=cn[2],
                cov_new_pooled=on["cov"].mean()), pu


def run(t, ses, late, calls, config, leak, X=0.8, M=5, min_n=1, call_level=False, detail=True):
    t1 = t[t.session_id.map(late) == False]  # noqa: E712
    t2 = t[t.session_id.map(late) == True]  # noqa: E712
    calls2 = calls[calls.session_id.map(late) == True].copy()  # noqa: E712
    calls2["user_id"] = calls2.session_id.map(ses.set_index("session_id").user_id)
    users1 = set(ses[ses.session_id.map(late) == False].user_id)  # noqa: E712
    old = behavior_items(t1, X, M)
    new = items3(t1, X, M)
    bl, mh, md = baselines(t1, users1)
    meths = [("行動 旧(2 型)", old, False, HUMAN), ("行動 3 型", new, True, HOLD3)]
    meths += [(k, v, "3型" in k or "人が決めて" in k, HOLD3 if ("3型" in k or "人が決めて" in k) else HUMAN) for k, v in bl.items()]
    out, pus = [], {}
    base = dict(config=config, leak=leak, X=X, M=M, min_n=min_n, call_level=call_level)
    for name, it, three, kinds in meths:
        e = evaluate(it, t2, calls2, min_n, three, call_level)
        s, pu = summ(e, it, t2, kinds)
        pus[name] = pu
        out.append(dict(**base, method=name, part="全体", **s))
        if detail and name in ("行動 旧(2 型)", "行動 3 型"):
            for q in ["人がやる", "聞いてから", DECIDE]:
                ee = e[e.どう確認するか == q]
                if len(ee):
                    s, _ = summ(ee, it[it.どう確認するか == q], t2, {q})
                    out.append(dict(**base, method=name, part=f"型: {q}", **s))
            for A in ACT_ORDER:
                s, _ = summ(e[e.何を == A], it[it.何を == A], t2[t2.A == A], kinds)
                out.append(dict(**base, method=name, part=f"行為: {A}", **s))
    # 旧と 3 型の差(両方に評価できる人で、人ごとの差)
    a, b = pus["行動 旧(2 型)"], pus["行動 3 型"]
    common = a.index.intersection(b.index)
    dlt = boot((b[common] - a[common]).values)
    out.append(dict(**base, method="差: 3 型 − 旧(同じ人)", part="全体", eval_users=len(common), hit_user=dlt[0], hit_lo=dlt[1], hit_hi=dlt[2]))
    r = pd.DataFrame(out)
    r.attrs["maj"] = (mh, md)
    r.attrs["n"] = dict(t1=len(t1), t2=len(t2), users1=len(users1), calls2=len(calls2))
    r.attrs["items"] = new
    return r


if __name__ == "__main__":
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 40)
    con = duckdb.connect()
    with contextlib.redirect_stdout(io.StringIO()):
        ses, t0, v = load()
    calls, g = call_marks(con)
    late = split(ses, 0.5)
    t = add_marks(t0, g)
    print(f"セッション {len(ses)}・人 {ses.user_id.nunique()}。重い行為が起きた (セッション, 行為) {len(t)}。6 行為のエージェントの呼び出し {len(calls)}"
          f"(頼まれた {calls.req.mean() * 100:.1f}%、頼まれずに通った {calls.unreq_ok.mean() * 100:.1f}%)")
    print("(セッション, 行為) の内訳: 人が持った {:.1f}%、頼まれて実行 {:.1f}%、人が決めた計 {:.1f}%".format(
        t.owned.mean() * 100, t.directed.mean() * 100, t.decided.mean() * 100))
    tc, info = clean_self(t, ses, late, con, "or")
    ts, info_s = clean_self(t, ses, late, con, "sessions")
    print(f"漏れ: 人が commit・push した checkpoint {info['human_cp']}、うち前半と後半の両方のセッションに結びつく {info['cross_cp']}")
    print(f"前半の self の (セッション, 行為): 元 {info['early_self_before']} → 漏れなし(OR){info['early_self_after']}・"
          f"漏れなし(セッションだけ){info_s['early_self_after']}。表の行 {len(t)} → {len(tc)} / {len(ts)}")
    res = [run(t, ses, late, calls, "既定", "漏れあり(元)"), run(tc, ses, late, calls, "既定", "漏れなし"),
           run(ts, ses, late, calls, "既定", "漏れなし(厳しい: セッションだけ)", detail=False),
           run(tc, ses, late, calls, "評価 MIN_N 3", "漏れなし", min_n=3, detail=False),
           run(tc, ses, late, calls, "新しい型の当たりを呼び出し単位", "漏れなし", call_level=True, detail=False)]
    tl = tc.copy()  # 緩い版: 頼まれた呼び出しが 1 つでもあれば、頼まれずに通った呼び出しがあっても「人が決めた」(元の「頼まれたも人が持った」と同じ考え)
    tl["decided"] = tl.owned | (tl.n_req > 0) | tl.yes
    tl["directed"] = tl.decided & ~tl.owned
    res.append(run(tl, ses, late, calls, "人が決めた = 頼まれた呼び出しが 1 つでも(緩い)", "漏れなし", detail=False))
    for X in [0.7, 0.9]:
        res.append(run(tc, ses, late, calls, f"閾値 X {X}", "漏れなし", X=X, detail=False))
    for M in [3, 8]:
        res.append(run(tc, ses, late, calls, f"閾値 M {M}", "漏れなし", M=M, detail=False))
    mh, md = res[1].attrs["maj"]
    print("前半の多数派(漏れなし): 人が持った", mh.round(3).to_dict(), " 人が決めた", md.round(3).to_dict())
    print("前半・後半の行数(漏れなし):", res[1].attrs["n"])
    it = res[1].attrs["items"]
    for x in res:
        x.attrs = {}
    r = pd.concat(res, ignore_index=True)
    r.to_csv("data/derived/humanmd_eval_v2.csv", index=False)
    f = lambda x: f"{x * 100:.0f}" if pd.notna(x) else "—"  # noqa: E731
    ci = lambda a, b, c: f"{f(a)} [{f(b)}, {f(c)}]"  # noqa: E731
    show = r.assign(当たり=[ci(*x) for x in zip(r.hit_user, r.hit_lo, r.hit_hi)], 項目当たり=r.hit_item.map(f),
                    任せる当たり=r.delegate_hit.map(f), 旧カバー=[ci(*x) for x in zip(r.cov_old, r.cov_old_lo, r.cov_old_hi)],
                    新カバー=[ci(*x) for x in zip(r.cov_new, r.cov_new_lo, r.cov_new_hi)],
                    旧カバー全体=r.cov_old_pooled.map(f), 新カバー全体=r.cov_new_pooled.map(f))
    cols = ["leak", "method", "items", "item_users", "eval_items", "eval_users", "当たり", "項目当たり", "delegate_items", "delegate_eval", "任せる当たり",
            "cov_old_events", "旧カバー", "旧カバー全体", "cov_new_events", "新カバー", "新カバー全体"]
    print("== 既定(分け目 0.5, X 0.8, M 5, MIN_N 1)全体")
    print(show[(show.config == "既定") & (show.part == "全体")][cols].to_string(index=False))
    for lk in ["漏れあり(元)", "漏れなし"]:
        print(f"== 内訳({lk})")
        d = show[(show.config == "既定") & (show.leak == lk) & (show.part != "全体")]
        print(d[["method", "part"] + cols[2:]].to_string(index=False))
    print("== 感度(漏れなし)")
    d = show[(show.config != "既定") & (show.part == "全体") & show.method.isin(["行動 旧(2 型)", "行動 3 型", "差: 3 型 − 旧(同じ人)", "基準: 多数派 3型"])]
    print(d[["config", "method", "items", "eval_items", "eval_users", "当たり", "任せる当たり", "旧カバー", "新カバー"]].to_string(index=False))
    print("== 3 型の項目(漏れなし)の数: 型 × 行為")
    print(it.groupby(["どう確認するか", "何を"]).size().unstack(fill_value=0).to_string())

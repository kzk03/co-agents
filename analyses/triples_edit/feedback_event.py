"""メモリに feedback が書かれた後、人が止める率は下がるか(イベントスタディ、2026-12-14 深夜、B)。

なぜ
  主張 207 は、残させた判断が後で守られた例を 2〜3 件見ただけ。主張 209・210 で、エージェントは頼まれなくても
  メモリへ feedback を書くことがあると分かった。feedback が書かれた人×リポジトリで、書かれた後のセッションでは
  人が止める(却下・中断)率が下がるかを、書かれていない人×リポジトリに偽の境目を置いたものと比べる。

定義
  単位: user_id × repo_id(entireio を除く、user_id を補っていない人だけを主にする)。
  セッションの止め率 = (却下 veto_labels の呼び出し + 中断 [Request interrupted の発話)/ エージェントの呼び出し数。呼び出し 10 未満のセッションは除く。
  出来事: その単位で、メモリへの feedback の書き込み(md_writes の kind = メモリ で type: feedback・name: feedback・feedback_ を含む)が
          最初にあったセッション。前 = それより前に始まったセッション、後 = それより後に始まったセッション(出来事のセッション自体は除く)。
          前・後それぞれ 2 セッション以上ある単位だけ。
  偽の出来事: feedback の書き込みが一度も無い単位で、セッションの並びの真ん中(前・後の数が出来事の単位の中央値の比になる位置)を境目にする。
  効き = (後の止め率の平均 − 前の止め率の平均)の、出来事の単位 − 偽の単位(差の差)。人を単位の bootstrap 2,000 回・seed 0、MDE も出す。
  正の対照: 書き込みのある単位で、書き込みの多い単位(3 回以上)だけでも同じ向きか。
  暦をそろえた偽: 偽の単位の境目を、出来事の単位の境目の日付から引いた日付にする(20 回の平均)。時期の変化(モデルの更新等)をそろえる。
再現手順
  docker compose run --rm -T app python analyses/triples_edit/feedback_event.py
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
calls = con.sql("""select session_id, any_value(user_id) user_id, any_value(repo_id) repo_id, min(timestamp) start, count(*) n,
                          bool_or(coalesce(is_entireio,false)) ent
                   from 'data/derived/tool_calls_cond.parquet' where timestamp is not null group by session_id""").df()
calls = calls[~calls.ent & (calls.n >= 10) & calls.user_id.notna() & calls.repo_id.notna()]
calls = calls[~calls.user_id.str.startswith("repo:")]   # 補った user_id(repo: で始まる)を除く
rej = con.sql("select session_id, count(distinct tool_call_id) r from 'data/derived/veto_labels.parquet' group by session_id").df()
itr = con.sql("""select session_id, count(*) i from 'data/swe-chat/conversations.parquet'
                 where turn_type='user_prompt' and content like '[Request interrupted%' group by session_id""").df()
s = calls.merge(rej, on="session_id", how="left").merge(itr, on="session_id", how="left").fillna({"r": 0, "i": 0})
assert len(s) == len(calls)
s["rate"] = (s.r + s.i) / s.n
w = pd.read_parquet(f"{OUT}/md_writes.parquet")
fb = w[(w.kind == "メモリ") & w.text.fillna("").str.contains(r"type: feedback|name: feedback|feedback_", regex=True)]
fbs = fb.groupby("session_id").size()
s["fb"] = s.session_id.map(fbs).fillna(0)
s = s.sort_values("start")
print(f"セッション {len(s)}・単位 {s.groupby(['user_id','repo_id']).ngroups}・feedback のあるセッション {(s.fb > 0).sum()}")

rows = []
for (u, r), g in s.groupby(["user_id", "repo_id"]):
    g = g.reset_index(drop=True)
    ev = g.index[g.fb > 0]
    if len(ev):
        k = ev[0]
        pre, post = g.iloc[:k], g.iloc[k + 1:]
        if len(pre) >= 2 and len(post) >= 2:
            rows.append({"user_id": u, "repo_id": r, "grp": "出来事", "pre": pre.rate.mean(), "post": post.rate.mean(),
                         "n_pre": len(pre), "n_post": len(post), "n_fb": int(g.fb.sum())})
    elif len(g) >= 5:
        rows.append({"user_id": u, "repo_id": r, "grp": "偽", "g": g})
ev_df = pd.DataFrame([x for x in rows if x["grp"] == "出来事"])
frac = (ev_df.n_pre / (ev_df.n_pre + ev_df.n_post + 1)).median()
pl = []
for x in rows:
    if x["grp"] != "偽":
        continue
    g = x["g"]
    k = int(round(frac * len(g)))
    pre, post = g.iloc[:k], g.iloc[k + 1:]
    if len(pre) >= 2 and len(post) >= 2:
        pl.append({"user_id": x["user_id"], "repo_id": x["repo_id"], "grp": "偽", "pre": pre.rate.mean(), "post": post.rate.mean(),
                   "n_pre": len(pre), "n_post": len(post), "n_fb": 0})
d = pd.concat([ev_df, pd.DataFrame(pl)], ignore_index=True)
d["delta"] = d.post - d.pre
print(f"出来事の単位 {len(ev_df)}(人 {ev_df.user_id.nunique()})・偽の単位 {len(pl)}(人 {pd.DataFrame(pl).user_id.nunique()})・境目の位置 {frac:.2f}")
for gname, g in d.groupby("grp"):
    print(f"  {gname}: 前 {g.pre.mean()*100:.2f}% → 後 {g.post.mean()*100:.2f}%(後 − 前 {g.delta.mean()*100:+.2f}pt)")
rng = np.random.default_rng(0)
us = d.user_id.unique()
U = {u: d[d.user_id == u] for u in us}


def did(x):
    a, b = x[x.grp == "出来事"].delta, x[x.grp == "偽"].delta
    return a.mean() - b.mean() if len(a) and len(b) else np.nan


bs = [did(pd.concat([U[u] for u in rng.choice(us, len(us))])) for _ in range(2000)]
obs = did(d)
se = np.nanstd(bs)
print(f"\n差の差(出来事 − 偽): {obs*100:+.2f}pt [{np.nanpercentile(bs, 2.5)*100:+.2f}, {np.nanpercentile(bs, 97.5)*100:+.2f}]・MDE {2.8*se*100:.2f}pt")
hi = d[(d.grp == "偽") | (d.n_fb >= 3)]
print(f"  書き込み 3 回以上の単位だけ({(hi.grp == '出来事').sum()}): {did(hi)*100:+.2f}pt")

# 暦の時刻をそろえた偽の出来事: 出来事の単位の境目の日付から 1 つを引き、偽の単位をその日付で前後に分ける(モデルの更新など、時期の変化をそろえる)
evdates = []
for (u, r), g in s.groupby(["user_id", "repo_id"]):
    g = g.reset_index(drop=True)
    ev = g.index[g.fb > 0]
    if len(ev):
        evdates.append(g.start[ev[0]])
evdates = pd.Series(evdates)
print(f"\n出来事の日付: {evdates.min()} 〜 {evdates.max()}(中央 {evdates.median()})")
res = []
for rep in range(20):
    r2 = np.random.default_rng(100 + rep)
    pl2 = []
    for x in rows:
        if x["grp"] != "偽":
            continue
        g = x["g"]
        t0 = evdates.iloc[r2.integers(len(evdates))]
        pre, post = g[g.start < t0], g[g.start > t0]
        if len(pre) >= 2 and len(post) >= 2:
            pl2.append({"user_id": x["user_id"], "grp": "偽", "delta": post.rate.mean() - pre.rate.mean()})
    p2 = pd.DataFrame(pl2)
    res.append((len(p2), p2.delta.mean()))
m = np.mean([b for _, b in res])
print(f"暦をそろえた偽の単位(20 回の平均 {np.mean([a for a, _ in res]):.0f} 単位): 後 − 前 {m*100:+.2f}pt → 差の差 {(ev_df.post - ev_df.pre).mean()*100 - m*100:+.2f}pt")

# (2026-12-14 朝)出来事ごとに日付をそろえた差の差と区間: 各出来事の単位について、feedback の無い単位を同じ日付で前後に分けた
# (後 − 前)の平均を引く。出来事の単位を人で束ねて bootstrap。
fake_units = [x["g"] for x in rows if x["grp"] == "偽"]
ev_rows = []
for (u, r), g in s.groupby(["user_id", "repo_id"]):
    g = g.reset_index(drop=True)
    ev = g.index[g.fb > 0]
    if not len(ev):
        continue
    k = ev[0]
    pre, post = g.iloc[:k], g.iloc[k + 1:]
    if len(pre) < 2 or len(post) < 2:
        continue
    t0 = g.start[k]
    fd = []
    for fg in fake_units:
        a, b = fg[fg.start < t0], fg[fg.start > t0]
        if len(a) >= 2 and len(b) >= 2:
            fd.append(b.rate.mean() - a.rate.mean())
    if fd:
        ev_rows.append({"user_id": u, "real": post.rate.mean() - pre.rate.mean(), "fake": np.mean(fd), "n_fake": len(fd)})
m = pd.DataFrame(ev_rows)
m["did"] = m.real - m.fake
us = m.user_id.unique()
U = {u: m[m.user_id == u] for u in us}
bs = [pd.concat([U[u] for u in rng.choice(us, len(us))]).did.mean() for _ in range(2000)]
print(f"\n日付をそろえた差の差(出来事 {len(m)} 単位・人 {len(us)}、偽の単位 中央 {m.n_fake.median():.0f}): "
      f"本物 {m.real.mean()*100:+.2f}pt・偽 {m.fake.mean()*100:+.2f}pt・差の差 {m.did.mean()*100:+.2f}pt "
      f"[{np.percentile(bs, 2.5)*100:+.2f}, {np.percentile(bs, 97.5)*100:+.2f}]・MDE {2.8*np.std(bs)*100:.2f}pt")
print(f"  参考: 前の止め率の平均 {(m.real*0 + 1).sum():.0f} 単位で {ev_df.pre.mean()*100:.2f}%(MDE を前の水準と比べる)")

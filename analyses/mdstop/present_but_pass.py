"""2026-12-11: 人がその場に居ても、ほとんどは通している(主張 140 の次)。

なぜ
  主張 139 で「止めが序盤に多いのは、人が見ているからか、セッションが長いこと自体の選択か」が
  分けられないと分かった。分けられないなら、**分けなくても言えること**を押さえる。
  「人がその場に居た」と分かる場面だけを取り出して、そこで**どれだけ通しているか**を数える。
  人の役割が「全部を見張ること」でないなら、居ても大半は通しているはず。

やったこと
  人が居る印 = その呼び出しの**前後 60 秒以内に人の発話(`user_prompt`)がある**こと。
  **この印は止めと絡んでいる**(止めれば人は何か書く)ので、居るときの止める率は**上限**になる。
  上限でも低ければ「居ても通している」と言える —— 向きとして結論を弱めない。
  行為ごとに、居るときと居ないときの止める率、そして**居るときに通した数**を数える。
  人を単位の bootstrap 2,000 回・seed 0。

出力
  data/derived/present_but_pass.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/present_but_pass.py(約 5 分)
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "delete", "pkg_install", "deploy", "publish")

calls = con.sql("""select session_id, user_id, tool_call_id, action, perm_mode, timestamp as ts
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and timestamp is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
stop = con.sql("""select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
                  where not is_entireio and label_k3 is not null""").df()
calls["止め"] = calls.set_index(["session_id", "tool_call_id"]).index.isin(
    stop.set_index(["session_id", "tool_call_id"]).index)
up = con.sql("""select session_id, timestamp as ts from 'data/swe-chat/conversations.parquet'
                where turn_type = 'user_prompt' and timestamp is not null""").df()
up["ts"] = pd.to_datetime(up.ts, utc=True).dt.tz_localize(None)
U = {s: np.sort(g.ts.values) for s, g in up.groupby("session_id")}
print(f"== 呼び出し {len(calls):,}・止め {int(calls.止め.sum()):,}・人の発話のあるセッション {len(U):,} ==")

W = np.timedelta64(60, "s")
near = np.zeros(len(calls), dtype=bool)
pos = {s: g.index.values for s, g in calls.groupby("session_id")}
for sid, ix in pos.items():
    t = calls.ts.values[ix]
    u = U.get(sid)
    if u is None or len(u) == 0:
        continue
    j = np.searchsorted(u, t)
    ok = np.zeros(len(t), dtype=bool)
    m = j > 0
    ok[m] |= (t[m] - u[np.clip(j - 1, 0, len(u) - 1)][m]) <= W
    m2 = j < len(u)
    ok[m2] |= (u[np.clip(j, 0, len(u) - 1)][m2] - t[m2]) <= W
    near[ix] = ok
calls["人が居る"] = near
print(f"  人が居る(前後 60 秒に発話)呼び出し {int(near.sum()):,}({near.mean()*100:.1f}%)・"
      f"そのうち止め {int(calls[calls.人が居る].止め.sum()):,}")
print(f"  止めのうち『人が居る』に入るもの {calls[calls.止め].人が居る.mean()*100:.1f}%"
      "(印が止めと絡んでいることの確認。だから下の率は上限)")

calls["重い"] = calls.action.isin(HEAVY)


def boot(d, by):
    users = d.user_id.dropna().unique()
    idx = {u: g.index.values for u, g in d[d.user_id.notna()].groupby("user_id")}
    rng = np.random.default_rng(0)
    cats = sorted(d[by].unique())

    def est(x):
        g = x.groupby(by).止め.agg(["sum", "count"])
        return {k: (g.loc[k, "sum"] / g.loc[k, "count"] * 1000 if k in g.index else np.nan) for k in cats}

    bs = [est(d.loc[np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)])])
          for _ in range(2000)]
    e = est(d)
    rows = []
    for k in cats:
        a = np.array([x[k] for x in bs])
        a = a[np.isfinite(a)]
        rows.append({by: k, "止める率(permil)": round(e[k], 2), "95%下": round(np.percentile(a, 2.5), 2),
                     "95%上": round(np.percentile(a, 97.5), 2), "呼び出し": int((d[by] == k).sum()),
                     "止め": int(d[d[by] == k].止め.sum())})
    return pd.DataFrame(rows)


print("\n== 人が居るとき / 居ないとき ==")
t1 = boot(calls, "人が居る")
print(t1.to_string(index=False))

print("\n== 重い行為だけ ==")
t2 = boot(calls[calls.重い].copy(), "人が居る")
print(t2.to_string(index=False))

print("\n== 行為ごと(人が居るときだけ)==")
d = calls[calls.人が居る].copy()
g = d.groupby("action").止め.agg(["sum", "count"])
g = g[g["count"] >= 500].copy()
g["止める率(permil)"] = (g["sum"] / g["count"] * 1000).round(2)
g["通した率(%)"] = (100 - g["sum"] / g["count"] * 100).round(2)
g = g.sort_values("止める率(permil)", ascending=False).rename(columns={"sum": "止め", "count": "呼び出し"})
print(g.head(12).to_string())

pd.concat([t1.assign(表="全体"), t2.assign(表="重い行為"),
           g.reset_index().assign(表="行為ごと(人が居るとき)")], ignore_index=True
          ).to_csv(f"{OUT}/present_but_pass.csv", index=False)
print(f"\n{OUT}/present_but_pass.csv を書いた")

# ---- 2026-12-11 追記: 止めと絡まない「人が居る」印で測り直す ----
# 上の印(前後 60 秒)は止めと絡んでいる(止めれば人は何か書く)ので、止める率は上限だった。
# **呼び出しより前だけ**、しかも**直前 60 秒は外す**窓(t-300 秒 〜 t-60 秒)に人の発話があるか、
# にすると、その発話は止めの結果ではありえない。これで上限をもっと締める。
print("\n== 止めと絡まない印(t-300 秒 〜 t-60 秒 に人の発話)==")
W1, W2 = np.timedelta64(300, "s"), np.timedelta64(60, "s")
near2 = np.zeros(len(calls), dtype=bool)
for sid, ix in pos.items():
    t = calls.ts.values[ix]
    u = U.get(sid)
    if u is None or len(u) == 0:
        continue
    lo = np.searchsorted(u, t - W1)
    hi = np.searchsorted(u, t - W2)
    near2[ix] = hi > lo
calls["人が居る2"] = near2
print(f"  該当 {int(near2.sum()):,}({near2.mean()*100:.1f}%)・そのうち止め {int(calls[calls.人が居る2].止め.sum()):,}")
print(f"  止めのうちこの印に入るもの {calls[calls.止め].人が居る2.mean()*100:.1f}%"
      "(前後 60 秒の印では 69.4% だった)")
t3 = boot(calls, "人が居る2")
print(t3.to_string(index=False))
t4 = boot(calls[calls.重い].copy(), "人が居る2")
print("\n  重い行為だけ:")
print(t4.to_string(index=False))
print(f"\n  → 重い行為で人が居るときの通した率 "
      f"{100 - t4[t4['人が居る2']][['止める率(permil)']].values[0][0]/10:.2f}%")
pd.concat([t3.rename(columns={"人が居る2": "群"}).assign(表="絡まない印・全体"),
           t4.rename(columns={"人が居る2": "群"}).assign(表="絡まない印・重い行為")],
          ignore_index=True).to_csv(f"{OUT}/present_but_pass_strict.csv", index=False)
print(f"{OUT}/present_but_pass_strict.csv を書いた")

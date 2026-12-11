"""2026-12-11: 止めの理由文の長さは、その後の作業量を当てるか(主張 149 の媒体をまたいだ確かめ)。

なぜ
  主張 149 で、PR の場では**人の変更要求の長さ**がその後の作業量(マージまでの時間 1.68 倍・
  後のやりとり +0.147 回)を当てると分かった。
  **同じ形がチャットの止めでも出るなら、媒体をまたいだ一致**になり、
  「長さは人の判断の重さの安い手がかり」と言える強さが上がる。

やったこと
  SWE-chat の止め(理由の文が 10 文字以上・**人が打ったもの**)について、
  理由文の長さを四分位に分け、**その後の作業量**を見る:
    (1) 止めから**次の人の発話まで**の呼び出し数(エージェントがやり直した量)
    (2) 止めの後 **30 分以内**の `file_edit` の数
  **行為で層化**(commit を止めるのと file_edit を止めるのでは後の作業が違う)。
  人を単位の bootstrap 2,000 回・seed 0、MDE も出す。
  **負の対照**: 止めでない呼び出しに、その直前の人の発話の長さを当てて同じことをする
  (長さが「止めの重さ」ではなく「そのセッションの話の細かさ」を拾っているだけなら、ここでも同じ勾配が出る)。

出力
  data/derived/stop_length_cost.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/stop_length_cost.py(約 6 分)
"""
import re

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
PASTE = re.compile(r"teammate-message|tool exec_command result|^\s*(?:#|```|/\w+\b)", re.M)

calls = con.sql("""select session_id, user_id, tool_call_id, action, timestamp as ts
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and timestamp is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
calls = calls.sort_values(["session_id", "ts"]).reset_index(drop=True)
up = con.sql("""select session_id, timestamp as ts from 'data/swe-chat/conversations.parquet'
                where turn_type = 'user_prompt' and timestamp is not null""").df()
up["ts"] = pd.to_datetime(up.ts, utc=True).dt.tz_localize(None)
U = {s: np.sort(g.ts.values) for s, g in up.groupby("session_id")}
v = con.sql("""select session_id, user_id, tool_call_id, act, ts, reason_text
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null
                 and length(coalesce(reason_text,'')) >= 10""").df()
v["ts"] = pd.to_datetime(v.ts, utc=True).dt.tz_localize(None)
v = v[(v.reason_text.str.len() < 4000) & (~v.reason_text.str.match(r"\s*[#`]"))
      & (~v.reason_text.str.contains(PASTE, regex=True))].copy()
print(f"== 人が打った止め {len(v):,}・セッション {v.session_id.nunique():,} ==")

S = {s: (g.ts.values, g.action.values) for s, g in calls.groupby("session_id")}
W = np.timedelta64(30, "m")


def after(sid, ts):
    """次の人の発話までの呼び出し数と、30 分以内の file_edit 数。"""
    if sid not in S:
        return np.nan, np.nan
    T, A = S[sid]
    i = int(np.searchsorted(T, np.datetime64(ts), side="right"))
    u = U.get(sid)
    if u is not None and len(u):
        j = int(np.searchsorted(u, np.datetime64(ts), side="right"))
        end = int(np.searchsorted(T, u[j])) if j < len(u) else len(T)
    else:
        end = len(T)
    n1 = max(0, min(end, len(T)) - i)
    m = (T[i:] <= np.datetime64(ts) + W)
    n2 = int((A[i:][m] == "file_edit").sum())
    return float(min(n1, 200)), float(n2)


r = [after(s, t) for s, t in zip(v.session_id, v.ts)]
v["後の呼び出し"] = [x[0] for x in r]
v["後のfile_edit"] = [x[1] for x in r]
v = v[v.後の呼び出し.notna()].copy().reset_index(drop=True)
v["文字"] = v.reason_text.str.len()
v["段"] = pd.qcut(v.文字, 4, labels=["短い", "やや短", "やや長", "長い"])
print("  理由文の長さの四分位:", [int(x) for x in v.文字.quantile([.25, .5, .75])], "文字")
print(f"  後の呼び出し 中央値 {v.後の呼び出し.median():.0f}・後の file_edit 中央値 {v.後のfile_edit.median():.0f}")

CATS = ["短い", "やや短", "やや長", "長い"]


def boot(d, col, B=2000):
    users = d.user_id.dropna().unique()
    idx = {u: g.index.values for u, g in d[d.user_id.notna()].groupby("user_id")}
    wt = d.act.value_counts(normalize=True) if "act" in d else d.action.value_counts(normalize=True)
    key = "act" if "act" in d else "action"

    def est(x):
        g = x.groupby([key, "段"], observed=True)[col].mean()
        o = {}
        for k in CATS:
            try:
                h = g.xs(k, level="段")
            except KeyError:
                o[k] = np.nan
                continue
            w = wt.reindex(h.index).fillna(0)
            o[k] = float((h * w).sum() / w.sum()) if w.sum() > 0 else np.nan
        return o

    rng = np.random.default_rng(0)
    bs = [est(d.loc[np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)])])
          for _ in range(B)]
    e = est(d)
    rows = [{"段": k, col: round(e[k], 2),
             "95%下": round(np.nanpercentile([x[k] for x in bs], 2.5), 2),
             "95%上": round(np.nanpercentile([x[k] for x in bs], 97.5), 2),
             "件数": int((d.段 == k).sum())} for k in CATS]
    dd = np.array([x["長い"] - x["短い"] for x in bs])
    dd = dd[np.isfinite(dd)]
    return pd.DataFrame(rows), (e["長い"] - e["短い"], np.percentile(dd, 2.5), np.percentile(dd, 97.5),
                                2.8 * np.std(dd))


out = []
for col, nm in [("後の呼び出し", "次の人の発話までの呼び出し数"), ("後のfile_edit", "30 分以内の file_edit 数")]:
    t, g = boot(v, col)
    print(f"\n== 止め / {nm}(理由文の長さの四分位)==")
    print(t.to_string(index=False))
    print(f"  長い − 短い = {g[0]:+.2f} [{g[1]:.2f}, {g[2]:.2f}]・MDE {g[3]:.2f}")
    t2 = t.rename(columns={col: "値"}).assign(群="止め", 指標=nm)
    out.append(t2)
    out.append(pd.DataFrame([{"段": "長い − 短い", "値": round(g[0], 2), "95%下": round(g[1], 2),
                              "95%上": round(g[2], 2), "件数": np.nan, "群": "止め", "指標": nm}]))

print("\n== 負の対照: 止めでない呼び出しに、直前の人の発話の長さを当てる ==")
UP = con.sql("""select session_id, timestamp as ts, length(content) as n
                from 'data/swe-chat/conversations.parquet'
                where turn_type = 'user_prompt' and timestamp is not null and content is not null""").df()
UP["ts"] = pd.to_datetime(UP.ts, utc=True).dt.tz_localize(None)
UB = {s: (g.ts.values, g.n.values) for s, g in UP.sort_values("ts").groupby("session_id")}
sids = set(v.session_id)
stopped = set(zip(v.session_id, v.tool_call_id))
c2 = calls[calls.session_id.isin(sids)].copy()
c2 = c2[~pd.Series(list(zip(c2.session_id, c2.tool_call_id)), index=c2.index).isin(stopped)]
c2 = c2.sample(min(20000, len(c2)), random_state=0).copy()
lens, aft = [], []
for sid, t in zip(c2.session_id, c2.ts):
    ub = UB.get(sid)
    if ub is None or len(ub[0]) == 0:
        lens.append(np.nan); aft.append(np.nan); continue
    j = int(np.searchsorted(ub[0], np.datetime64(t)))
    lens.append(float(ub[1][j - 1]) if j > 0 else np.nan)
    aft.append(after(sid, t)[0])
c2["文字"], c2["後の呼び出し"] = lens, aft
c2 = c2[c2.文字.notna() & c2.後の呼び出し.notna()].copy().reset_index(drop=True)
c2["段"] = pd.qcut(c2.文字, 4, labels=CATS)
t, g = boot(c2, "後の呼び出し", B=1000)
print(t.to_string(index=False))
print(f"  長い − 短い = {g[0]:+.2f} [{g[1]:.2f}, {g[2]:.2f}]・MDE {g[3]:.2f}")
out.append(t.rename(columns={"後の呼び出し": "値"}).assign(群="[負の対照] 止めでない", 指標="次の人の発話までの呼び出し数"))
out.append(pd.DataFrame([{"段": "長い − 短い", "値": round(g[0], 2), "95%下": round(g[1], 2),
                          "95%上": round(g[2], 2), "件数": np.nan,
                          "群": "[負の対照] 止めでない", "指標": "次の人の発話までの呼び出し数"}]))
pd.concat(out, ignore_index=True).to_csv(f"{OUT}/stop_length_cost.csv", index=False)
print(f"\n{OUT}/stop_length_cost.csv を書いた")

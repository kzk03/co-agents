"""2026-12-11: 止めてから「同じ行為が通る」までを、PR のマージまでと同じ単位として測る(主張 150 の次)。

なぜ
  主張 150 で、チャットでは理由文の長さが後の作業量を当てなかった。
  だが測り方が PR と揃っていなかった —— PR は「変更要求 → 直す → **マージ**」という**一巡**を測るのに対し、
  チャット側は「次の人の発話まで」(中央値 0 本)や「30 分以内の file_edit 数」で、一巡になっていない。
  チャットでの一巡は **「止めた行為が、同じセッションで通るまで」**。これなら PR と同じ形。

やったこと
  止め(理由の文が 10 文字以上・人が打ったもの)について、
  **同じセッションで、同じ `act` の呼び出しが後に実行された最初の時刻**を探し、
  止めからそこまでの **時間** と **呼び出し数** を出す(通らなかった止めは別に数える)。
  理由文の長さの四分位で比べる。行為で層化・人を単位の bootstrap 2,000 回・seed 0。

  **通った / 通らなかった** 自体も見る —— これは PR の「マージされたか」に当たる
  (主張 146 の 68.8% と並べられる)。

出力
  data/derived/stop_to_retry.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/stop_to_retry.py(約 5 分)
"""
import re

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
PASTE = re.compile(r"teammate-message|tool exec_command result|^\s*(?:#|```|/\w+\b)", re.M)

calls = con.sql("""select session_id, user_id, tool_call_id, action, outcome, timestamp as ts
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and timestamp is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
calls = calls.sort_values(["session_id", "ts"]).reset_index(drop=True)
v = con.sql("""select session_id, user_id, tool_call_id, act, action, ts, reason_text
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null
                 and length(coalesce(reason_text,'')) >= 10""").df()
v["ts"] = pd.to_datetime(v.ts, utc=True).dt.tz_localize(None)
v = v[(v.reason_text.str.len() < 4000) & (~v.reason_text.str.match(r"\s*[#`]"))
      & (~v.reason_text.str.contains(PASTE, regex=True))].copy().reset_index(drop=True)
stopped = set(zip(v.session_id, v.tool_call_id))
calls["止め"] = pd.Series(list(zip(calls.session_id, calls.tool_call_id)), index=calls.index).isin(stopped)
print(f"== 人が打った止め {len(v):,} ==")

S = {}
for sid, g in calls[~calls.止め].groupby("session_id"):
    S[sid] = (g.ts.values, g.action.values)


def retry(sid, ts, act):
    """同じセッションで、同じ行為が後に通った最初の時刻までの 時間(時間)と 呼び出し数。"""
    if sid not in S:
        return np.nan, np.nan
    T, A = S[sid]
    i = int(np.searchsorted(T, np.datetime64(ts), side="right"))
    k = np.where(A[i:] == act)[0]
    if len(k) == 0:
        return np.nan, np.nan
    j = i + int(k[0])
    return (T[j] - np.datetime64(ts)) / np.timedelta64(1, "h"), float(k[0])


r = [retry(s, t, a) for s, t, a in zip(v.session_id, v.ts, v.action)]
v["時間"] = [x[0] for x in r]
v["間の呼び出し"] = [x[1] for x in r]
v["通った"] = v.時間.notna()
print(f"  同じセッションで同じ行為が後に通った: {int(v.通った.sum()):,}({v.通った.mean()*100:.1f}%)")
print(f"  (参考) PR の場で人が変更を求めた PR のマージ率は 68.8%(主張 146)")
q = v[v.通った].copy()
print(f"  通るまでの時間 中央値 {q.時間.median()*60:.1f} 分・間の呼び出し 中央値 {q.間の呼び出し.median():.0f} 本")

q = q[(q.時間 >= 0) & (q.時間 < 24)].copy().reset_index(drop=True)
q["L"] = np.log10(1 + q.時間 * 60)       # 分で log を取る
q["文字"] = q.reason_text.str.len()
q["段"] = pd.qcut(q.文字, 4, labels=["短い", "やや短", "やや長", "長い"])
v["文字"] = v.reason_text.str.len()
v["段"] = pd.qcut(v.文字, 4, labels=["短い", "やや短", "やや長", "長い"])
v["通った100"] = v.通った.astype(float) * 100
CATS = ["短い", "やや短", "やや長", "長い"]


def boot(d, col, B=2000):
    users = d.user_id.dropna().unique()
    idx = {u: g.index.values for u, g in d[d.user_id.notna()].groupby("user_id")}
    wt = d.act.value_counts(normalize=True)

    def est(x):
        g = x.groupby(["act", "段"], observed=True)[col].mean()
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
    rows = [{"段": k, col: round(e[k], 3),
             "95%下": round(np.nanpercentile([x[k] for x in bs], 2.5), 3),
             "95%上": round(np.nanpercentile([x[k] for x in bs], 97.5), 3),
             "件数": int((d.段 == k).sum())} for k in CATS]
    dd = np.array([x["長い"] - x["短い"] for x in bs])
    dd = dd[np.isfinite(dd)]
    return pd.DataFrame(rows), (e["長い"] - e["短い"], np.percentile(dd, 2.5), np.percentile(dd, 97.5),
                                2.8 * np.std(dd))


out = []
for d, col, nm in [(v, "通った100", "同じ行為が後に通った割合(%)"),
                   (q, "L", "通るまでの時間 log10(1+分)")]:
    t, g = boot(d, col)
    print(f"\n== {nm}(理由文の長さの四分位)==")
    print(t.to_string(index=False))
    print(f"  長い − 短い = {g[0]:+.3f} [{g[1]:.3f}, {g[2]:.3f}]・MDE {g[3]:.3f}")
    out.append(t.rename(columns={col: "値"}).assign(指標=nm))
    out.append(pd.DataFrame([{"段": "長い − 短い", "値": round(g[0], 3), "95%下": round(g[1], 3),
                              "95%上": round(g[2], 3), "件数": np.nan, "指標": nm}]))
pd.concat(out, ignore_index=True).to_csv(f"{OUT}/stop_to_retry.csv", index=False)
print(f"\n{OUT}/stop_to_retry.csv を書いた")

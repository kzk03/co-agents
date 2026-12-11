"""2026-12-10: セッションの経過時間で見ても、黙って止める割合は変わらないか。

なぜ
  主張 121 は「そのセッションで何回目の止めか」で並べた。だが疲れは**回数**ではなく**時間**で来るかもしれない。
  時間で並べ直して、同じ結論になるかを確かめる(主張 121 の頑健性)。

やったこと
  単位は中断(`turn_interrupts` の呼び出しに結びつき `action` のあるもの)。
  セッションの最初の呼び出しからの**経過分**で段を作る: 0-10 / 10-30 / 30-60 / 60-180 / 180+ 分。
  段ごとに「黙って止めた割合(%)」を出す。**セッションで中心化した版**も並べる
  (各値からそのセッションの平均を引く。2 回以上止めたセッションだけ)。
  区間は人を単位の bootstrap 2,000 回・seed 0。MDE も出す。
  負の対照: 同じ段で「read を止めた割合」(経過時間で変わらないはず)。

出力
  data/derived/silence_over_time.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/silence_over_time.py(約 1 分)
"""
import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)
L = ["0-10 分", "10-30", "30-60", "60-180", "180+"]

it = con.sql("""select session_id, t, ts, action, "中身なし" nn from 'data/derived/turn_interrupts.parquet'
                where t_call is not null and action is not null and ts is not null""").df()
it["ts"] = pd.to_datetime(it.ts, utc=True)
it["黙って"] = it.nn.fillna(False).astype(bool).astype(float)
it["read か"] = (it.action == "read").astype(float)
s = con.sql("""select session_id, any_value(user_id) user_id, min(timestamp) t0
               from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and user_id is not null and timestamp is not null
               group by session_id""").df()
s["t0"] = pd.to_datetime(s.t0, utc=True)
d = it.merge(s, on="session_id", how="inner")
d["経過分"] = (d.ts - d.t0).dt.total_seconds() / 60
d = d[d.経過分 >= 0].copy()
d["段"] = pd.cut(d.経過分, [-0.001, 10, 30, 60, 180, 10 ** 9], labels=L)
print(f"中断 {len(d):,}・セッション {d.session_id.nunique():,}・人 {d.user_id.nunique():,}")
print(f"経過分の中央値 {d.経過分.median():.1f} 分")
print(d.段.value_counts().reindex(L).to_string())

ns = d.groupby("session_id").size()
d2 = d[d.session_id.isin(ns[ns >= 2].index)].copy()
for c in ["黙って", "read か"]:
    d2[c + "_中心化"] = d2[c] - d2.groupby("session_id")[c].transform("mean")
COLS = ["黙って", "read か"]
C2 = ["黙って_中心化", "read か_中心化"]


def rates(df, cols):
    return df.groupby("段", observed=True)[cols].mean().reindex(L)


def boot(df, cols):
    pt = rates(df, cols)
    us = df.user_id.unique()
    idx = {x: g.index.values for x, g in df.groupby("user_id")}
    acc = np.array([rates(df.loc[np.concatenate([idx[x] for x in RNG.choice(us, len(us), replace=True)])],
                          cols).values for _ in range(2000)], dtype=float)
    return pt, acc


rows = []
for df, cols, tag in [(d, COLS, "全体"), (d2, C2, "セッションで中心化")]:
    pt, acc = boot(df, cols)
    for j, c in enumerate(cols):
        for i, lv in enumerate(L):
            rows.append({"版": tag, "指標": c, "段": lv, "件数": int((df.段 == lv).sum()),
                         "値(%)": round(float(pt.iloc[i, j]) * 100, 2),
                         "95%下": round(float(np.nanpercentile(acc[:, i, j], 2.5)) * 100, 2),
                         "95%上": round(float(np.nanpercentile(acc[:, i, j], 97.5)) * 100, 2),
                         "MDE": round(2.8 * float(np.nanstd(acc[:, i, j])) * 100, 2)})
t = pd.DataFrame(rows)
t.to_csv("data/derived/silence_over_time.csv", index=False)
for tag in ["全体", "セッションで中心化"]:
    for c in (COLS if tag == "全体" else C2):
        print(f"\n== [{tag}] {c} ==")
        print(t[(t.版 == tag) & (t.指標 == c)][["段", "件数", "値(%)", "95%下", "95%上", "MDE"]].to_string(index=False))

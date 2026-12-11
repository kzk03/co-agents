"""2026-12-10: 止められた呼び出しは、その前の「間」が長いか。

なぜ
  主張 111 で、止めの効きは**直前 1 本**に限られ、読みが続いた長さでは説明できないと分かった。
  では直前の何が効いているのか。いちばん素直な候補は**間(時間)**:
  エージェントが黙って時間を使っているときに人が割り込む、という読み
  (主張 109 の C の例にも「what is taking so long?」「You are hanging」がある)。
  間が長いほど止められるなら、「人は中身ではなく**待たされたこと**に反応している」ことになり、
  md に書いて防ぐ話ではなくなる。

やったこと
  単位は呼び出し。セッションの中を時刻順に並べ、**直前の呼び出しからの間**(秒)を出す。
  分布が大きく歪むので **log10(1+秒)の平均**で比べ、元の秒に戻して示す。
  止められた呼び出し(veto_labels の label_k3 つき)とそうでない呼び出しを、**行為で層化**して比べる。
  段でも見る(用量反応): 0-5 秒 / 5-30 / 30-120 / 120-600 / 600 秒以上 の止める率。
  負の対照: **直後の間**(止めると次が遅れるので、こちらは差が出て当たり前 = 正の対照に近い)ではなく、
  **そのセッションの間の中央値**(セッション全体の速さ)を使う。これで差が出たら、
  見ているのは「その呼び出しの間」ではなく「そのセッションがもともと遅い」こと。
  区間は人を単位の bootstrap 2,000 回・seed 0((人, 行為, 段)まで畳んでから引き直す)。MDE も出す。

  注: timestamp は datetime64[マイクロ秒]。差は .dt.total_seconds() で取る(astype("int64") は使わない)。

出力
  data/derived/gap_before_stop.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/gap_before_stop.py(約 4 分)
"""
import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)

c = con.sql("""
  select session_id, user_id, timestamp, tool_call_id, turn_number, action
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and user_id is not null and timestamp is not null
""").df().sort_values(["session_id", "timestamp", "turn_number"]).reset_index(drop=True)
c["timestamp"] = pd.to_datetime(c.timestamp, utc=True)
c["前の間"] = c.groupby("session_id").timestamp.diff().dt.total_seconds()
c = c[c.前の間.notna() & (c.前の間 >= 0)].copy()
# 2026-12-10: 間が長いのは「人が新しく指示を出すのを待っていた」だけかもしれない。
# **その間に人の発話が挟まっているか**を直接見て、挟まっているものを落とした版も出す。
# (turn_number は呼び出しごとに増えるので turn の切れ目には使えなかった。)
_p = con.sql("""select session_id, timestamp from 'data/swe-chat/conversations.parquet'
                where turn_type='user_prompt' and timestamp is not null""").df()
_p["timestamp"] = pd.to_datetime(_p.timestamp, utc=True)
_pm = {k: np.sort(g.timestamp.values) for k, g in _p.groupby("session_id")}
c["prev_t"] = c.groupby("session_id").timestamp.shift(1)
_f = []
for sid, g in c.groupby("session_id"):
    arr = _pm.get(sid)
    if arr is None or not len(arr):
        _f.append(pd.Series(False, index=g.index)); continue
    hi = np.searchsorted(arr, g.timestamp.values, side="right")
    lo = np.searchsorted(arr, g.prev_t.values, side="right")
    _f.append(pd.Series(hi > lo, index=g.index))
c["人の発話をはさむ"] = pd.concat(_f).reindex(c.index).fillna(False)
print(f"  間に人の発話をはさむ呼び出し {int(c.人の発話をはさむ.sum()):,} / {len(c):,}")
c["lg"] = np.log10(1 + c.前の間)
c["セッションの速さ"] = c.groupby("session_id").lg.transform("median")
print(f"呼び出し {len(c):,}・セッション {c.session_id.nunique():,}・人 {c.user_id.nunique():,}")
print(f"間の中央値 {c.前の間.median():.1f} 秒")

v = con.sql("""select distinct session_id, tool_call_id, true 止め
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null and tool_call_id is not null""").df()
n0 = len(c)
c = c.merge(v, on=["session_id", "tool_call_id"], how="left")
assert len(c) == n0
c["止め"] = c.止め.fillna(False).astype(bool)
print(f"止め {int(c.止め.sum()):,}")

B = [-0.001, 5, 30, 120, 600, 10 ** 9]
L = ["0-5 秒", "5-30", "30-120", "120-600", "600+"]
c["間の段"] = pd.cut(c.前の間, B, labels=L)

w0 = c[c.止め].groupby("action").size()


def boot_rows(agg, valcol, ncol, levels, levcol):
    def f(df):
        g = df.groupby([levcol, "action"], observed=True).agg(s=(valcol, "sum"), n=(ncol, "sum")).reset_index()
        g = g[g.n > 0]
        g["w"] = g.action.map(w0).fillna(0)
        g["num"] = g.s / g.n * g.w
        t = g.groupby(levcol, observed=True).agg(num=("num", "sum"), w=("w", "sum"))
        return (t.num / t.w).reindex(levels)
    pt = f(agg)
    us = agg.user_id.unique()
    idx = {u: gg.index.values for u, gg in agg.groupby("user_id")}
    acc = [f(agg.loc[np.concatenate([idx[u] for u in RNG.choice(us, len(us), replace=True)])]).values
           for _ in range(2000)]
    return pt, np.array(acc, dtype=float)


rows = []
# (1) 止められた/られなかった で 前の間 を比べる
agg = c.groupby(["user_id", "action", "止め"], observed=True).agg(
    s=("lg", "sum"), n=("lg", "size"), s2=("セッションの速さ", "sum")).reset_index()
for col, nm in [("s", "直前の間 log10(1+秒)"), ("s2", "[負の対照] セッションの間の中央値")]:
    pt, acc = boot_rows(agg, col, "n", [False, True], "止め")
    d = pt[True] - pt[False]
    dd = acc[:, 1] - acc[:, 0]
    rows.append({"切り口": nm, "段": "止められた − られなかった",
                 "値": round(float(d), 4),
                 "元の秒(止められた)": round(10 ** float(pt[True]) - 1, 1),
                 "元の秒(られなかった)": round(10 ** float(pt[False]) - 1, 1),
                 "95%下": round(float(np.nanpercentile(dd, 2.5)), 4),
                 "95%上": round(float(np.nanpercentile(dd, 97.5)), 4),
                 "MDE": round(2.8 * float(np.nanstd(dd)), 4)})
t1 = pd.DataFrame(rows)
print("\n== 止められた呼び出しの直前の間 ==")
print(t1.to_string(index=False))

# (2) 間の段ごとの止める率(用量反応)
agg2 = c.groupby(["user_id", "action", "間の段"], observed=True).agg(
    s=("止め", "sum"), n=("止め", "size")).reset_index()
pt, acc = boot_rows(agg2, "s", "n", L, "間の段")
rows2 = []
for k, lv in enumerate(L):
    rows2.append({"段": lv, "呼び出し": int((c.間の段 == lv).sum()), "止め": int(((c.間の段 == lv) & c.止め).sum()),
                  "止める率(permil)": round(float(pt.iloc[k]) * 1000, 2),
                  "95%下": round(float(np.nanpercentile(acc[:, k], 2.5)) * 1000, 2),
                  "95%上": round(float(np.nanpercentile(acc[:, k], 97.5)) * 1000, 2),
                  "MDE": round(2.8 * float(np.nanstd(acc[:, k])) * 1000, 2)})
t2 = pd.DataFrame(rows2)

# (3) turn の変わり目を落とした版(間がエージェント側だけになる)
cc = c[~c.人の発話をはさむ].copy()
print(f"\n== turn の中だけ(人の発話をはさまない){len(cc):,} 呼び出し・止め {int(cc.止め.sum()):,} ==")
agg3 = cc.groupby(["user_id", "action", "間の段"], observed=True).agg(
    s=("止め", "sum"), n=("止め", "size")).reset_index()
w0b = cc[cc.止め].groupby("action").size()
_w0 = w0
w0 = w0b
pt3, acc3 = boot_rows(agg3, "s", "n", L, "間の段")
w0 = _w0
rows3 = []
for k, lv in enumerate(L):
    rows3.append({"段": lv, "呼び出し": int((cc.間の段 == lv).sum()), "止め": int(((cc.間の段 == lv) & cc.止め).sum()),
                  "止める率(permil)": round(float(pt3.iloc[k]) * 1000, 2),
                  "95%下": round(float(np.nanpercentile(acc3[:, k], 2.5)) * 1000, 2),
                  "95%上": round(float(np.nanpercentile(acc3[:, k], 97.5)) * 1000, 2),
                  "MDE": round(2.8 * float(np.nanstd(acc3[:, k])) * 1000, 2)})
t3 = pd.DataFrame(rows3)
print(t3.to_string(index=False))
pd.concat([t1.assign(表="差"), t2.assign(表="用量反応"), t3.assign(表="用量反応(turn の中だけ)")], ignore_index=True).to_csv(
    "data/derived/gap_before_stop.csv", index=False)
print("\n== 直前の間の段ごとの止める率(行為で層化)==")
print(t2.to_string(index=False))

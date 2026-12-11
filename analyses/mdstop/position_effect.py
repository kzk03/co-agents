"""2026-12-11: 「人はセッションの序盤を見ている」はファイル編集だけか。そして実用になるか。

なぜ
  主張 128 で「止めるファイル編集はセッションの序盤に集中(1-10 本目は 316 本目以降の 19 倍)」と分かった。
  2 つ確かめる:
    (1) **ほかの行為でも同じか**(file_edit だけの性質か、人の見張り方そのものか)
    (2) **実用になるか**(序盤だけ見せると、どれだけの止めを何本で拾えるか)

やったこと
  単位は呼び出し(entireio を除く、補っていない user_id、時刻のあるもの)。
  セッション内の位置(何本目か)で段を作る: 1-10 / 10-32 / 32-100 / 100-316 / 316+。
  (1) **行為ごと**に段ごとの止める率(permil)を出す(呼び出し 5,000 件以上・止め 40 件以上の行為)。
      1-10 本目と 316+ 本目の比(何倍か)も出す。
      人を単位の bootstrap 2,000 回・seed 0 で、比の区間も出す。
  (2) **累積**: セッションの先頭から k 本目までを見せたとき、
      見せる本数の割合・拾える止めの割合・適中率・当たり 1 件あたりの空振り。
      file_edit だけの版と、すべての行為の版を並べる。

出力
  data/derived/position_effect.csv
  data/derived/position_cumulative.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/position_effect.py(約 3 分)
"""
import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)
L = ["1-10", "10-32", "32-100", "100-316", "316+"]
BINS = [0, 10, 32, 100, 316, 10 ** 9]

c = con.sql("""
  select session_id, user_id, timestamp, tool_call_id, turn_number, action
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and user_id is not null and timestamp is not null
""").df().sort_values(["session_id", "timestamp", "turn_number"]).reset_index(drop=True)
c["位置"] = c.groupby("session_id").cumcount() + 1
c["段"] = pd.cut(c.位置, BINS, labels=L)
v = con.sql("""select distinct session_id, tool_call_id, true 止め
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null and tool_call_id is not null""").df()
n0 = len(c)
c = c.merge(v, on=["session_id", "tool_call_id"], how="left")
assert len(c) == n0
c["y"] = c.止め.fillna(False).astype(int)
print(f"呼び出し {len(c):,}・止め {int(c.y.sum()):,}・人 {c.user_id.nunique():,}")


def boot_ratio(d, B=2000):
    us = d.user_id.unique()
    idx = {u: g.index.values for u, g in d.groupby("user_id")}
    out = []
    for _ in range(B):
        pick = RNG.choice(us, len(us), replace=True)
        s = d.loc[np.concatenate([idx[u] for u in pick])]
        a = s[s.段 == "1-10"]
        b = s[s.段 == "316+"]
        if len(a) == 0 or len(b) == 0 or b.y.sum() == 0:
            out.append(np.nan)
            continue
        out.append((a.y.mean()) / (b.y.mean()))
    o = np.array(out, dtype=float)
    return np.nanpercentile(o, 2.5), np.nanpercentile(o, 97.5)


rows = []
for a, d in c.groupby("action"):
    if len(d) < 5000 or d.y.sum() < 40:
        continue
    g = d.groupby("段", observed=True).agg(呼び出し=("y", "size"), 止め=("y", "sum"))
    g["率"] = g.止め / g.呼び出し * 1000
    g = g.reindex(L)
    if g.loc["316+", "止め"] in (0, np.nan) or pd.isna(g.loc["1-10", "率"]):
        ratio, lo, hi = np.nan, np.nan, np.nan
    else:
        ratio = g.loc["1-10", "率"] / g.loc["316+", "率"]
        lo, hi = boot_ratio(d)
    r = {"行為": a, "呼び出し": len(d), "止め": int(d.y.sum())}
    for lv in L:
        r[f"{lv}(permil)"] = round(float(g.loc[lv, "率"]), 2) if not pd.isna(g.loc[lv, "率"]) else np.nan
    r["1-10 / 316+ の比"] = round(ratio, 1) if not pd.isna(ratio) else np.nan
    r["95%下"] = round(lo, 1) if not pd.isna(lo) else np.nan
    r["95%上"] = round(hi, 1) if not pd.isna(hi) else np.nan
    rows.append(r)
t = pd.DataFrame(rows).sort_values("止め", ascending=False)
t.to_csv("data/derived/position_effect.csv", index=False)
print("\n== 行為ごとの、セッション内の位置と止める率 ==")
print(t.to_string(index=False))

print("\n== 累積: セッションの先頭から k 本目までを見せると ==")
cum = []
for tag, d in [("すべての行為", c), ("file_edit だけ", c[c.action == "file_edit"])]:
    tot_y, tot_n = d.y.sum(), len(d)
    for k in [10, 32, 100, 316]:
        sub = d[d.位置 <= k]
        hit = int(sub.y.sum())
        cum.append({"母集団": tag, "先頭から": f"{k} 本目まで",
                    "見せる本数": len(sub), "見せる割合(%)": round(len(sub) / tot_n * 100, 1),
                    "当たり": hit, "拾える止め(%)": round(hit / tot_y * 100, 1),
                    "適中率(%)": round(hit / max(len(sub), 1) * 100, 3),
                    "lift": round((hit / max(len(sub), 1)) / (tot_y / tot_n), 2),
                    "空振り/当たり": round((len(sub) - hit) / max(hit, 1), 1)})
cu = pd.DataFrame(cum)
cu.to_csv("data/derived/position_cumulative.csv", index=False)
print(cu.to_string(index=False))

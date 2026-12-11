"""2026-12-11: 主張 128・129(序盤のファイル編集に止めが集中)に、生存者バイアスの切り分けを当て直す。

なぜ
  主張 137 で、**ターンの中の位置**の勾配(人の発話から離れるほど止めない)は
  **生存者バイアス**だと分かった —— 止められた走りが早く終わるので、後ろには見られていない走りだけが残る。
  同じことが**セッションの中の位置**(主張 128・129)にも起きていないかを確かめる。
  128・129 は論文で唯一の具体的な手がかりなので、ここが崩れると出口が無くなる。

  129 は既に「両方の段に file_edit があるセッションだけ」で比べ直している(+43.22permil [3.68, 82.64])。
  だがその条件は **file_edit が後ろの段にあるか**という、結果と相関しうるものでそろえている。
  ここでは **セッションの総呼び出し数**でそろえる(結果と関係しない量)。

やったこと
  file_edit の呼び出しだけを見る。セッションの**総呼び出し数**が N 本以上のセッションに限り、
  その中で **1-10 本目** と **後ろ(N-9〜N 本目)** の止める率を比べる。
  N = 50 / 100 / 200 / 400 の 4 通りで見る(そろえ方の強さを変えて、結果が動くかを見る)。
  確認モードはそろえる(主張 108)。人を単位の bootstrap 2,000 回・seed 0。
  負の対照として `run`(主張 129 で平坦だった行為)にも同じことをする。

出力
  data/derived/position_survivor.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/position_survivor.py(約 5 分)
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

calls = con.sql("""select session_id, user_id, tool_call_id, action, perm_mode, timestamp as ts
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and timestamp is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
calls = calls.sort_values(["session_id", "ts"]).reset_index(drop=True)
stop = con.sql("""select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
                  where not is_entireio and label_k3 is not null""").df()
calls["止め"] = calls.set_index(["session_id", "tool_call_id"]).index.isin(
    stop.set_index(["session_id", "tool_call_id"]).index)
calls["位置"] = calls.groupby("session_id").cumcount() + 1
N = calls.groupby("session_id").size()
calls["総数"] = calls.session_id.map(N)
print(f"== 呼び出し {len(calls):,}・セッション {calls.session_id.nunique():,}・止め {int(calls.止め.sum()):,} ==")


def rate(d):
    """確認モードをそろえた、段ごとの止める率(permil)。人を単位の bootstrap。"""
    users = d.user_id.dropna().unique()
    if len(users) < 5:
        return None
    idx = {u: g.index.values for u, g in d[d.user_id.notna()].groupby("user_id")}
    wt = d.groupby("perm_mode").size()
    wt = wt / wt.sum()

    def est(dd):
        g = dd.groupby(["perm_mode", "段"], observed=True).止め.agg(["sum", "count"])
        out = {}
        for k in ["頭", "後ろ"]:
            try:
                h = g.xs(k, level="段")
            except KeyError:
                out[k] = np.nan
                continue
            w = wt.reindex(h.index).fillna(0)
            out[k] = float((h["sum"] / h["count"] * w).sum() / w.sum() * 1000) if w.sum() > 0 else np.nan
        return out

    rng = np.random.default_rng(0)
    bs = [est(d.loc[np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)])])
          for _ in range(2000)]
    e = est(d)
    o = {}
    for k in ["頭", "後ろ"]:
        a = np.array([x[k] for x in bs])
        a = a[np.isfinite(a)]
        o[k] = (e[k], np.percentile(a, 2.5), np.percentile(a, 97.5))
    df = np.array([x["頭"] - x["後ろ"] for x in bs])
    df = df[np.isfinite(df)]
    o["差"] = (e["頭"] - e["後ろ"], np.percentile(df, 2.5), np.percentile(df, 97.5), 2.8 * np.std(df))
    return o


rows = []
for act in ["file_edit", "run"]:
    for n in [50, 100, 200, 400]:
        d = calls[(calls.action == act) & (calls.総数 >= n)].copy()
        d = d[(d.位置 <= 10) | (d.位置 > d.総数 - 10)]
        d["段"] = np.where(d.位置 <= 10, "頭", "後ろ")
        if d.止め.sum() < 15:
            rows.append({"行為": act, "総呼び出し": f"{n} 本以上", "セッション": d.session_id.nunique(),
                         "止め": int(d.止め.sum()), "頭": np.nan, "後ろ": np.nan, "差": np.nan,
                         "95%下": np.nan, "95%上": np.nan, "MDE": np.nan})
            continue
        o = rate(d)
        if o is None:
            continue
        rows.append({"行為": act, "総呼び出し": f"{n} 本以上", "セッション": d.session_id.nunique(),
                     "止め": int(d.止め.sum()),
                     "頭": round(o["頭"][0], 2), "後ろ": round(o["後ろ"][0], 2),
                     "差": round(o["差"][0], 2), "95%下": round(o["差"][1], 2),
                     "95%上": round(o["差"][2], 2), "MDE": round(o["差"][3], 2)})
t = pd.DataFrame(rows)
print("\n== 同じ長さまで届いたセッションの中で、頭(1-10 本目)と後ろ(最後の 10 本)を比べる ==")
print("   (単位は permil。差は 頭 − 後ろ)")
print(t.to_string(index=False))
t.to_csv(f"{OUT}/position_survivor.csv", index=False)
print(f"\n{OUT}/position_survivor.csv を書いた")

# ---- (2) 中断も正解に足して件数を増やす ----
# 止めだけだと file_edit の正解が 24 件で薄く、そろえ方を強める(100 本以上)と数えられない。
# 主張 115 で確かめた**中断**(turn_interrupts)も「人の介入」として足す(主張 128・129 で効いた手)。
print("\n== (2) 中断も足して数え直す ==")
it = con.sql("""select distinct session_id, t_call from 'data/derived/turn_interrupts.parquet'
                where t_call is not null""").df()
it["turn_number"] = it.t_call.astype("int64")
it = it[["session_id", "turn_number"]].drop_duplicates()
it["中断"] = True
tn = con.sql("""select session_id, tool_call_id, turn_number from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio and timestamp is not null""").df()
n0 = len(calls)
calls = calls.merge(tn.drop_duplicates(["session_id", "tool_call_id"]), on=["session_id", "tool_call_id"], how="left")
calls = calls.merge(it, on=["session_id", "turn_number"], how="left")
calls = calls.drop_duplicates(["session_id", "tool_call_id", "位置"])
print(f"  行数 {n0:,} → {len(calls):,}")
calls["止め"] = calls.止め.astype(bool) | calls.中断.fillna(False).astype(bool)
print(f"  介入(止め または 中断)= {int(calls.止め.sum()):,}")

rows = []
for act in ["file_edit", "run", "git_read"]:
    for n in [50, 100, 200, 400]:
        d = calls[(calls.action == act) & (calls.総数 >= n)].copy()
        d = d[(d.位置 <= 10) | (d.位置 > d.総数 - 10)]
        d["段"] = np.where(d.位置 <= 10, "頭", "後ろ")
        if d.止め.sum() < 15:
            continue
        o = rate(d)
        if o is None:
            continue
        rows.append({"行為": act, "総呼び出し": f"{n} 本以上", "セッション": d.session_id.nunique(),
                     "介入": int(d.止め.sum()), "頭": round(o["頭"][0], 2), "後ろ": round(o["後ろ"][0], 2),
                     "差": round(o["差"][0], 2), "95%下": round(o["差"][1], 2),
                     "95%上": round(o["差"][2], 2), "MDE": round(o["差"][3], 2)})
t2 = pd.DataFrame(rows)
print(t2.to_string(index=False))
t2.to_csv(f"{OUT}/position_survivor_k2.csv", index=False)
print(f"{OUT}/position_survivor_k2.csv を書いた")

# ---- (3) 段の切り方を主張 129 と同じにする(1-32 本目 対 33 本目以降)----
# (2) で差が消えたのは「中断を足したから」か「後ろを**最後の 10 本**にしたから」か。
# 段の切り方だけを主張 129 と同じ(32 本目で切る)に戻して、どちらが効いているかを見る。
print("\n== (3) 段を 1-32 本目 対 33 本目以降にする(中断込み)==")
rows = []
for act in ["file_edit", "run", "git_read"]:
    for n in [100, 200, 400]:
        d = calls[(calls.action == act) & (calls.総数 >= n)].copy()
        d["段"] = np.where(d.位置 <= 32, "頭", "後ろ")
        if d.止め.sum() < 15:
            continue
        o = rate(d)
        if o is None:
            continue
        rows.append({"行為": act, "総呼び出し": f"{n} 本以上", "セッション": d.session_id.nunique(),
                     "介入": int(d.止め.sum()), "頭(1-32)": round(o["頭"][0], 2),
                     "後ろ(33+)": round(o["後ろ"][0], 2), "差": round(o["差"][0], 2),
                     "95%下": round(o["差"][1], 2), "95%上": round(o["差"][2], 2),
                     "MDE": round(o["差"][3], 2)})
t3 = pd.DataFrame(rows)
print(t3.to_string(index=False))
t3.to_csv(f"{OUT}/position_survivor_k3.csv", index=False)
print(f"{OUT}/position_survivor_k3.csv を書いた")

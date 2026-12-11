"""2026-12-11: 「止めるファイル編集は序盤に集中」を、同じセッションの中で確かめ直す。

なぜ
  主張 128・129 の用量反応は**素の率**で、人・セッションの長さ・作業の中身をそろえていない。
  短いセッションは後ろの段に現れないので、段ごとにセッションの構成が違う(いちばん効きそうな交絡)。
  **同じセッションの中**で序盤と後半を比べれば、セッションも人もまるごと落ちる。

やったこと
  単位は file_edit の呼び出し。セッション内の位置で **序盤(1-32 本目)** と **後半(33 本目以降)** に分ける。
  **両方に file_edit があるセッションだけ**を使い、セッションごとに
  (序盤の止める率 − 後半の止める率)を出し、**止めの件数で重みづけて**合わせる。
  区間は人を単位の bootstrap 2,000 回・seed 0。MDE も出す。
  負の対照として、**位置が効かないはずの行為**(`run`・`git_read`。主張 129 で比が 1.0・0.9)でも
  同じ比べをする。ここで差が出たら、設計が「セッションの前半/後半」そのものを拾っている。
  あわせて **test_build**(主張 129 で 7.1 倍)でも同じ比べをする。

出力
  data/derived/position_within.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/position_within.py(約 3 分)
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
c["位置"] = c.groupby("session_id").cumcount() + 1
v = con.sql("""select distinct session_id, tool_call_id, true 止め
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null and tool_call_id is not null""").df()
n0 = len(c)
c = c.merge(v, on=["session_id", "tool_call_id"], how="left")
assert len(c) == n0
c["y"] = c.止め.fillna(False).astype(int)
# 2026-12-11: 止めだけだと file_edit の正解が 276 件で薄く、同じセッションの中では決められなかった。
# **中断も足す**(主張 115 で確かめた印。turn_interrupts の (session_id, t_call) を turn_number に合わせる)。
_it = con.sql("""select distinct session_id, t_call from 'data/derived/turn_interrupts.parquet'
                 where t_call is not null""").df()
_it["turn_number"] = _it.t_call.astype("int64")
_it = _it[["session_id", "turn_number"]].drop_duplicates()
_it["中断"] = True
_n = len(c)
c = c.merge(_it, on=["session_id", "turn_number"], how="left")
assert len(c) == _n
c["y2"] = (c.y.astype(bool) | c.中断.fillna(False).astype(bool)).astype(int)
print(f"介入(止め または 中断)= {int(c.y2.sum()):,}")
c["序盤"] = c.位置 <= 32
print(f"呼び出し {len(c):,}・止め {int(c.y.sum()):,}")


def boot(df, f, B=2000):
    us = df.user_id.unique()
    idx = {u: g.index.values for u, g in df.groupby("user_id")}
    out = []
    for _ in range(B):
        pick = RNG.choice(us, len(us), replace=True)
        out.append(f(df.loc[np.concatenate([idx[u] for u in pick])]))
    o = np.array(out, dtype=float)
    return np.nanpercentile(o, 2.5), np.nanpercentile(o, 97.5), np.nanstd(o)


rows = []
for ycol, ytag in [("y", "止めだけ"), ("y2", "止め または 中断")]:
  for act in ["file_edit", "test_build", "run", "git_read"]:
    d = c[c.action == act].rename(columns={ycol: "y_"})
    keep = d.groupby("session_id").序盤.nunique() == 2
    w = d[d.session_id.isin(keep[keep].index)].copy()
    if not len(w) or w.y_.sum() < 20:
        continue

    def f(x):
        g = x.groupby(["session_id", "序盤"]).agg(n=("y_", "size"), s=("y_", "sum")).reset_index()
        pv = g.pivot(index="session_id", columns="序盤", values=["n", "s"]).dropna()
        if not len(pv) or True not in pv["n"].columns or False not in pv["n"].columns:
            return np.nan
        r1 = pv[("s", True)] / pv[("n", True)]
        r0 = pv[("s", False)] / pv[("n", False)]
        ww = pv[("s", True)] + pv[("s", False)]          # 止めの件数で重みづけ
        if ww.sum() == 0:
            return np.nan
        return float(((r1 - r0) * ww).sum() / ww.sum() * 1000)

    lo, hi, se = boot(w, f)
    g = w.groupby("序盤").agg(呼び出し=("y_", "size"), 止め=("y_", "sum"))
    rows.append({"正解": ytag, "行為": act, "セッション": w.session_id.nunique(), "人": w.user_id.nunique(),
                 "呼び出し(序盤)": int(g.loc[True, "呼び出し"]), "止め(序盤)": int(g.loc[True, "止め"]),
                 "呼び出し(後半)": int(g.loc[False, "呼び出し"]), "止め(後半)": int(g.loc[False, "止め"]),
                 "差(序盤−後半, permil)": round(f(w), 2),
                 "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})
t = pd.DataFrame(rows)
t.to_csv("data/derived/position_within.csv", index=False)
print("\n== 同じセッションの中で、序盤(1-32 本目)と後半を比べる ==")
print(t.to_string(index=False))

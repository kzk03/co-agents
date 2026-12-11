"""2026-12-10: 「読んでいるだけ」が続いた長さと、人が止める率の用量反応。

なぜ
  主張 110 で「止めは読んでいるだけの直後に多い」(セッションと行為をそろえても +4.06pt)と分かった。
  本当に「探索が続いて動きが見えなくなったときに割り込む」なら、
  **読みが続いた本数が増えるほど止める率が上がる**はず(2 値でなく段で見る)。
  上がらなければ、直前 1 つだけの話で、長さは関係ない。

やったこと
  単位は呼び出し。セッションの中を時刻順に並べ、各呼び出しの**直前まで続いた読みの本数**を数える
  (read・read_only・git_read・git_history が何本続いたか。直前が読みでなければ 0)。
  段は 0 / 1 / 2-3 / 4-7 / 8+。
  止める率(その段の呼び出しのうち止められた割合、permil)を段ごとに出す。
  **行為で層化**(行為ごとに止めやすさも読みの続き方も違う)。
  負の対照: 「そのほか」が続いた本数で同じ段を作り、同じ比べをする。
  区間は人を単位の bootstrap 2,000 回・seed 0((人, 行為, 段)まで畳んでから引き直す)。MDE も出す。

出力
  data/derived/read_run_dose.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/read_run_dose.py(約 4 分)
"""
import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)
READ_ACT = ("read", "read_only", "git_read", "git_history")
OUT_ACT = ("file_edit", "test_build", "run", "bash_other")

c = con.sql("""
  select session_id, user_id, timestamp, tool_call_id, turn_number, action
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and user_id is not null and timestamp is not null
""").df().sort_values(["session_id", "timestamp", "turn_number"]).reset_index(drop=True)
print(f"呼び出し {len(c):,}・人 {c.user_id.nunique():,}")


def run_len(df, acts):
    """直前まで続いた acts の本数(自分は数えない)。"""
    is_a = df.action.isin(acts).astype(int).values
    sid = df.session_id.values
    out = np.zeros(len(df), dtype=int)
    run = 0
    for i in range(len(df)):
        if i > 0 and sid[i] == sid[i - 1]:
            out[i] = run
        else:
            out[i] = 0
            run = 0
        run = run + 1 if is_a[i] else 0
    return out


c["読み連"] = run_len(c, READ_ACT)
c["他連"] = run_len(c, tuple(set(c.action.unique()) - set(READ_ACT) - set(OUT_ACT)))
B = [-1, 0, 1, 3, 7, 10 ** 9]
L = ["0", "1", "2-3", "4-7", "8+"]
c["読み段"] = pd.cut(c.読み連, B, labels=L)
c["他段"] = pd.cut(c.他連, B, labels=L)

v = con.sql("""select distinct session_id, tool_call_id, true 止め
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null and tool_call_id is not null""").df()
n0 = len(c)
c = c.merge(v, on=["session_id", "tool_call_id"], how="left")
assert len(c) == n0
c["止め"] = c.止め.fillna(False).astype(bool)
# 2026-12-11: 主張 111 は MDE が大きく決められなかった(止め 1,971 件)。
# **中断も足す**(turn_interrupts、主張 115 の印)。主張 128・129 ではこの手で決まった。
_it = con.sql("""select distinct session_id, t_call from 'data/derived/turn_interrupts.parquet'
                 where t_call is not null""").df()
_it["turn_number"] = _it.t_call.astype("int64")
_it = _it[["session_id", "turn_number"]].drop_duplicates()
_it["中断"] = True
_n = len(c)
c = c.merge(_it, on=["session_id", "turn_number"], how="left")
assert len(c) == _n
c["介入"] = (c.止め | c.中断.fillna(False).astype(bool))
print(f"止め {int(c.止め.sum()):,} / 介入(止め または 中断) {int(c.介入.sum()):,}")


def boot(df, f, Bn=2000):
    us = df.user_id.unique()
    idx = {u: g.index.values for u, g in df.groupby("user_id")}
    out = []
    for _ in range(Bn):
        pick = RNG.choice(us, len(us), replace=True)
        out.append(f(df.loc[np.concatenate([idx[u] for u in pick])]))
    o = np.array(out, dtype=float)
    return np.nanpercentile(o, 2.5), np.nanpercentile(o, 97.5), np.nanstd(o)


# 2026-12-10: 段ごとに bootstrap を回すと 5 段 x 2,000 回 x groupby で終わらない。
# 1 回の引き直しで 5 段をまとめて出す。
rows = []
for ycol, ytag in [("止め", "止めだけ"), ("介入", "止め または 中断")]:
  for seg_col, nm0 in [("読み段", "読みが続いた本数"), ("他段", "[負の対照] そのほかが続いた本数")]:
    nm = f"[{ytag}] {nm0}"
    agg = c.groupby(["user_id", "action", seg_col], observed=True).agg(
        n=(ycol, "size"), s=(ycol, "sum")).reset_index().rename(columns={seg_col: "段"})
    w0 = c[c[ycol]].groupby("action").size()

    def rates(df):
        g = df.groupby(["段", "action"], observed=True).agg(s=("s", "sum"), n=("n", "sum")).reset_index()
        g = g[g.n > 0]
        g["w"] = g.action.map(w0).fillna(0)
        g["num"] = g.s / g.n * g.w
        t = g.groupby("段", observed=True).agg(num=("num", "sum"), w=("w", "sum"))
        return (t.num / t.w * 1000).reindex(L)

    pt = rates(agg)
    us = agg.user_id.unique()
    idx = {u: gg.index.values for u, gg in agg.groupby("user_id")}
    acc = []
    for _ in range(2000):
        pick = RNG.choice(us, len(us), replace=True)
        acc.append(rates(agg.loc[np.concatenate([idx[u] for u in pick])]).values)
    acc = np.array(acc, dtype=float)
    for k, lv in enumerate(L):
        lo, hi = np.nanpercentile(acc[:, k], 2.5), np.nanpercentile(acc[:, k], 97.5)
        se = np.nanstd(acc[:, k])
        rows.append({"切り口": nm, "段": lv, "呼び出し": int((c[seg_col] == lv).sum()),
                     "止め": int(((c[seg_col] == lv) & c[ycol]).sum()),
                     "止める率(permil)": round(float(pt.iloc[k]), 2),
                     "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})

t = pd.DataFrame(rows)
t.to_csv("data/derived/read_run_dose.csv", index=False)
for nm in t.切り口.unique():
    print(f"\n== {nm} ==")
    print(t[t.切り口 == nm][["段", "呼び出し", "止め", "止める率(permil)", "95%下", "95%上", "MDE"]].to_string(index=False))

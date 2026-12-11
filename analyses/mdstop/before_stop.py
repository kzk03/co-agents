"""2026-12-10: 止めは「人が中身を見られるもの」が出た直後に来るか。

なぜ
  主張 109 で、前もって書けない止めの 40.7% は**成果物の中身への判断**だと分かった
  (「この UI は詰まりすぎ」「この往復はこっちじゃない」)。
  これが本当なら、止めは **エージェントが人の見られるものを出した直後**に偏るはず
  (ファイルを編集した・テストを流した・コマンドを走らせた の直後)。
  逆に、ただ読んでいるだけの直後には止めが来にくいはず。
  これは主張 109 を**目で読んだ分類ではなく、行動の並びから**確かめることになる。

やったこと
  単位は呼び出し。セッションの中を時刻順に並べ、各呼び出しの**直前の呼び出し**の種類を見る。
    出力を生む … file_edit・test_build・run・bash_other(人が中身を見られるものが出る)
    生まない   … read・read_only・git_read・git_history(読んでいるだけ)
    そのほか   … 上のどちらでもない
  止められた呼び出し(veto_labels の label_k3 つき)と、止められなかった呼び出しで、
  「直前が 出力を生む だった割合」を比べる。
  **同じ行為の中で比べる**(行為ごとに止めやすさも直前の並びも違うため、行為で層化してから合わせる)。
  区間は人を単位の bootstrap 2,000 回・seed 0。MDE も出す。
  負の対照: 「直前が そのほか だった割合」でも同じ比べをする(ここで大きく動いたら印が粗い)。

出力
  data/derived/before_stop.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/before_stop.py(約 4 分)
"""
import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)

OUT_ACT = ("file_edit", "test_build", "run", "bash_other")
READ_ACT = ("read", "read_only", "git_read", "git_history")

print("== 呼び出しを時刻順に ==")
c = con.sql("""
  select session_id, user_id, timestamp, tool_call_id, turn_number, action
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and user_id is not null and timestamp is not null
""").df()
c = c.sort_values(["session_id", "timestamp", "turn_number"]).reset_index(drop=True)
print(f"  {len(c):,} 呼び出し・セッション {c.session_id.nunique():,}・人 {c.user_id.nunique():,}")

c["前の行為"] = c.groupby("session_id").action.shift(1)
c["直前が出力"] = c.前の行為.isin(OUT_ACT)
c["直前が読み"] = c.前の行為.isin(READ_ACT)
c["直前がそのほか"] = c.前の行為.notna() & ~c.直前が出力 & ~c.直前が読み
c = c[c.前の行為.notna()].copy()

v = con.sql("""
  select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
  where not is_entireio and label_k3 is not null and tool_call_id is not null
""").df()
v["止め"] = True
n0 = len(c)
c = c.merge(v, on=["session_id", "tool_call_id"], how="left")
assert len(c) == n0, (len(c), n0)      # 結合で行が増えていないか
c["止め"] = c.止め.fillna(False).astype(bool)
print(f"  止め {int(c.止め.sum()):,}")


COLS = ["直前が出力", "直前が読み", "直前がそのほか"]
agg = c.groupby(["user_id", "action", "止め"]).agg(
    n=("直前が出力", "size"), **{k: (k, "sum") for k in COLS}).reset_index()
print(f"  畳んだ後 {len(agg):,} 行")


def strat(df, col):
    g = df.groupby(["action", "止め"]).agg(s=(col, "sum"), nn=("n", "sum")).reset_index()
    pv = g.pivot(index="action", columns="止め", values=["s", "nn"])
    if True not in pv["nn"].columns or False not in pv["nn"].columns:
        return np.nan
    nt = pv[("nn", True)].fillna(0)
    ok = (nt > 0) & (pv[("nn", False)].fillna(0) > 0)
    if not ok.any():
        return np.nan
    rt = (pv[("s", True)] / pv[("nn", True)])[ok]
    rf = (pv[("s", False)] / pv[("nn", False)])[ok]
    w = nt[ok] / nt[ok].sum()
    return float(((rt - rf) * w).sum() * 100)


def boot(df, f, B=2000):
    us = df.user_id.unique()
    idx = {u: g.index.values for u, g in df.groupby("user_id")}
    out = []
    for _ in range(B):
        pick = RNG.choice(us, len(us), replace=True)
        out.append(f(df.loc[np.concatenate([idx[u] for u in pick])]))
    out = np.array(out, dtype=float)
    return np.nanpercentile(out, 2.5), np.nanpercentile(out, 97.5), np.nanstd(out)


rows = []
for col, nm in [("直前が出力", "直前が 出力を生む"), ("直前が読み", "直前が 読んでいるだけ"),
                ("直前がそのほか", "[負の対照] 直前が そのほか")]:
    f = lambda d, cc=col: strat(d, cc)
    lo, hi, se = boot(agg, f)
    rows.append({"指標": nm,
                 "止められた(%)": round(c[c.止め][col].mean() * 100, 2),
                 "止められず(%)": round(c[~c.止め][col].mean() * 100, 2),
                 "差(行為で層化, pt)": round(f(agg), 2),
                 "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})
# 2026-12-10: 行為は連なる(読みは読みに続く)ので、「直前が読み」が多いのは
# セッションの中の作業の並びのせいかもしれない。**セッションもそろえた版**を出す
# (止めのあるセッション・同じ行為の中だけで比べる)。
agg2 = c.groupby(["user_id", "session_id", "action", "止め"]).agg(
    n=("直前が出力", "size"), **{k: (k, "sum") for k in COLS}).reset_index()
cells = agg2.groupby(["session_id", "action"]).止め.nunique()
keep2 = cells[cells == 2].index
agg2 = agg2.set_index(["session_id", "action"]).loc[keep2].reset_index()
print(f"  セッションもそろえた版: {agg2.session_id.nunique():,} セッション・{len(agg2):,} 行")


def strat2(df, col):
    g = df.groupby(["session_id", "action", "止め"]).agg(s=(col, "sum"), nn=("n", "sum")).reset_index()
    g["r"] = g.s / g.nn
    pv = g.pivot(index=["session_id", "action"], columns="止め", values=["r", "nn"]).dropna()
    if not len(pv):
        return np.nan
    w = pv[("nn", True)]
    return float(((pv[("r", True)] - pv[("r", False)]) * w).sum() / w.sum() * 100)


for col, nm in [("直前が出力", "直前が 出力を生む"), ("直前が読み", "直前が 読んでいるだけ"),
                ("直前がそのほか", "[負の対照] 直前が そのほか")]:
    f = lambda d, cc=col: strat2(d, cc)
    lo, hi, se = boot(agg2, f)
    rows.append({"指標": f"[セッションもそろえる] {nm}", "止められた(%)": np.nan, "止められず(%)": np.nan,
                 "差(行為で層化, pt)": round(f(agg2), 2),
                 "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})

t = pd.DataFrame(rows)
t.to_csv("data/derived/before_stop.csv", index=False)
print("\n== 止められた呼び出しの直前は何だったか ==")
print(t.to_string(index=False))

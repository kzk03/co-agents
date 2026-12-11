"""CCC5 の図。parallel_oversight.py・parallel_consequences.py の出力だけを並べる(新しい数字は作らない)。

出力: docs/figs/paper/fig_parallel_use.png(並べて走らせるのは既定か)
      docs/figs/paper/fig_parallel_budget.png(注意の予算)
      docs/figs/paper/fig_parallel_dose.png(度合いごとの見張りと結果)
実行: docker compose run --rm -T -e MPLCONFIGDIR=/tmp/mpl app python analyses/parallel/parallel_figures.py
"""
import os
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import AQUA, BLUE, GRAY, INK2, ORANGE  # noqa: E402

D = os.environ.get("CCC5_OUT", "data/derived")
FIG = "docs/figs/paper"
os.makedirs(FIG, exist_ok=True)
calls = pd.read_parquet(f"{D}/parallel_calls.parquet", columns=["user_id", "user_inferred", "ts", "conc_back_5"])
c = calls[~calls.user_inferred]

# ---- 図 1: 並べて走らせるのは既定か
fig, ax = plt.subplots(1, 3, figsize=(11.5, 3.2))
k = np.clip(c.conc_back_5, 0, 9)
v = k.value_counts(normalize=True).sort_index() * 100
ax[0].bar(v.index, v.values, color=[GRAY if i == 0 else BLUE for i in v.index])
ax[0].set_xticks(range(10), ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9+"])
ax[0].set_title("(a) 同時に動いていた別のセッションの数")
ax[0].set_xlabel("直前 5 分に動いていた別のセッション"); ax[0].set_ylabel("呼び出しの割合 (%)")

pp = c.groupby("user_id").conc_back_5.agg(["size", lambda s: (s >= 1).mean()])
pp.columns = ["n", "share"]
pp = pp[pp.n >= 200].sort_values("share")
ax[1].plot(np.arange(len(pp)) / len(pp) * 100, pp.share.values * 100, color=BLUE, lw=2)
ax[1].axhline(50, color=GRAY, ls=":", lw=1)
ax[1].set_title(f"(b) 人ごとの並行率({len(pp)} 人)")
ax[1].set_xlabel("人(並行率の小さい順、%)"); ax[1].set_ylabel("並行の呼び出しの割合 (%)")

cm = c.copy()
cm["月"] = cm.ts.dt.strftime("%Y-%m")
mt = cm.groupby("月").agg(share=("conc_back_5", lambda s: (s >= 1).mean()), n=("ts", "size"))
mt = mt[mt.n >= 5000]
ax[2].plot(mt.index, mt.share * 100, "o-", color=ORANGE, lw=2)
ax[2].set_ylim(0, 100)
ax[2].set_title("(c) 月ごとの並行率")
ax[2].tick_params(axis="x", rotation=45)
ax[2].set_ylabel("並行の呼び出しの割合 (%)")
fig.tight_layout(); fig.savefig(f"{FIG}/fig_parallel_use.png"); plt.close(fig)
print("fig_parallel_use.png", flush=True)

# ---- 図 2: 注意の予算
bt = pd.read_csv(f"{D}/parallel_budget_table.csv")
bt = bt[bt.枠 >= 100]   # N=9+ は枠 10・1 人しかないので図からは外す
bd = pd.read_csv(f"{D}/parallel_budget.csv")
fig, ax = plt.subplots(1, 3, figsize=(11.5, 3.2))
x = np.arange(len(bt))
ax[0].bar(x - 0.2, bt["発話"], 0.4, label="人の発話", color=BLUE)
ax[0].bar(x + 0.2, bt["止め"], 0.4, label="止め", color=ORANGE)
ax[0].set_xticks(x, bt.Ncat.astype(str)); ax[0].legend(frameon=False, fontsize=9)
ax[0].set_title("(a) 10 分あたりの人の手数")
ax[0].set_ylabel("件"); ax[0].set_xlabel("同時に動いていたセッションの数 N")
ax[1].bar(x, bt["呼び出し"], 0.6, color=AQUA)
ax[1].set_xticks(x, bt.Ncat.astype(str))
ax[1].set_title("(b) 10 分あたりのエージェントの呼び出し")
ax[1].set_ylabel("件"); ax[1].set_xlabel("N")
# (c) 呼び出しあたりの人の手数を、N=1 を 1 とした比で出す(同じ人の中の推定値)
def ratio(nm):
    """N=1 を 1 とした比と 95% 区間。2026-12-09 の訂正で、合計どうしの比(プール)に替えた
    (parallel_budget_sens.csv)。前は枠ごとの率の平均で、N=1 の短い枠に押し上げられていた。"""
    sv = pd.read_csv(f"{D}/parallel_budget_sens.csv")
    sv = sv[(sv.絞り == "全部") & (sv.量 == nm)].set_index("N")
    r, lo, hi = [1.0], [0.0], [0.0]
    for lv in ("2-3", "4-8"):
        if lv not in sv.index:
            r.append(np.nan); lo.append(0); hi.append(0); continue
        b = float(sv.もとの率_permil[lv])
        r.append(float(sv.比[lv]))
        lo.append((float(sv.差_permil[lv]) - float(sv.lo95[lv])) / b)
        hi.append((float(sv.hi95[lv]) - float(sv.差_permil[lv])) / b)
    return r, [lo, hi]


xx = np.arange(3)
for off, nm, col in ((-0.18, "発話", BLUE), (0.18, "止め", ORANGE)):
    r, err = ratio(nm)
    ax[2].bar(xx + off, r, 0.36, color=col, label=("人の発話" if nm == "発話" else "止め"))
    ax[2].errorbar(xx + off, r, yerr=err, fmt="none", ecolor=INK2, elinewidth=1, capsize=3)
ax[2].axhline(1.0, color=GRAY, lw=1)
ax[2].set_ylim(0, 2.0)
ax[2].legend(frameon=False, fontsize=8)
ax[2].set_ylabel("N=1 を 1 とした比")
ax[2].set_xticks(xx, ["1", "2-3", "4-8"])
ax[2].set_title("(c) 呼び出し 1 回あたり(合計どうしの比、N=1 を 1)"); ax[2].set_xlabel("N")
fig.tight_layout(); fig.savefig(f"{FIG}/fig_parallel_budget.png"); plt.close(fig)
print("fig_parallel_budget.png", flush=True)

# ---- 図 3: 度合いごと
try:
    ds = pd.read_csv(f"{D}/parallel_dose.csv")
    rw = pd.read_csv(f"{D}/parallel_rework.csv")
except FileNotFoundError:
    print("度合いの図は入力待ち", flush=True)
    raise SystemExit
ds = ds[(ds.節 == "H") & (ds.n_1 >= 20) & (ds.n_0 >= 20)]
panels = [("止める率・度合い", "止める率(‰)"), ("はいだけ・度合い", "はいだけ(pt)"),
          ("返事が 60 秒以内・度合い", "60 秒以内(pt)")]
rwd = rw[rw.比べ.str.contains("度合い", na=False) & (rw.n_1 >= 20)]
fig, ax = plt.subplots(1, 4, figsize=(13.5, 3.2))
for i, (nm, ylab) in enumerate(panels):
    d = ds[ds.比べ == nm]
    if d.empty:
        continue
    xx = np.arange(len(d))
    ax[i].errorbar(xx, d.差, yerr=[d.差 - d.lo95, d.hi95 - d.差], fmt="o", color=BLUE, capsize=3)
    ax[i].axhline(0, color=GRAY, lw=1)
    ax[i].set_xticks(xx, [v.split(" 対")[0] for v in d.版])
    ax[i].set_title(f"({'abcd'[i]}) {nm.split('・')[0]}"); ax[i].set_ylabel(ylab); ax[i].set_xlabel("並行の数(対 0)")
if not rwd.empty:
    xx = np.arange(len(rwd))
    ax[3].errorbar(xx, rwd.差, yerr=[rwd.差 - rwd.lo95, rwd.hi95 - rwd.差], fmt="o", color=ORANGE, capsize=3)
    ax[3].axhline(0, color=GRAY, lw=1)
    ax[3].set_xticks(xx, [v.split(" 対")[0] for v in rwd.版])
    ax[3].set_title("(d) 書いた行の手戻り"); ax[3].set_ylabel("手戻り(‰)"); ax[3].set_xlabel("並行の数(対 0)")
fig.tight_layout(); fig.savefig(f"{FIG}/fig_parallel_dose.png"); plt.close(fig)
print("fig_parallel_dose.png", flush=True)

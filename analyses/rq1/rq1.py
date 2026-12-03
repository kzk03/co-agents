"""RQ1: やめさせたと直させたは行為によって分かれるか。前の期間の型(マス)で、後の期間のやめさせたが出尽くすか。

正解は veto_labels.parquet(後の行動で決めたラベル)。人の判定は使わない。
1. 行為の大分類ごとの、やめさせた / 確認してから通した/ 直させた の割合と、ユーザー単位ブートストラップの 95% 区間
2. やめさせた 対 直させた のロジスティック回帰(行為の大分類 + 頼まれたか + 権限モード、ユーザー単位のクラスタ頑健標準誤差)
3. マスの出尽くし: マス = 行為 × 条件(action_c)。ある月までに 2 人以上のやめさせたがあったマスを「型」とし、
   次の月のやめさせたのうち、既にある型に入る割合を月ごとに出す
出力: data/derived/rq1_*.csv、docs/figs/paper/rq1_*.png
実行: docker compose run --rm -T -e MPLCONFIGDIR=/tmp/mpl app python analyses/rq1/rq1.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

sys.path.insert(0, "lib")
from plotstyle import GROUP, HEAVY_GROUPS, INK2, LABEL_COLOR, group, plt  # noqa: E402

K = 3
B = 1000
SEED = 7
OUT = Path("docs/figs/paper")
OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(SEED)

d = pd.read_parquet("data/derived/veto_labels.parquet")
d = d[~d.is_entireio.fillna(False)].copy()
d["grp"] = d.act.map(group)
d["label"] = d[f"label_k{K}"]
d = d[d.label != "除外"]
LABS = ["やめさせた", "確認してから通した", "直させた"]

# ---- 1. 行為ごとの割合と、ユーザー単位ブートストラップ ----
users = d.user_id.unique()
by_user = {u: g for u, g in d.groupby("user_id")}


def shares(x):
    t = pd.crosstab(x.grp, x.label).reindex(columns=LABS).fillna(0)
    return t.div(t.sum(axis=1), axis=0)


point = shares(d)
boots = []
for _ in range(B):
    s = pd.concat([by_user[u] for u in rng.choice(users, len(users), replace=True)], ignore_index=True)
    boots.append(shares(s).reindex(index=point.index))
arr = np.stack([b.to_numpy() for b in boots])
lo = pd.DataFrame(np.nanpercentile(arr, 2.5, axis=0), index=point.index, columns=LABS)
hi = pd.DataFrame(np.nanpercentile(arr, 97.5, axis=0), index=point.index, columns=LABS)
n = d.groupby("grp").size()
nu = d.groupby("grp").user_id.nunique()
tab = pd.concat({"n": n, "users": nu}, axis=1)
for lab in LABS:
    tab[lab] = (point[lab] * 100).round(1)
    tab[f"{lab}_lo"] = (lo[lab] * 100).round(1)
    tab[f"{lab}_hi"] = (hi[lab] * 100).round(1)
tab = tab.sort_values("n", ascending=False)
tab.to_csv("data/derived/rq1_label_by_action.csv")
pd.set_option("display.width", 250)
print("== 行為ごとの割合(%、K=3、ユーザー単位ブートストラップ 95% 区間)")
print(tab.to_string())

# 図: 件数が 15 以上の大分類
show = tab[tab.n >= 15].sort_values("やめさせた")
fig, ax = plt.subplots(figsize=(7.5, 0.42 * len(show) + 1.2))
left = np.zeros(len(show))
for lab in LABS:
    ax.barh(show.index, show[lab], left=left, color=LABEL_COLOR[lab], label=lab, height=0.66,
            edgecolor="white", linewidth=1)
    left += show[lab].to_numpy()
for i, (g, r) in enumerate(show.iterrows()):
    ax.text(101, i, f"n={int(r.n)}", va="center", fontsize=9, color=INK2)
ax.set_xlim(0, 112)
ax.set_xlabel("止められた後の行動の割合(%)")
ax.set_title("止められた後に、その行為はどうなったか(窓 K=3)")
ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.45, -0.12 if len(show) > 8 else -0.2), frameon=False)
ax.grid(axis="y", visible=False)
fig.savefig(OUT / "rq1_label_by_action.png")
plt.close(fig)

# ---- 2. やめさせた 対 直させた の回帰 ----
r = d[d.label.isin(["やめさせた", "直させた"])].copy()
r["y"] = (r.label == "やめさせた").astype(int)
r["heavy"] = r.grp.isin(HEAVY_GROUPS).astype(int)
r["req"] = r.requested.astype("boolean").fillna(False).astype(int)
r["mode"] = r.perm_mode.fillna("記録なし").map(lambda m: m if m in ("default", "acceptEdits", "plan", "記録なし") else "auto系")
r["fb"] = r.has_fb.astype(int)
top = r.grp.value_counts()
r["g2"] = np.where(r.grp.map(top) >= 20, r.grp, "その他")
cl = pd.factorize(r.user_id)[0]
for f in ["y ~ heavy + fb + C(mode, Treatment('記録なし'))",
          "y ~ C(g2, Treatment('ファイル編集')) + fb + C(mode, Treatment('記録なし'))"]:
    m = smf.logit(f, r).fit(disp=0, cov_type="cluster", cov_kwds={"groups": cl})
    print("\n==", f, " n =", len(r))
    ci = np.exp(m.conf_int())
    print(pd.DataFrame({"OR": np.exp(m.params).round(2), "lo": ci[0].round(2), "hi": ci[1].round(2),
                        "p": m.pvalues.round(4)}).to_string())
# 頼まれたか(重い行為だけ。requested は重い行為にしか無い)
h = r[r.heavy == 1]
m = smf.logit("y ~ req + fb", h).fit(disp=0, cov_type="cluster", cov_kwds={"groups": pd.factorize(h.user_id)[0]})
print("\n== 重い行為だけ: y ~ 頼まれたか + 理由の文  n =", len(h))
ci = np.exp(m.conf_int())
print(pd.DataFrame({"OR": np.exp(m.params).round(2), "lo": ci[0].round(2), "hi": ci[1].round(2),
                    "p": m.pvalues.round(4)}).to_string())

# ---- 3. マスの出尽くし ----
res = d[d.label == "やめさせた"].copy()
res["cell"] = res.action_c.fillna(res.act)
res = res.sort_values("ts")
months = sorted(m for m in res.month.unique() if m != "NaT")
rows = []
for i, mth in enumerate(months[1:], 1):
    past = res[res.month < mth]
    cu = past.groupby("cell").user_id.nunique()
    types = set(cu[cu >= 2].index)
    cur = res[res.month == mth]
    rows.append(dict(month=mth, n_types=len(types), n_reserve=len(cur),
                     covered=round(100 * cur.cell.isin(types).mean(), 1) if len(cur) else np.nan,
                     new_cells=int((~cur.cell.isin(set(past.cell))).sum())))
sat = pd.DataFrame(rows)
sat.to_csv("data/derived/rq1_saturation.csv", index=False)
print("\n== マスの出尽くし(型 = それまでに 2 人以上のやめさせたがあったマス)")
print(sat.to_string(index=False))
# 前後で分けた場合
pre, post = res[res.month <= "2026-04"], res[res.month >= "2026-05"]
cu = pre.groupby("cell").user_id.nunique()
types = set(cu[cu >= 2].index)
print(f"\n前の期間(〜4 月)の型 {len(types)} 個で、後の期間(5 月〜)のやめさせた {len(post)} 件のうち "
      f"{100 * post.cell.isin(types).mean():.1f}% が型に入る(人数で重みをそろえると "
      f"{100 * post.groupby('user_id').apply(lambda g: g.cell.isin(types).mean()).mean():.1f}%)")

fig, ax = plt.subplots(figsize=(6.5, 3.4))
s = sat[sat.n_reserve >= 10]
ax.plot(s.month, s.covered, marker="o", color=LABEL_COLOR["やめさせた"])
for x, y, nn in zip(s.month, s.covered, s.n_reserve):
    ax.annotate(f"n={nn}", (x, y), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=8.5, color=INK2)
ax.set_ylim(0, 105)
ax.set_ylabel("既にある型に入るやめさせたの割合(%)")
ax.set_title("前の月までの型で、その月のやめさせたがどれだけ表せるか")
fig.savefig(OUT / "rq1_saturation.png")
plt.close(fig)
print("\n図:", OUT / "rq1_label_by_action.png", OUT / "rq1_saturation.png")

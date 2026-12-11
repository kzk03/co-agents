"""論文(thesis/main.tex)の図を作る。新しい推定はせず、data/derived にある集計を図の形に並べ直すだけ。

何をしたか(図ごと。どれも 8〜9pt の字で、仕上がりの幅 = 1 段 8.45cm / 2 段 17.6cm で描く):
  fig_monthly      : 月ごとの流れ(2026-02〜08)。自動系モードの割合(モードの記録がある呼び出しのうち。記録は 2026-04 から)、
                     重い行為が止められる率(‰、重い行為の呼び出しが分母)、重い行為の場面でエージェントが先に聞いた割合(%)。
                     3 つを縦に並べた小さな図(どれも 1 本の y 軸)。
  fig_persist      : 持ち越し。commit・push・merge ごとに、基準(後半に人が持つ割合)と「前半に持つ組が後半も持つ」割合(95% 区間)。
                     区間は組を単位の Clopper-Pearson(bootstrap は merge 27/27 で幅 0 に潰れるため。2026-12-07 に変更)。
  2026-12-07(3 回目の査読 D): fig_outcome (a) に 90% 区間(太線、同等の判定に使う)を足し、fig_posctrl の検出できる最小の差の帯を消した
                     (0 を中心の帯が同等の範囲に読めるため)。fig_posctrl の行名に人数を入れた。
  fig_familiar     : 慣れの曲線。人×リポジトリの中のセッション番号の区切りごとの、人が持つ割合(組の平均、209 組)。
                     始めと慣れた後の差と区間(familiarity.csv の 全部・計)を書き添える。
  fig_outcome      : 人のやり方と後の結果(論文の表 5 の 8 行)。(a) 差をもとの率に対する割合にした点と 95% 区間、
                     (b) 検出できる最小の差(もとの率に対する割合、25% の線)、(c) 25% の差を測るのに要る人数と今の人数。
  fig_posctrl      : すぐ後の 10 手の差の差。テスト失敗の直後 対 成功の直後(差があるはずの対)と、止めた後 対 似た場面を、
                     テスト・ビルドの失敗と同じファイルの書き直しで並べる。2026-12-08(MMM4): 止めの比べを、もとの数え方
                     (within_session_outcomes.csv)と、区分を決める 3 往復の後から数え直した版(stop_kind_overlap.csv の B、
                     白抜きの丸)の 2 行にした。
  fig_timeline     : 1 セッションのタイムライン(Agent ATO の時系列の見せ方にならった例)。横軸 = ツール呼び出しの順番、
                     行 = 操作の種類(読む・探す・書く・実行・git の重い行為)と人の出来事(指示・拒否・中断)。止めの前後 10 手を帯で示す。
                     事例は決まった条件で選ぶ(止めが 1 回だけで、それが重い行為を「直させた」もの、呼び出し 80〜100 回、
                     テスト・ビルド 5 回以上、commit と push が 1 回以上、の中で呼び出しの少ない順に最初のもの)。
                     セッション ID・リポジトリなど人の分かる情報は図に出さない(ログにだけ出す)。
  fig_hazard       : 2026-12-08(WWW4)。危なさの十分位ごとに (a) 次の 10 回に失敗か書き直しの実際の率と予測(中断の危険集合)、
                     (b) 千回あたりの中断・拒否(広い)の生の率、(c) 同じ人の中のオッズ比(十分位 1 に対して、人を単位の bootstrap
                     2000 回の 95% 区間。中断・拒否 広い・拒否 画面が出るはず)。新しい推定はせず oversight_hazard_calib.csv を並べるだけ。
使ったデータ:
  data/derived/slide_figures/monthly.json・persistence.json・familiarity_curve.json(analyses/viz/slide_figures.py)、
  data/derived/familiarity.csv、outcome_power.csv・required_n.csv(analyses/outcome/outcome_power.py・required_n.py)、
  within_session_outcomes.csv(analyses/outcome/within_session_outcomes.py)、within_session_posctrl.csv(within_session_posctrl.py)、
  stop_kind_overlap.csv(analyses/outcome/stop_kind_overlap.py)、oversight_hazard_calib.csv(analyses/hazard/oversight_hazard.py)、
  tool_calls_cond.parquet・veto_labels.parquet・turn_interrupts.parquet(タイムラインの 1 セッションだけ)。
出力: thesis/fig/<名前>.pdf(論文用)、data/derived/paper_figures/<名前>.png(見るための版)
再現: docker compose run --rm -T -e MPLCONFIGDIR=/tmp/mpl app python analyses/viz/paper_figures.py(乱数なし、1 分ほど)
"""
import json
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import plt  # noqa: E402  日本語フォントと基本の見た目

D = Path("data/derived")
OUT_PDF = Path("thesis/fig")
OUT_PNG = D / "paper_figures"
OUT_PDF.mkdir(parents=True, exist_ok=True)
OUT_PNG.mkdir(parents=True, exist_ok=True)

# 論文用: 白地・小さな字・細い線。青と橙は明るさも変えて、白黒でも分かるように形(塗り・白抜き)も変える。
DARK, MID, LIGHT = "#1b4f8c", "#5b8fd0", "#bcd3ee"   # 青の濃淡
ORG = "#d9731f"
INK, INK2, GRID = "#111111", "#444444", "#e4e4e4"
plt.rcParams.update({
    "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white", "savefig.bbox": None,
    "font.size": 8, "axes.titlesize": 8.5, "axes.labelsize": 8, "xtick.labelsize": 7.5, "ytick.labelsize": 7.5,
    "legend.fontsize": 7.5, "axes.edgecolor": "#888888", "axes.linewidth": 0.6, "grid.color": GRID, "grid.linewidth": 0.5,
    "xtick.major.width": 0.6, "ytick.major.width": 0.6, "xtick.major.size": 2.5, "ytick.major.size": 2.5,
    "lines.linewidth": 1.0, "lines.markersize": 3.5, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "text.color": INK, "pdf.fonttype": 42, "axes.titlepad": 3,
})
COL1, COL2 = 8.45 / 2.54, 17.6 / 2.54   # 1 段・2 段の幅(インチ)


def save(fig, name):
    fig.savefig(OUT_PDF / f"{name}.pdf")
    fig.savefig(OUT_PNG / f"{name}.png", dpi=300)
    plt.close(fig)
    print("wrote", OUT_PDF / f"{name}.pdf", OUT_PNG / f"{name}.png")


def load(name):
    return json.loads((D / "slide_figures" / name).read_text())


# ---------------- 1. 月ごとの流れ ----------------
m = pd.DataFrame(load("monthly.json"))
x = np.arange(len(m))
lab = [s[-2:].lstrip("0") + "月" for s in m.month]
fig, axes = plt.subplots(3, 1, figsize=(COL1, 3.0), sharex=True, layout="constrained")
spec = [("auto_share", "自動系モードの割合(%)", (0, 112), "モードの記録がある呼び出しのうち"),
        ("heavy_stop_pm", "重い行為の止め(‰)", (0, 13.5), "重い行為の呼び出し 1,000 回あたり"),
        ("ask_share", "エージェントが聞く割合(%)", (0, 8), "重い行為の場面のうち")]
for ax, (col, title, yl, note) in zip(axes, spec):
    ok = m[col].notna().to_numpy()
    ax.plot(x[ok], m[col][ok], color=DARK, marker="o", ms=3, lw=1)
    for xi, v in zip(x[ok][[0, -1]], m[col][ok].to_numpy()[[0, -1]]):
        ax.annotate(f"{v:.1f}", (xi, v), textcoords="offset points", xytext=(0, 4), ha="center", fontsize=7, color=INK2)
    ax.set_ylim(*yl)
    ax.set_title(title, loc="left")
    ax.text(0.04, 0.06, note, transform=ax.transAxes, ha="left", va="bottom", fontsize=6.5, color=INK2)
    ax.grid(axis="x", visible=False)
axes[0].text(0.5, 50, "記録なし", ha="center", va="center", fontsize=7, color=INK2)
axes[-1].set_xticks(x, lab)
axes[-1].set_xlabel("2026 年")
save(fig, "fig_monthly")

# ---------------- 2. 持ち越し ----------------
p = pd.DataFrame(load("persistence.json"))
# 区間: 組を単位の bootstrap は merge(27/27)で幅 0 に潰れるので、どの行為も組を単位の Clopper-Pearson の 95% 区間にそろえる
# (2026-12-07、3 回目の査読 D)。k = 前半に持つ組のうち後半も持つ組の数、n = 前半に持つ組の数。
from scipy.stats import beta as _beta  # noqa: E402
_k = (p.carry * p.first_half_keep).round().astype(int)
_n = p.first_half_keep.astype(int)
p["carry_lo"] = [0.0 if k == 0 else _beta.ppf(0.025, k, n - k + 1) for k, n in zip(_k, _n)]
p["carry_hi"] = [1.0 if k == n else _beta.ppf(0.975, k + 1, n - k) for k, n in zip(_k, _n)]
print("persist Clopper-Pearson", p[["act", "first_half_keep", "carry", "carry_lo", "carry_hi"]].round(3).to_string(index=False))
fig, ax = plt.subplots(figsize=(COL1, 1.55), layout="constrained")
y = np.arange(len(p))[::-1]
for yi, r in zip(y, p.itertuples()):
    ax.plot([r.base * 100, r.carry * 100], [yi, yi], color=LIGHT, lw=2.2, solid_capstyle="butt", zorder=1)
    ax.errorbar(r.carry * 100, yi, xerr=[[(r.carry - r.carry_lo) * 100], [(r.carry_hi - r.carry) * 100]], fmt="o", color=DARK,
                ecolor=DARK, elinewidth=0.9, ms=4.5, zorder=3)
    ax.plot(r.base * 100, yi, "o", mfc="white", mec=ORG, mew=1.1, ms=4.5, zorder=3)
    ax.text(105, yi, f"{r.first_half_keep} 組中 {round(r.carry * r.first_half_keep)}", va="center", fontsize=7, color=INK2)
r0 = p.iloc[0]
ax.annotate("基準", (r0.base * 100, y[0]), xytext=(0, 6), textcoords="offset points", ha="center",
            fontsize=7, color=ORG)
ax.annotate("前半に持つ組が後半も持つ", (r0.carry * 100, y[0]), xytext=(0, 6), textcoords="offset points", ha="center",
            fontsize=7, color=DARK)
ax.set_yticks(y, [f"{a}({n} 組)" for a, n in zip(p.act, p.pairs)])
ax.set_xlim(0, 125)
ax.set_xticks([0, 25, 50, 75, 100])
ax.set_ylim(-0.6, len(p) - 0.2)
ax.set_xlabel("後半に人が持つ割合(%)")
ax.grid(axis="y", visible=False)
ax.spines["left"].set_visible(False)
ax.tick_params(axis="y", length=0)
save(fig, "fig_persist")

# ---------------- 3. 慣れの曲線 ----------------
f = load("familiarity_curve.json")
b = pd.DataFrame(f["bins"])
fc = pd.read_csv(D / "familiarity.csv")
tot = fc[(fc.variant == "全部") & (fc.act == "計")].iloc[0]
fig, ax = plt.subplots(figsize=(COL1, 1.85), layout="constrained")
xb = np.arange(len(b))
ax.axvspan(-0.4, 2.4, color="#f0f0f0", lw=0, zorder=0)
ax.axvspan(4.6, len(b) - 0.6, color="#f0f0f0", lw=0, zorder=0)
ax.text(1, 31.2, "始め", ha="center", fontsize=7, color=INK2)
ax.text(6, 31.2, "慣れた後", ha="center", fontsize=7, color=INK2)
ax.plot(xb, b.owned, color=DARK, marker="o", ms=3.5, lw=1)
for xi, r in zip(xb, b.itertuples()):
    ax.text(xi, r.owned + 1.6, f"{r.owned:.0f}", ha="center", fontsize=6.8, color=INK2)
    ax.text(xi, 34.2, f"{r.pairs}", ha="center", fontsize=6.3, color=INK2)
# 始め・慣れた後の 2 点は論文の本文と同じ familiarity_curve.json の値、差の区間は familiarity.csv(全部・計)
ax.text(3.5, 63.2, f"始め {f['early']:.1f}% → 慣れた後 {f['late']:.1f}%、差 {tot['diff']:.1f} ポイント [{tot.lo:.1f}, {tot.hi:.1f}]",
        ha="center", va="top", fontsize=6.8, color=INK)
ax.set_xticks(xb, b.bin, fontsize=6.6)
ax.set_xlim(-0.6, len(b) - 0.4)
ax.set_ylim(30, 64)
ax.set_yticks([30, 40, 50, 60])
ax.set_xlabel("人×リポジトリの中のセッション番号")
ax.set_ylabel("人が持つ割合(%)")
ax.grid(axis="x", visible=False)
save(fig, "fig_familiar")

# ---------------- 4. 人のやり方と後の結果 ----------------
op = pd.read_csv(D / "outcome_power.csv")
rn = pd.read_csv(D / "required_n.csv")
SEL = [("止めて直させた 対 黙って通した", "次のテスト失敗", "直させた・中断して指示(1)/黙って通した(0)・次のセッションの最初のテスト・ビルドの失敗", "人×リポジトリの中"),
       ("止めて直させた 対 黙って通した", "短期の手戻り", "直させた・中断して指示(1)/黙って通した(0)・負債 debt_strict(agent_only の書き込み)", "人×リポジトリの中"),
       ("頼まれていない 対 頼まれた", "通った後の問題", "頼まれていない(1)/頼まれた(0)・requested_v2・問題(M1|M2|M3)・重い行為全体", "同じ人の中"),
       ("頼まれていない 対 頼まれた(厳しい判定)", "commit の手戻り", "頼まれていない(1)/頼まれた(0)・厳しい判定・commit の負債 M4", "同じ人の中"),
       ("確認画面で通した 対 自動モード", "通った後の問題", "確認画面で通した(1)/auto系(0)・問題(M1|M2|M3)", "両方のモードの人・素"),
       ("確認画面で通した 対 自動モード", "次のテスト失敗", "確認画面で通した(1)/auto系(0)(セッションの最頻モード)・次のセッションの最初のテスト・ビルドの失敗", "人×リポジトリの中"),
       ("merge を人が持つ 対 任せる", "短期の手戻り", "merge 人が持つ(1)/任せる(0)・負債 debt_strict(agent_only の書き込み)", "規模・期間・エージェント割合・言語の層"),
       ("merge を人が持つ 対 任せる", "次のテスト失敗", "merge 人が持つ(1)/任せる(0)・次のセッションの最初のテスト・ビルドの失敗", "編集数×ファイル数×テスト回数の層")]
rows = []
for name, sig, key, ver in SEL:
    a = op[(op["比べ"] == key) & (op["版"] == ver)]
    c = rn[(rn["比べ"] == key) & (rn["版"] == ver)]
    if len(a) != 1 or len(c) != 1:
        raise SystemExit(f"not found: {key} / {ver} ({len(a)}, {len(c)})")
    a, c = a.iloc[0], c.iloc[0]
    rows.append(dict(name=name, sig=sig, base=a["もとの率"], d=a["差"], lo=a["lo95"], hi=a["hi95"], lo9=a["lo90"], hi9=a["hi90"],
                     mde=a["MDE相対"], need=int(c["要る人数_25"]), now=int(c["人"])))
o = pd.DataFrame(rows)
for k in ["d", "lo", "hi", "lo9", "hi9"]:
    o[k + "_rel"] = 100 * o[k] / o.base
print(o.round(3).to_string(index=False))
fig, axes = plt.subplots(1, 3, figsize=(COL2, 2.55), sharey=True, layout="constrained",
                         gridspec_kw=dict(width_ratios=[1.35, 1, 1]))
y = np.arange(len(o))[::-1]
ylab = [f"{r.name}\n× {r.sig}" for r in o.itertuples()]
XL = (-150, 260)
ax = axes[0]
ax.axvspan(-25, 25, color="#eeeeee", lw=0, zorder=0)
ax.axvline(0, color=INK2, lw=0.7)
for yi, r in zip(y, o.itertuples()):
    lo, hi = max(r.lo_rel, XL[0]), min(r.hi_rel, XL[1])
    ax.plot([lo, hi], [yi, yi], color=DARK, lw=0.8)                           # 95% 区間(細い線)
    ax.plot([max(r.lo9_rel, XL[0]), min(r.hi9_rel, XL[1])], [yi, yi], color=DARK, lw=2.6, solid_capstyle="butt")  # 90% 区間(太い線、同等の判定に使う)
    ax.plot(r.d_rel, yi, "o", mfc="white", mec=DARK, mew=1.0, ms=3.8, zorder=3)
    for v, lim, mk in [(r.lo_rel, XL[0], "<"), (r.hi_rel, XL[1], ">")]:
        if (mk == "<" and v < lim) or (mk == ">" and v > lim):
            print("区間が軸の外:", r.name, r.sig)
            ax.plot(lim, yi, mk, color=DARK, ms=3.5)
ax.text(27, len(o) - 0.35, "±25%", ha="left", fontsize=6.8, color=INK2)
ax.set_xlim(*XL)
ax.set_ylim(-0.6, len(o) - 0.1)
ax.set_title("(a) 差と 90%(太)・95%(細)区間")
ax.set_xlabel("前者 − 後者(もとの率に対する %)")
ax.set_yticks(y, ylab, fontsize=7)
ax = axes[1]
ax.axvline(25, color=ORG, lw=0.9, ls="--")
ax.text(25, len(o) - 0.35, " 25%", color=ORG, fontsize=6.8, ha="left")
ax.hlines(y, 10, o.mde * 100, color=LIGHT, lw=1.8)
ax.plot(o.mde * 100, y, "o", color=DARK, ms=3.8)
for yi, v in zip(y, o.mde):
    ax.text(v * 100 * 1.12, yi, f"{v * 100:.0f}%", va="center", fontsize=6.8, color=INK2)
ax.set_xscale("log")
ax.set_xlim(10, 800)
ax.set_xticks([10, 25, 50, 100, 300], ["10", "25", "50", "100", "300"])
ax.minorticks_off()
ax.set_title("(b) 検出できる最小の差")
ax.set_xlabel("もとの率に対する %(対数)")
ax = axes[2]
for yi, r in zip(y, o.itertuples()):
    ax.plot([r.now, r.need], [yi, yi], color=LIGHT, lw=1.8, zorder=1)
    ax.plot(r.now, yi, "o", mfc="white", mec=ORG, mew=1.1, ms=4, zorder=2)
    ax.plot(r.need, yi, "o", color=DARK, ms=3.8, zorder=2)
    ax.text(r.need * 1.18, yi, f"{r.need:,}", va="center", fontsize=6.8, color=INK2)
ax.axvline(557, color=INK2, lw=0.7, ls=":")
ax.text(557 * 1.08, -0.55, "SWE-chat 全体 557 人", ha="left", va="bottom", fontsize=6.5, color=INK2)
ax.annotate("今", (o.now.iloc[0], y[0]), xytext=(-2, 5), textcoords="offset points", ha="right", fontsize=7, color=ORG)
ax.annotate("要る", (o.need.iloc[0], y[0]), xytext=(2, 5), textcoords="offset points", ha="left", fontsize=7, color=DARK)
ax.set_xscale("log")
ax.set_xlim(8, 4000)
ax.set_xticks([10, 100, 1000], ["10", "100", "1,000"])
ax.minorticks_off()
ax.set_title("(c) 25% の差に要る人数")
ax.set_xlabel("比べに入る人(対数)")
for ax in axes:
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", length=0)
save(fig, "fig_outcome")

# ---------------- 5. すぐ後の 10 手: 差があるはずの対 と 止め ----------------
pc = pd.read_csv(D / "within_session_posctrl.csv")
wo = pd.read_csv(D / "within_session_outcomes.csv")
# 2026-12-08(MMM4): 区分を決める 3 往復の後から後の 10 手を数え直した版(stop_kind_overlap.csv の B)を 3 行目に足す。
sk = pd.read_csv(D / "stop_kind_overlap.csv")
pick = {}
for y_name, key in [("テスト・ビルドの失敗", "テスト失敗(あり)"), ("同じファイルの書き直し", "手戻り(厳しい)")]:
    a = pc[(pc["対照"] == "(3) テスト失敗・厳しい") & (pc["版"] == "全部") & (pc["結果"] == key) & (pc["比べ"] == "そろえた差の差")]
    s = wo[(wo["版"] == "直させた or 中断して指示") & (wo["k"].astype(str) == "10") & (wo["結果"] == key) & (wo["比べ"] == "そろえた差の差")]
    b = sk[(sk["版"] == "B(区分の窓の後から)") & (sk["区分"] == "全体") & (sk["結果"] == key) & (sk["比べ"] == "そろえた差の差")]
    assert len(a) == 1 and len(s) == 1 and len(b) == 1, (key, len(a), len(s), len(b))
    pick[y_name] = (a.iloc[0], s.iloc[0], b.iloc[0])
    print(y_name, "対照", a.iloc[0][["場面_1", "場面_0", "人", "差", "lo", "hi", "MDE"]].to_dict(),
          "止め", s.iloc[0][["場面_止めた", "場面_対照", "人", "差", "lo", "hi", "MDE"]].to_dict(),
          "止め(数え直し)", b.iloc[0][["場面_止めた", "場面_対照", "人", "差", "lo", "hi", "MDE"]].to_dict())
fig, axes = plt.subplots(2, 1, figsize=(COL1, 3.0), sharex=True, layout="constrained")
for ax, (y_name, (a, s, b)) in zip(axes, pick.items()):
    # 検出できる最小の差の帯は、0 を中心にすると同等の範囲に読めるので描かない(3 回目の査読 D、2026-12-07)。区間だけを示す。
    ax.axvline(0, color=INK2, lw=0.7)
    ax.errorbar(a["差"], 2, xerr=[[a["差"] - a.lo], [a.hi - a["差"]]], fmt="s", color=ORG, ecolor=ORG, elinewidth=1, ms=4)
    ax.errorbar(s["差"], 1, xerr=[[s["差"] - s.lo], [s.hi - s["差"]]], fmt="o", color=DARK, ecolor=DARK, elinewidth=1, ms=4)
    ax.errorbar(b["差"], 0, xerr=[[b["差"] - b.lo], [b.hi - b["差"]]], fmt="o", color=DARK, ecolor=DARK, elinewidth=1, ms=4,
                mfc="white")
    for yy, r in [(2, a), (1, s), (0, b)]:
        ax.text(r.hi + 0.6, yy, f"{r['差']:+.1f} [{r.lo:+.1f}, {r.hi:+.1f}]", va="center", fontsize=6.8, color=INK2)
    ax.set_yticks([2, 1, 0], [f"テスト失敗の直後\n対 成功の直後({int(a['人'])} 人)",
                              f"止めた後 対 似た場面\nもとの数え方({int(s['人'])} 人)",
                              f"止めた後 対 似た場面\n3 往復の後から({int(b['人'])} 人)"], fontsize=7)
    ax.set_ylim(-0.6, 2.5)
    ax.set_title(f"後の 10 手の{y_name}", loc="left")
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", length=0)
axes[-1].set_xlim(-6, 36)
axes[-1].set_xlabel("差の差(ポイント、95% 区間)")
save(fig, "fig_posctrl")

# ---------------- 6. 1 セッションのタイムライン ----------------
con = duckdb.connect()
cand = con.sql("""
  with n as (select session_id, count(*) n, sum((action='test_build')::int) tb, sum((action='git_commit')::int) gc,
                    sum((action='git_push')::int) gp
             from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1),
       v as (select session_id, count(*) nv, sum((label_k3='直させた' and is_heavy)::int) hfix
             from 'data/derived/veto_labels.parquet' where not is_entireio group by 1)
  select * from n join v using (session_id)
  where nv = 1 and hfix = 1 and n between 80 and 100 and tb >= 5 and gc >= 1 and gp >= 1
  order by n, session_id limit 1""").df()
sid = cand.session_id.iloc[0]
print("タイムラインの事例(ログにだけ出す):", sid, cand.iloc[0].to_dict())
t = con.sql(f"""select turn_number, prompt_t, action, outcome from 'data/derived/tool_calls_cond.parquet'
                where session_id = '{sid}' and action not in ('plan_approval', 'question') order by turn_number""").df()
stop_t = con.sql(f"select t from 'data/derived/veto_labels.parquet' where session_id = '{sid}'").df().t.tolist()
intr = con.sql(f"select t_prev from 'data/derived/turn_interrupts.parquet' where session_id = '{sid}'").df()
t["i"] = np.arange(1, len(t) + 1)
ROW = {"read": "読む", "read_only": "探す・調べる", "git_read": "探す・調べる", "network": "探す・調べる", "web": "探す・調べる",
       "file_edit": "書く", "file_ops": "書く"}
HEAVY = {"git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "git_merge", "deploy", "publish", "delete"}
t["row"] = [("git の重い行為" if a in HEAVY else ROW.get(a, "実行")) for a in t.action]
rows_order = ["人の出来事", "git の重い行為", "実行", "書く", "探す・調べる", "読む"]
yrow = {r: k for k, r in enumerate(rows_order[::-1])}
q = int(t.loc[t.turn_number.isin(stop_t), "i"].iloc[0])
fig, ax = plt.subplots(figsize=(COL1, 2.1), layout="constrained")   # 2026-12-07: 紙面を減らすため 1 段幅に
ax.axvspan(q - 10 - 0.5, q - 0.5, color="#eeeeee", lw=0, zorder=0)
ax.axvspan(q + 0.5, q + 10 + 0.5, color=LIGHT, alpha=0.5, lw=0, zorder=0)
ax.text(q - 0.9, yrow["人の出来事"] + 0.62, "止めの前の 10 手", ha="right", fontsize=6.8, color=INK2)
ax.text(q + 0.9, yrow["人の出来事"] + 0.62, "止めの後の 10 手", ha="left", fontsize=6.8, color=DARK)
for r in rows_order[1:]:
    s = t[t.row == r]
    ok = s.outcome == "ok"
    if r == "実行":
        tb = s.action == "test_build"
        ax.plot(s.i[ok & ~tb], [yrow[r]] * int((ok & ~tb).sum()), "|", color=MID, ms=7, mew=1.1)
        ax.plot(s.i[ok & tb], [yrow[r]] * int((ok & tb).sum()), "D", color=DARK, ms=3.2)
    elif r == "git の重い行為":
        for a, mk in [("git_commit", "o"), ("git_push", "^")]:
            ss = s[(s.action == a) & ok]
            ax.plot(ss.i, [yrow[r]] * len(ss), mk, color=DARK, ms=4)
        oth = s[~s.action.isin(["git_commit", "git_push"]) & ok]
        ax.plot(oth.i, [yrow[r]] * len(oth), "s", color=DARK, ms=3.5)
    else:
        ax.plot(s.i[ok], [yrow[r]] * int(ok.sum()), "|", color=MID, ms=7, mew=1.1)
    bad = s[~ok]
    ax.plot(bad.i, [yrow[r]] * len(bad), "x", color=ORG, ms=5, mew=1.3)
# 人の出来事: 指示(人の発話の後の最初の呼び出しの直前)、拒否、中断
pr = t[t.prompt_t.ne(t.prompt_t.shift())].i.to_numpy()
yh = yrow["人の出来事"]
ax.plot(pr - 0.2, [yh] * len(pr), "v", mfc="white", mec=INK2, mew=0.9, ms=4.2)
ax.plot([q], [yh], "x", color=ORG, ms=5.5, mew=1.5)
for tp in intr.t_prev.dropna():
    j = t.loc[t.turn_number <= tp, "i"]
    if len(j):
        ax.plot([j.iloc[-1] + 0.5], [yh], "*", color=ORG, ms=5.5)
# 凡例の代わりに、行のそばに直接書く
gr = yrow["git の重い行為"]
ax.annotate("commit を拒否(直させた)", (q, gr), xytext=(-6, 0), textcoords="offset points", fontsize=6.8, color=ORG,
            va="center", ha="right")
ax.annotate("人の指示", (pr[0] - 0.5, yh), xytext=(0, 6), textcoords="offset points", fontsize=6.8, color=INK2, ha="left")
cm = t[(t.action == "git_commit") & (t.outcome == "ok")].i
ps = t[(t.action == "git_push") & (t.outcome == "ok")].i
ax.annotate("commit", (cm.iloc[0], gr), xytext=(-2, 5), textcoords="offset points", fontsize=6.5, ha="right", color=DARK)
ax.annotate("push", (ps.iloc[0], gr), xytext=(2, 5), textcoords="offset points", fontsize=6.5, ha="left", color=DARK)
tbi = t[(t.action == "test_build") & (t.i > q + 10)].i
ax.annotate("テスト・ビルド", (tbi.iloc[0], yrow["実行"]), xytext=(4, 4), textcoords="offset points", fontsize=6.5, color=DARK)
ax.set_yticks([yrow[r] for r in rows_order], rows_order, fontsize=7.5)
ax.set_ylim(-0.6, len(rows_order) + 0.05)
ax.set_xlim(0, len(t) + 1)
ax.set_xlabel("ツール呼び出しの順番")
ax.grid(axis="y", visible=False)
ax.tick_params(axis="y", length=0)
for sp in ["left"]:
    ax.spines[sp].set_visible(False)
print(f"タイムライン: 呼び出し {len(t)}、止め {q} 手目、人の指示 {len(pr)} 回、中断 {len(intr)}")
save(fig, "fig_timeline")

# ---------------- 8. 人の介入と危なさ(WWW4) ----------------
# oversight_hazard_calib.csv(analyses/hazard/oversight_hazard.py)を並べ直すだけ。十分位は危険集合ごとに切ってある。
hz = pd.read_csv(D / "oversight_hazard_calib.csv")
HZS = [("中断", "中断", DARK, "o", DARK), ("拒否(広い)", "拒否(広い)", ORG, "s", "white"),
       ("拒否(画面が出るはず)", "拒否(画面が出るはず)", MID, "^", "white")]
fig = plt.figure(figsize=(COL1, 3.15), layout="constrained")
gs = fig.add_gridspec(2, 2, height_ratios=[1, 1.15])
axa, axb, axc = fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[0, 1]), fig.add_subplot(gs[1, :])
dx = np.arange(1, 11)
c0 = hz[hz.モデル == "中断"].sort_values("十分位")
axa.plot(dx, c0.実際の失敗か書き直し * 100, "-o", color=DARK, ms=3, label="実際")
axa.plot(dx, c0.危なさ_平均 * 100, "o", mfc="white", mec=ORG, mew=0.9, ms=3.5, label="予測")
axa.set_ylim(0, 85)
axa.set_title("(a) 失敗か書き直し(%)", loc="left", fontsize=7.5)
axa.legend(loc="upper left", frameon=False, handlelength=1.2, borderaxespad=0.2)
for key, lab_, col, mk, mfc in HZS[:2]:
    r = hz[hz.モデル == key].sort_values("十分位")
    axb.plot(dx, r.介入率_千あたり, "-" + mk, color=col, mfc=mfc, mec=col, mew=0.9, ms=3, label=lab_)
axb.set_ylim(0, 5.2)
axb.set_title("(b) 介入(千回あたり)", loc="left", fontsize=7.5)
axb.legend(loc="upper left", frameon=False, handlelength=1.4, borderaxespad=0.2)
for ax in (axa, axb):
    ax.set_xticks([1, 5, 10])
    ax.set_xlabel("危なさの十分位")
    ax.grid(axis="x", visible=False)
for k, (key, lab_, col, mk, mfc) in enumerate(HZS):
    r = hz[hz.モデル == key].sort_values("十分位")
    xo = dx + (k - 1) * 0.22
    ok = r.lo.notna().to_numpy()
    axc.errorbar(xo[ok], r.人の中のOR[ok], yerr=[r.人の中のOR[ok] - r.lo[ok], r.hi[ok] - r.人の中のOR[ok]], fmt=mk, color=col,
                 mfc=mfc, mec=col, mew=0.9, ms=3.5, elinewidth=0.8, capsize=0, label=lab_)
    axc.plot(xo[0], 1.0, mk, color=col, mfc=mfc, mec=col, mew=0.9, ms=3.5)
axc.axhline(1.0, color=INK2, lw=0.6, zorder=0)
axc.set_yscale("log")
axc.set_yticks([0.25, 0.5, 1, 2, 4, 8], ["0.25", "0.5", "1", "2", "4", "8"])
axc.minorticks_off()
axc.set_ylim(0.2, 22)
axc.set_xticks(dx)
axc.set_xlabel("危なさの十分位(1 が最も低い)")
axc.set_title("(c) 同じ人の中のオッズ比(十分位 1 に対して、95% 区間)", loc="left", fontsize=7.5)
axc.legend(loc="upper left", frameon=False, ncol=3, handlelength=1.0, columnspacing=0.8, borderaxespad=0.2, fontsize=7)
axc.grid(axis="x", visible=False)
save(fig, "fig_hazard")

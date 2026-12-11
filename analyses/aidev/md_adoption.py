"""エージェント用 md(CLAUDE.md・AGENTS.md など)の普及率を、star 数と開発者数で見る図と表。

なぜ
  SWE-chat(star 0 が 55% の個人の作業場)と AIDev(star 100 以上の公開リポジトリ)で、
  エージェント用の定義ファイルをどれだけ持っているかが違う。どちらに寄るのかを star・人数の軸で見る。

何をしたか
  SWE-chat: data/swe-chat/repositories.parquet の repo_github_metadata から star、
    num_contributors_in_dataset から人数。md の有無は data/derived/def_additions.parquet にそのリポジトリの
    定義ファイルが 1 つでも出てくるか(CLAUDE.md・AGENTS.md・GEMINI.md・copilot-instructions.md・Cursor)。
  AIDev: analyses/aidev/repo_md.py が GitHub の木から取った data/derived/aidev_repo_md.csv。
    人数は pull_request.parquet の、そのリポジトリに PR を出した人の数(distinct user)。
    「無作為」= PR のあるリポジトリから引いた分、「変更要求 5 件以上」= 作成者以外から本文つきの変更要求を
    5 件以上受けたリポジトリ(選ばれた群なので、全体の推定には使わない)。

出力
  docs/figs/paper/fig_md_adoption.png   (a) star 別 (b) 開発者数 別 (c) 種類の内訳
  data/derived/md_adoption.csv          図のもとの表

実行
  docker compose run --rm -T -e MPLCONFIGDIR=/tmp/mpl app python analyses/aidev/md_adoption.py
  前提: analyses/aidev/repo_md.py(data/derived/aidev_repo_md.csv)
"""
import json
import os
import sys

import duckdb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import AQUA, BLUE, GRAY, INK2, ORANGE  # noqa: E402

FIG = "docs/figs/paper"
os.makedirs(FIG, exist_ok=True)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
KINDS = ["CLAUDE.md", "AGENTS.md", "GEMINI.md", "copilot-instructions.md", "Cursor", "そのほか"]
SB = [-1, 0, 9, 99, 299, 999, 4999, 10 ** 9]
SL = ["0", "1-9", "10-99", "100-299", "300-999", "1000-4999", "5000+"]

# ---- SWE-chat ----
s = con.sql("""select repo_id, repo_github_metadata m, num_contributors_in_dataset nc
               from 'data/swe-chat/repositories.parquet'""").df()
s["star"] = s.m.map(lambda x: (json.loads(x) or {}).get("stargazers_count") if isinstance(x, str) else None)
add = con.sql("select distinct repo_id, file from 'data/derived/def_additions.parquet'").df()


def kind_of(path):
    p = path.lower()
    b = p.split("/")[-1]
    root = "/" not in p
    if b == "claude.md":
        return "CLAUDE.md" if root else "そのほか"
    if b == "agents.md":
        return "AGENTS.md" if root else "そのほか"
    if b == "gemini.md":
        return "GEMINI.md" if root else "そのほか"
    if b == "copilot-instructions.md":
        return "copilot-instructions.md"
    if b == ".cursorrules" or p.startswith(".cursor/rules"):
        return "Cursor"
    return None


add["k"] = add.file.map(kind_of)
add = add[add.k.notna()]
for k in KINDS:
    s[k] = s.repo_id.isin(set(add[add.k == k].repo_id)).astype(int)
s["どれか"] = s[KINDS].max(axis=1)
s["群"] = "SWE-chat"
s["人数"] = s.nc.fillna(1)

# ---- AIDev ----
a = pd.read_csv("data/derived/aidev_repo_md.csv")
npeople = con.sql("""select repo_id, count(distinct user) n from 'data/aidev/pull_request.parquet' group by 1""").df()
a = a.merge(npeople, on="repo_id", how="left")
a["人数"] = a.n.fillna(1)
a["群"] = a.群.map({"無作為": "AIDev 無作為", "変更要求 5 件以上": "AIDev レビュー多"})

d = pd.concat([s[["群", "star", "人数", "どれか"] + KINDS], a[["群", "star", "人数", "どれか"] + KINDS]], ignore_index=True)
d["sb"] = pd.cut(d.star, SB, labels=SL)
d["pb"] = pd.cut(d.人数, [-1, 1, 2, 5, 10 ** 9], labels=["1 人", "2 人", "3-5 人", "6 人以上"])
d.to_csv("data/derived/md_adoption.csv", index=False)

GRP = ["SWE-chat", "AIDev 無作為", "AIDev レビュー多"]
COL = {"SWE-chat": BLUE, "AIDev 無作為": ORANGE, "AIDev レビュー多": AQUA}


def rate(g, by):
    t = g.groupby(by, observed=True).どれか.agg(["size", "mean"])
    t = t[t["size"] >= 10]           # 10 本未満の区分は出さない
    return t


fig, ax = plt.subplots(1, 3, figsize=(13.5, 3.6))

for gi, grp in enumerate(GRP):
    t = rate(d[d.群 == grp], "sb")
    if t.empty:
        continue
    x = [SL.index(i) for i in t.index]
    ax[0].plot(x, t["mean"] * 100, "o-", color=COL[grp], lw=2, label=grp)
    dy = (8, -14, 8)[gi]          # 群ごとにラベルをずらして重なりを避ける
    for xi, (n, m) in zip(x, t[["size", "mean"]].to_numpy()):
        ax[0].annotate(f"{int(n)}", (xi, m * 100), textcoords="offset points", xytext=(0, dy),
                       ha="center", fontsize=7.5, color=COL[grp])
ax[0].set_xticks(range(len(SL)), SL, rotation=30)
ax[0].set_ylim(0, 118); ax[0].axhline(50, color=GRAY, ls=":", lw=1)
ax[0].set_title("(a) star 別の md 普及率")
ax[0].set_xlabel("star"); ax[0].set_ylabel("md を持つ割合 (%)")
ax[0].legend(frameon=False, fontsize=8, loc="lower left")

PL = ["1 人", "2 人", "3-5 人", "6 人以上"]
w = 0.26
for i, grp in enumerate(GRP):
    t = rate(d[d.群 == grp], "pb")
    xs = [PL.index(k) + (i - 1) * w for k in t.index]
    ax[1].bar(xs, t["mean"] * 100, w, color=COL[grp], label=grp)
    for xi, (n, m) in zip(xs, t[["size", "mean"]].to_numpy()):
        ax[1].annotate(f"{int(n)}", (xi, m * 100), textcoords="offset points", xytext=(0, 3),
                       ha="center", fontsize=7.5, color=INK2)
ax[1].set_xticks(range(len(PL)), PL)
ax[1].set_ylim(0, 128)
ax[1].set_title("(b) 開発者数 別の md 普及率")
ax[1].set_xlabel("そのリポジトリの開発者数"); ax[1].set_ylabel("md を持つ割合 (%)")
ax[1].legend(frameon=False, fontsize=8, loc="upper left", ncol=3, columnspacing=0.8, handlelength=1.2)

K2 = ["CLAUDE.md", "AGENTS.md", "copilot-instructions.md", "GEMINI.md", "Cursor", "そのほか"]
for i, grp in enumerate(GRP):
    g = d[d.群 == grp]
    vals = [g[k].mean() * 100 for k in K2]
    ax[2].bar(np.arange(len(K2)) + (i - 1) * w, vals, w, color=COL[grp], label=grp)
ax[2].set_xticks(range(len(K2)), ["CLAUDE", "AGENTS", "copilot", "GEMINI", "Cursor", "根以外"], rotation=20)
ax[2].set_title("(c) 種類ごとの割合")
ax[2].set_ylabel("持つ割合 (%)")
ax[2].legend(frameon=False, fontsize=8.5, loc="upper right")

fig.tight_layout()
fig.savefig(f"{FIG}/fig_md_adoption.png")
plt.close(fig)
print("docs/figs/paper/fig_md_adoption.png", flush=True)
for grp in GRP:
    g = d[d.群 == grp]
    print(f"  {grp}: {len(g)} 本・md {g.どれか.sum()} ({g.どれか.mean() * 100:.1f}%)", flush=True)

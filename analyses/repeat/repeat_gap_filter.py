"""LL1: 繰り返しのうち「同じ作業の続き」を減らした確かめ。
repeat_veto.py と同じ比べ方(前に同じ行為を止めた ÷ 前に別の行為だけ止めた)で、後のセッションを
  (a) 全部
  (b) その行為を最初に止めた日から 7 日以上たったセッションだけ
  (c) (b) かつ、最初に止めたのと別のリポジトリのセッションだけ
に絞って止める率を出す。行為の大分類と、実行はプログラム名の 2 つの単位で。
比べる相手(別の行為だけ止めた)は、同じく最初に何かを止めた日から 7 日以上たったセッションに絞る。
出力: data/derived/repeat_gap_filter.csv
実行: docker compose run --rm -T app python analyses/repeat/repeat_gap_filter.py
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from fine_keys import cmd_key  # noqa: E402
from plotstyle import group  # noqa: E402

c = duckdb.sql("""select user_id, repo_id, session_id, timestamp ts, action, outcome, command from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and action not in ('plan_approval','question') and timestamp is not null""").df()
c["grp"] = c.action.map(group)
c["fine"] = np.where(c.action.isin(["run", "bash_other", "test_build", "network"]), c.grp + ":" + c.command.map(cmd_key), c.grp)
c["veto"] = c.outcome.isin(["rejected", "interrupted"]).astype(int)
st = c.groupby("session_id").ts.min()
out = []
for unit in ["grp", "fine"]:
    sg = c.groupby(["user_id", "repo_id", "session_id", unit]).agg(n=("veto", "size"), v=("veto", "sum")).reset_index().rename(columns={unit: "k"})
    sg["start"] = sg.session_id.map(st)
    rows = []
    for u, g in sg.groupby("user_id"):
        first_k = {}   # k -> (最初に止めた時刻, リポジトリ)
        first_any = None
        for s, cur in g.sort_values("start").groupby("session_id", sort=False):
            t0, repo = cur.start.iloc[0], cur.repo_id.iloc[0]
            for r in cur.itertuples():
                if r.k in first_k:
                    ft, frepo = first_k[r.k]
                    rows.append((u, "same", (t0 - ft).days, repo != frepo, r.n, r.v))
                elif first_any is not None:
                    ft, frepo = first_any
                    rows.append((u, "other", (t0 - ft).days, repo != frepo, r.n, r.v))
            for r in cur[cur.v > 0].itertuples():
                first_k.setdefault(r.k, (t0, repo))
                if first_any is None:
                    first_any = (t0, repo)
    d = pd.DataFrame(rows, columns=["user_id", "state", "days", "other_repo", "n", "v"])
    for name, mask in [("全部", d.days >= 0), ("7 日以上たってから", d.days >= 7), ("7 日以上 かつ 別のリポジトリ", (d.days >= 7) & d.other_repo)]:
        x = d[mask]
        t = x.groupby("state").agg(n=("n", "sum"), v=("v", "sum"), 人=("user_id", "nunique"))
        rate = 1000 * t.v / t.n
        rng = np.random.default_rng(15)
        us = x.user_id.unique()
        ix = {k: g for k, g in x.groupby("user_id")}
        bs = []
        for _ in range(300):
            b = pd.concat([ix[k] for k in rng.choice(us, len(us))]).groupby("state")[["n", "v"]].sum()
            if {"same", "other"} <= set(b.index):
                bs.append((b.v["same"] / b.n["same"]) / (b.v["other"] / b.n["other"]))
        out.append(dict(単位="行為の大分類" if unit == "grp" else "プログラム名まで", 絞り方=name,
                        同じもの_pm=round(rate.get("same", np.nan), 2), 別のものだけ_pm=round(rate.get("other", np.nan), 2),
                        倍率=round(rate.get("same", np.nan) / rate.get("other", np.nan), 2),
                        下限=round(np.nanpercentile(bs, 2.5), 2) if bs else np.nan, 上限=round(np.nanpercentile(bs, 97.5), 2) if bs else np.nan,
                        同じものの人=int(t.人.get("same", 0))))
res = pd.DataFrame(out)
res.to_csv("data/derived/repeat_gap_filter.csv", index=False)
pd.set_option("display.width", 220)
print(res.to_string(index=False))

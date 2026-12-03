"""DD1: 細かい対象での繰り返し(repeat_fine.py)の確かめ。
(a) 層 = (行為の大分類, モデル) で間接標準化した倍率(同じ key ÷ 同じ大分類の別の key だけ)
(b) 止めた件数の多い上位 5 人を除いた倍率
出力: data/derived/repeat_fine_check.csv
実行: docker compose run --rm -T app python analyses/repeat/repeat_fine_check.py
"""
import contextlib
import io
import runpy

import duckdb
import numpy as np
import pandas as pd

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ns = runpy.run_path("analyses/repeat/repeat_fine.py", run_name="fine")
c = ns["c"]
sm = duckdb.sql("""select session_id, mode() within group (order by model) model from 'data/swe-chat/conversations.parquet'
                   where agent = 'Claude Code' and turn_type = 'assistant_response' and model is not null group by 1""").df().set_index("session_id").model
sg = c.groupby(["user_id", "session_id", "grp", "key"]).agg(n=("veto", "size"), v=("veto", "sum")).reset_index()
sg["start"] = sg.session_id.map(c.groupby("session_id").ts.min())
sg["model"] = sg.session_id.map(sm).fillna("不明")
rows = []
for u, g in sg.groupby("user_id"):
    seen = {}
    for s, cur in g.sort_values("start").groupby("session_id", sort=False):
        for r in cur.itertuples():
            ks = seen.get(r.grp, set())
            st = "same" if r.key in ks else "other" if ks else "none"
            rows.append((u, r.grp, r.model, st, r.n, r.v))
        for gg, kk in cur[cur.v > 0][["grp", "key"]].itertuples(index=False):
            seen.setdefault(gg, set()).add(kk)
d = pd.DataFrame(rows, columns=["user_id", "grp", "model", "state", "n", "v"])
d = d[d.state != "none"]


def ratio(x, strata):
    ref = x[x.state == "other"].groupby(strata)[["v", "n"]].sum()
    rate = (ref.v / ref.n).rename("rate")
    s = x[x.state == "same"].join(rate, on=strata).dropna(subset=["rate"])
    e = (s.n * s.rate).sum()
    return s.v.sum() / e if e > 0 else np.nan


rng = np.random.default_rng(12)
top5 = c[c.veto == 1].user_id.value_counts().head(5).index
out = []
for g in ["実行", "テスト・ビルド", "ファイル編集", "ネットワーク・Web"]:
    x = d[d.grp == g]
    us = x.user_id.unique()
    ix = {k: gg for k, gg in x.groupby("user_id")}
    for strata, name in [(["grp"], "大分類だけ"), (["grp", "model"], "大分類 × モデル")]:
        r0 = ratio(x, strata)
        bs = [ratio(pd.concat([ix[k] for k in rng.choice(us, len(us))]), strata) for _ in range(300)]
        out.append(dict(行為=g, そろえるもの=name, 倍率=round(r0, 2), 下限=round(np.nanpercentile(bs, 2.5), 2), 上限=round(np.nanpercentile(bs, 97.5), 2)))
    out.append(dict(行為=g, そろえるもの="上位 5 人を除く", 倍率=round(ratio(x[~x.user_id.isin(top5)], ["grp"]), 2), 下限=np.nan, 上限=np.nan))
res = pd.DataFrame(out)
res.to_csv("data/derived/repeat_fine_check.csv", index=False)
pd.set_option("display.width", 200)
print(res.to_string(index=False))

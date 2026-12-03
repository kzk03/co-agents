"""II2: 中断の繰り返し(repeat_interrupts.py)を、モデルをそろえた倍率と、中断の多い上位 5 人を除いた場合で確かめる。
倍率 = 前に同じ key の後で中断した人 ÷ 別の key の後でだけ中断した人 の、key の後に中断があった割合(層 = モデル、間接標準化)。
出力: data/derived/repeat_interrupts_check.csv
実行: docker compose run --rm -T app python analyses/repeat/repeat_interrupts_check.py
"""
import contextlib
import io
import runpy

import duckdb
import numpy as np
import pandas as pd

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ns = runpy.run_path("analyses/repeat/repeat_interrupts.py", run_name="ri")
d, sk = ns["d"], ns["sk"]
sm = duckdb.sql("""select session_id, mode() within group (order by model) model from 'data/swe-chat/conversations.parquet'
                   where agent = 'Claude Code' and turn_type = 'assistant_response' and model is not null group by 1""").df().set_index("session_id").model
# d に session を付け直す(repeat_interrupts.py の順番と同じに並べて作り直す)
rows = []
for u, g in sk.groupby("user_id"):
    seen, anyb = set(), False
    for s, cur in g.sort_values("start").groupby("session_id", sort=False):
        for r in cur.itertuples():
            st = "same" if r.key in seen else "other" if anyb else "none"
            rows.append((u, s, r.key, st, int(r.intr)))
        ks = set(cur[cur.intr].key)
        seen |= ks
        anyb = anyb or bool(ks)
x = pd.DataFrame(rows, columns=["user_id", "session_id", "key", "state", "y"])
x["model"] = x.session_id.map(sm).fillna("不明")
x = x[x.state != "none"]


def ratio(z, strata):
    ref = z[z.state == "other"].groupby(strata).y.mean().rename("rate")
    s = z[z.state == "same"].join(ref, on=strata).dropna(subset=["rate"])
    return s.y.sum() / s.rate.sum() if s.rate.sum() > 0 else np.nan


x["all"] = 1
rng = np.random.default_rng(13)
us = x.user_id.unique()
ix = {k: g for k, g in x.groupby("user_id")}
out = []
for strata, name in [(["all"], "そろえない"), (["model"], "モデルをそろえる")]:
    r0 = ratio(x, strata)
    bs = [ratio(pd.concat([ix[k] for k in rng.choice(us, len(us))]), strata) for _ in range(300)]
    out.append(dict(そろえるもの=name, 倍率=round(r0, 2), 下限=round(np.nanpercentile(bs, 2.5), 2), 上限=round(np.nanpercentile(bs, 97.5), 2)))
top5 = x[x.y == 1].user_id.value_counts().head(5).index
out.append(dict(そろえるもの="上位 5 人を除く", 倍率=round(ratio(x[~x.user_id.isin(top5)], ["model"]), 2), 下限=np.nan, 上限=np.nan))
res = pd.DataFrame(out)
res.to_csv("data/derived/repeat_interrupts_check.csv", index=False)
print(res.to_string(index=False))

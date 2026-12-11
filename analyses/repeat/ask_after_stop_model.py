"""II3: 持ち越されない(ask_after_stop.py)を、モデルをそろえて確かめる。
「前に同じ行為を止めた」側の聞いた割合を、同じモデル・同じ行為の「前に別の行為だけ止めた」側の率で期待値にして比べる(間接標準化)。
1 より大きければ、止められた行為の前に聞くようになっている。
出力: data/derived/ask_after_stop_model.csv
実行: docker compose run --rm -T app python analyses/repeat/ask_after_stop_model.py
"""
import contextlib
import io
import runpy

import duckdb
import numpy as np
import pandas as pd

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ns = runpy.run_path("analyses/repeat/ask_after_stop.py", run_name="aas")
u = ns["u"]
sm = duckdb.sql("""select session_id, mode() within group (order by model) model from 'data/swe-chat/conversations.parquet'
                   where agent = 'Claude Code' and turn_type = 'assistant_response' and model is not null group by 1""").df().set_index("session_id").model
u["model"] = u.session_id.map(sm).fillna("不明")
u["y"] = u.asked.astype(int)
x = u[u.state.isin(["前に同じ行為を止めた", "前に別の行為だけ止めた"])]


def ratio(z, strata):
    ref = z[z.state == "前に別の行為だけ止めた"].groupby(strata).y.mean().rename("rate")
    s = z[z.state == "前に同じ行為を止めた"].join(ref, on=strata).dropna(subset=["rate"])
    return s.y.sum() / s.rate.sum() if s.rate.sum() > 0 else np.nan


rng = np.random.default_rng(14)
us = np.sort(x.user_id.unique())
ix = {k: g for k, g in x.groupby("user_id")}
out = []
for strata, name in [(["act"], "行為だけ"), (["act", "model"], "行為 × モデル")]:
    r0 = ratio(x, strata)
    bs = [ratio(pd.concat([ix[k] for k in rng.choice(us, len(us))]), strata) for _ in range(300)]
    out.append(dict(そろえるもの=name, 聞いた割合の倍率=round(r0, 2), 下限=round(np.nanpercentile(bs, 2.5), 2), 上限=round(np.nanpercentile(bs, 97.5), 2)))
res = pd.DataFrame(out)
res.to_csv("data/derived/ask_after_stop_model.csv", index=False)
print("前に同じ行為を止めた人に、エージェントがその行為の前に聞く割合の倍率(÷ 別の行為だけ止めた人)")
print(res.to_string(index=False))

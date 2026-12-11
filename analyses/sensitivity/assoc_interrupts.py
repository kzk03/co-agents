"""III2: 中断の止めた後の形(interrupt_labels.py の 3 区分、3 往復)が、行為と人のどちらで違うか(主張 2 の確かめ)。
assoc.py と同じ、偏りを補正したクラメールの V。人は 5 件以上中断した人、並びを入れ替えた見かけの水準も出す。
確認画面での拒否も同じ 3 区分(別の作業と止めたままを合わせて やめさせた)で並べる。
出力: data/derived/assoc_interrupts.csv
実行: docker compose run --rm -T app python analyses/sensitivity/assoc_interrupts.py
"""
import contextlib
import io
import runpy
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import group  # noqa: E402

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    cv = runpy.run_path("analyses/sensitivity/assoc.py", run_name="assoc")["cramers_v_bc"]
us = duckdb.sql("select session_id, any_value(user_id) user_id from 'data/derived/tool_calls_cond.parquet' group by 1").df().set_index("session_id").user_id
ti = pd.read_parquet("data/derived/interrupt_labels.parquet")
ti = ti[ti.label_k3 != "除外"].copy()
ti = ti.sort_values(["session_id", "t"], kind="stable").reset_index(drop=True)  # 2026-12-03: 入力の並びを固定(DuckDB の結果の順は実行ごとに変わり、乱数の当たり方が変わっていた)
ti["user_id"] = ti.session_id.map(us)
ti["grp"] = ti.action.map(group)
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外")].copy()
v = v.sort_values(["session_id", "t"], kind="stable").reset_index(drop=True)  # 2026-12-03: 入力の並びを固定(DuckDB の結果の順は実行ごとに変わり、乱数の当たり方が変わっていた)
v["grp"] = v.act.map(group)
rng = np.random.default_rng(141)
rows = []
for name, d in [("中断", ti), ("確認画面での拒否", v)]:
    u5 = d[d.user_id.map(d.user_id.value_counts()) >= 5]
    perm = [cv(u5.user_id.sample(frac=1, random_state=int(rng.integers(1e9))).to_numpy(), u5.label_k3.to_numpy()) for _ in range(50)]
    rows.append(dict(単位=name, 件数=len(d), 行為のV=round(cv(d.grp, d.label_k3), 3), 人のV=round(cv(u5.user_id, u5.label_k3), 3),
                     人のV_見かけ=round(float(np.mean(perm)), 3), 人数=u5.user_id.nunique()))
res = pd.DataFrame(rows)
res.to_csv("data/derived/assoc_interrupts.csv", index=False)
print("止めた後の形(やめさせた・直させた・確認してから通した)と、行為・人の関連の強さ(補正したクラメールの V)")
print(res.to_string(index=False))

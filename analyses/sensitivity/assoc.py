"""QQ1: 止めた後の 4 区分が、何でどれくらい違うか(関連の強さ、偏りを補正したクラメールの V)。
行為の大分類・権限モード・モデル・月・人(5 件以上止めた人)で比べる。値が大きいほど、その違いで止めた後の形が変わる。
人ごとの V には件数の少なさによる見かけが入るので、人の並びを入れ替えた(人ごとの件数は保つ)場合の V も出す。
出力: data/derived/assoc.csv
実行: docker compose run --rm -T app python analyses/sensitivity/assoc.py
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import group  # noqa: E402


def cramers_v_bc(x, y):
    t = pd.crosstab(x, y).to_numpy()
    n = t.sum()
    if n == 0 or min(t.shape) < 2:
        return np.nan
    e = t.sum(1, keepdims=True) * t.sum(0, keepdims=True) / n
    chi2 = ((t - e) ** 2 / e).sum()
    r, k = t.shape
    phi2 = max(0, chi2 / n - (k - 1) * (r - 1) / (n - 1))
    rc, kc = r - (r - 1) ** 2 / (n - 1), k - (k - 1) ** 2 / (n - 1)
    return np.sqrt(phi2 / max(1e-9, min(kc - 1, rc - 1)))


v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外")].copy()
s = pd.read_parquet("data/derived/stop_split.parquet", columns=["tool_call_id", "stop_kind"])
v = v.merge(s, on="tool_call_id", how="left")
v["lab4"] = v.label_k3.where(v.label_k3 != "やめさせた", v.stop_kind.map({"別の作業に移った": "別の作業に変えさせた"}).fillna("止めたまま"))
v["grp"] = v.act.map(group)
v["mode"] = v.perm_mode.fillna("記録なし")
sm = duckdb.sql("""select session_id, mode() within group (order by model) model from 'data/swe-chat/conversations.parquet'
                   where agent = 'Claude Code' and turn_type = 'assistant_response' and model is not null group by 1""").df().set_index("session_id").model
v["model"] = v.session_id.map(sm).fillna("不明")
rows = []
for name, col, data in [("行為の大分類", "grp", v), ("権限モード", "mode", v), ("モデル", "model", v), ("月", "month", v)]:
    rows.append(dict(何で比べるか=name, V=round(cramers_v_bc(data[col], data.lab4), 3), 件数=len(data)))
u5 = v[v.user_id.map(v.user_id.value_counts()) >= 5]
vu = cramers_v_bc(u5.user_id, u5.lab4)
rng = np.random.default_rng(18)
perm = [cramers_v_bc(u5.user_id.sample(frac=1, random_state=int(rng.integers(1e9))).to_numpy(), u5.lab4.to_numpy()) for _ in range(50)]
rows.append(dict(何で比べるか="人(5 件以上止めた人)", V=round(vu, 3), 件数=len(u5)))
rows.append(dict(何で比べるか="人(並びを入れ替えた場合、見かけの水準)", V=round(float(np.mean(perm)), 3), 件数=len(u5)))
res = pd.DataFrame(rows)
res.to_csv("data/derived/assoc.csv", index=False)
print(res.to_string(index=False))

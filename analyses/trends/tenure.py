"""F6: ユーザーが使い始めてからの期間(データの中の最初の呼び出しからの日数)ごとの、件数と割合。
止める率(全行為・重い行為)、重い行為の前に聞いた割合、聞いたうち「はい」だけ、止めた後の内訳(4 区分)。
出力: data/derived/tenure.csv
実行: docker compose run --rm -T app python analyses/trends/tenure.py
"""
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import HEAVY_GROUPS, group  # noqa: E402

BINS = [-1, 6, 29, 89, 10000]
NAMES = ["〜1 週", "1 週〜1 か月", "1〜3 か月", "3 か月以上"]
c = duckdb.sql("""select user_id, timestamp ts, tool_call_id, action, outcome from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and action not in ('plan_approval','question') and timestamp is not null""").df()
first = c.groupby("user_id").ts.min()
c["ten"] = pd.cut((c.ts - c.user_id.map(first)).dt.days, BINS, labels=NAMES)
c["veto"] = c.outcome.isin(["rejected", "interrupted"]).astype(int)
c["heavy"] = c.action.map(group).isin(HEAVY_GROUPS)
r = c.groupby("ten", observed=True).agg(人=("user_id", "nunique"), 呼び出し=("veto", "size"), 止める率=("veto", "mean"))
r["止める率"] *= 1000
r["重い行為の止める率"] = c[c.heavy].groupby("ten", observed=True).veto.mean() * 1000

u = pd.read_parquet("data/derived/ask_units.parquet")
u = u[u.strict.astype(bool) & (u.cell != "除外") & u.ts.notna()].copy()
u["ts"] = pd.to_datetime(u.ts, utc=True)
u["ten"] = pd.cut((u.ts - u.user_id.map(first)).dt.days, BINS, labels=NAMES)
r["聞いた割合(%)"] = u.groupby("ten", observed=True).asked.mean() * 100
r["聞いたうち「はい」だけ(%)"] = u[u.asked.astype(bool)].groupby("ten", observed=True).cell.apply(lambda s: (s == "聞いたが「はい」だけ").mean()) * 100

v = pd.read_parquet("data/derived/veto_labels.parquet", columns=["tool_call_id", "label_k3", "is_entireio"])
s = pd.read_parquet("data/derived/stop_split.parquet", columns=["tool_call_id", "stop_kind"])
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外")].merge(s, on="tool_call_id", how="left")
v["lab4"] = v.label_k3.where(v.label_k3 != "やめさせた",
                             v.stop_kind.map({"別の作業に移った": "別の作業に変えさせた"}).fillna("止めたまま"))
v = v.merge(c[["tool_call_id", "ten"]], on="tool_call_id")
mix = pd.crosstab(v.ten, v.lab4, normalize="index") * 100
r = r.join(mix.round(1))
r.round(2).to_csv("data/derived/tenure.csv")
pd.set_option("display.width", 250)
print(r.round(2).to_string())

"""W1・W2: 人の入れ替わりと、人をまたいで共通の項目。
W1: ユーザーごとの、ログに出てくる期間(最初と最後のセッションの間の日数)、セッション数、2〜4 月と 5〜9 月の両方にいる人の数
W2: 決定権の言い回しのある止め方を、(行為, 特徴) ごとに何人が使ったか。3 人以上なら共通の Human.md の候補
出力: data/derived/churn.csv、common_items.csv
実行: docker compose run --rm -T app python analyses/humanmd/churn_common.py
"""
import contextlib
import io
import runpy

import duckdb
import pandas as pd

s = duckdb.sql("""select user_id, session_id, min(timestamp) st from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and timestamp is not null group by 1, 2""").df()
s["st"] = pd.to_datetime(s.st, utc=True)
g = s.groupby("user_id").agg(sessions=("session_id", "size"), first=("st", "min"), last=("st", "max"))
g["days"] = (g["last"] - g["first"]).dt.days
split = pd.Timestamp("2026-05-01", tz="UTC")
g["pre"] = s[s.st < split].groupby("user_id").size().reindex(g.index).fillna(0) > 0
g["post"] = s[s.st >= split].groupby("user_id").size().reindex(g.index).fillna(0) > 0
print(f"== W1 ユーザー {len(g)} 人: セッション数 中央値 {g.sessions.median():.0f}、1 セッションだけの人 {(g.sessions == 1).mean():.0%}")
print(f"  ログに出てくる期間 中央値 {g.days.median():.0f} 日、30 日以上 {(g.days >= 30).mean():.0%}、90 日以上 {(g.days >= 90).mean():.0%}")
print(f"  2〜4 月だけ {(g.pre & ~g.post).sum()} 人、5〜9 月だけ {(~g.pre & g.post).sum()} 人、両方 {(g.pre & g.post).sum()} 人")
g.to_csv("data/derived/churn.csv")

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ns = runpy.run_path("analyses/humanmd/draft_v3.py", run_name="v3")
v, DEC = ns["v"], ns["DEC"]
v["dec"] = v[["d_" + k for k in DEC]].any(axis=1)
d = v[v.dec]
c = d.groupby(["grp", "cond"]).agg(人=("user_id", "nunique"), 場面=("tool_call_id", "size"),
                                   言い回し=("text", lambda t: " / ".join(sorted({k for k in DEC for x in t if ns["DRX"][k].search(x)}))))
c = c[c.人 >= 3].sort_values("人", ascending=False)
c.to_csv("data/derived/common_items.csv")
pd.set_option("display.width", 200)
print("\n== W2 決定権の言い回しで止めた (行為, 特徴)、3 人以上")
print(c.to_string())

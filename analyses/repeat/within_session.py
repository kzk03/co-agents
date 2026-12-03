"""Z2: 止められた行為について、同じセッションの中では、エージェントは次の機会に聞くようになるか。
重い行為の場面(ask_units の厳しい版)を、セッションの中で時刻順に並べ、
  同じセッションの前の場面で、同じ行為が聞かずに止められたことがある / 無い
で、その場面の 聞いた割合 と 聞かずに止められた率 を比べる。
比べるため、セッションをまたいだ場合(G3、ask_after_stop.py)の数字も並べて表示する。
出力: data/derived/within_session.csv
実行: docker compose run --rm -T app python analyses/repeat/within_session.py
"""
import pandas as pd

u = pd.read_parquet("data/derived/ask_units.parquet")
u = u[u.strict.astype(bool) & (u.cell != "除外")].copy()
u = u.sort_values(["session_id", "t_unit"])
u["stop"] = (u.cell == "聞かずに止められた").astype(int)
u["prev_stop_same"] = u.groupby(["session_id", "act"]).stop.transform(lambda s: s.shift().fillna(0).cumsum() > 0)
u["prev_any_stop"] = u.groupby("session_id").stop.transform(lambda s: s.shift().fillna(0).cumsum() > 0)
u["state"] = u.apply(lambda r: "同じセッションで前に同じ行為を止められた" if r.prev_stop_same else
                     "同じセッションで前に別の行為だけ止められた" if r.prev_any_stop else "前に止められていない", axis=1)
r = u.groupby("state").agg(場面=("asked", "size"), セッション=("session_id", "nunique"), 聞いた割合=("asked", "mean"),
                           聞かずに止められた=("stop", "mean"))
r["聞いた割合"] *= 100
r["聞かずに止められた"] *= 1000
r = r.rename(columns={"聞いた割合": "聞いた割合(%)", "聞かずに止められた": "聞かずに止められた(‰)"}).round(2)
r.to_csv("data/derived/within_session.csv")
pd.set_option("display.width", 200)
print("== 同じセッションの中")
print(r.to_string())
print("\n(参考)セッションをまたいだ場合: data/derived/ask_after_stop.csv")
print(pd.read_csv("data/derived/ask_after_stop.csv").to_string(index=False))

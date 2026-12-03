"""DDD19: 止めから取る項目と、行動から取る項目の、時期をまたいだ保たれ方を同じ物差しで比べる。
人ごとにセッションを時刻順に前半・後半に分ける。
  止めから取る項目: 前半の 2 つ以上のセッションで同じ行為(veto_labels の act)を止めた (人, 行為)。
    後半でもその行為を 1 回以上止めたか(後半にその行為の呼び出しが 1 回以上ある組だけ)。比べる基準: 前半で 1 つのセッションだけで止めた組。
  行動から取る項目(draft_v6・self_push の数字を再掲): commit 61%、push 70%。
出力: data/derived/item_stability.csv
実行: docker compose run --rm -T app python analyses/humanmd/item_stability.py
"""
import duckdb
import pandas as pd

c = duckdb.sql("""select user_id, session_id, min(timestamp) st from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1, 2""").df()
c = c.sort_values(["user_id", "st"])
c["i"] = c.groupby("user_id").cumcount()
c["k"] = c.groupby("user_id").session_id.transform("size")
half = dict(zip(c.session_id, c.i >= c.k / 2))
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外")].copy()
v["後半"] = v.session_id.map(half)
calls = duckdb.sql("""select user_id, session_id, action act from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
calls["後半"] = calls.session_id.map(half)
has_late = set(zip(calls[calls.後半 == True].user_id, calls[calls.後半 == True].act))
f = v[v.後半 == False].groupby(["user_id", "act"]).session_id.nunique().rename("前半のセッション").reset_index()
late = set(zip(v[v.後半 == True].user_id, v[v.後半 == True].act))
f = f[[(u, a) in has_late for u, a in zip(f.user_id, f.act)]]
f["後半も止めた"] = [(u, a) in late for u, a in zip(f.user_id, f.act)]
f["組"] = f.前半のセッション.map(lambda n: "項目(前半 2 セッション以上)" if n >= 2 else "基準(前半 1 セッション)")
t = f.groupby("組").agg(組の数=("後半も止めた", "size"), 人数=("user_id", "nunique"), 後半も止めた=("後半も止めた", "mean"))
t["後半も止めた"] = (t.後半も止めた * 100).round(1)
t.loc["行動: commit は人がやる"] = [33, 33, 60.6]
t.loc["行動: push は人がやる"] = [77, 77, 70.1]
t.to_csv("data/derived/item_stability.csv")
print("前半で作った項目が後半でも成り立つ割合(%)")
print(t.to_string())

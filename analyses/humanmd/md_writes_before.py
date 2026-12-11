"""LLL-A3: 定義ファイル・メモリへの書き足しの前に何があったか。
書き足しの直前の人の発話 3 回の窓の中に、ツールの呼び出しの拒否・中断、ターンの途中の中断、計画の拒否があったか。
比べる基準: 同じセッションの、書き足しの無いエージェントの呼び出しを無作為に選び、同じ窓で数えた割合。
人に判断を残す取り決めを書いたもの・頼まれたもの・自分から書いたもので分ける。
出力: data/derived/md_writes_before.csv
実行: docker compose run --rm -T app python analyses/humanmd/md_writes_before.py
"""
import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
w = pd.read_parquet("data/derived/md_writes.parquet")
c = con.sql("""select session_id, turn_number t, action, outcome from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
up = con.sql("""select session_id, turn_number t, content like '[Request interrupted%' itr from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' and content not like '<%'""").df()
upt = {s: g.sort_values("t") for s, g in up.groupby("session_id")}
stops = c[c.outcome.isin(["rejected", "interrupted"])]
stb = {}
for (s, a), g in stops.groupby(["session_id", stops.action == "plan_approval"]):
    stb.setdefault(s, {})["plan" if a else "tool"] = g.t.to_numpy()
itb = {s: g[g.itr].t.to_numpy() for s, g in upt.items()}


def window_start(s, t):
    g = upt.get(s)
    if g is None:
        return t
    prev = g[(g.t < t) & ~g.itr].t.to_numpy()
    return prev[-3] if len(prev) >= 3 else (prev[0] if len(prev) else t)


def look(s, t):
    t0 = window_start(s, t)
    d = stb.get(s, {})
    inw = lambda arr: bool(((arr >= t0) & (arr < t)).any()) if arr is not None else False
    return inw(d.get("tool")), inw(d.get("plan")), inw(itb.get(s))


rows = []
for grp, x in [("人に判断を残す取り決め", w[w["人に判断を残す"]]), ("頼まれた書き足し", w[w["頼まれた"]]), ("自分からの書き足し", w[~w["頼まれた"]])]:
    r = np.array([look(s, t) for s, t in zip(x.session_id, x.t)])
    rows.append(dict(組=grp, 件数=len(x), 拒否・中断=r[:, 0].mean() * 100, 計画の拒否=r[:, 1].mean() * 100, ターン中断=r[:, 2].mean() * 100, どれか=r.any(axis=1).mean() * 100))
base = c[c.session_id.isin(w.session_id)].sample(5000, random_state=5)
r = np.array([look(s, t) for s, t in zip(base.session_id, base.t)])
rows.append(dict(組="基準(同じセッションの無作為な呼び出し)", 件数=len(base), 拒否・中断=r[:, 0].mean() * 100, 計画の拒否=r[:, 1].mean() * 100, ターン中断=r[:, 2].mean() * 100, どれか=r.any(axis=1).mean() * 100))
res = pd.DataFrame(rows).round(1)
res.to_csv("data/derived/md_writes_before.csv", index=False)
pd.set_option("display.width", 200)
print("書き足しの直前(人の発話 3 回の窓)に、止め・中断・計画の拒否があった割合(%)")
print(res.to_string(index=False))

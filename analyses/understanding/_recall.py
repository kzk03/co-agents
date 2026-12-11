"""探索用: 取りこぼしの見積もり。直前の窓に編集がある短い(300 字以下)「?」付き発話を無作為 60 件(seed=1)出す。
実行: docker compose run --rm -T app python analyses/understanding/_recall.py(comprehension.py / rework_mixed.py の後)
"""
import duckdb, pandas as pd, re
con = duckdb.connect()
w = pd.read_parquet("data/derived/comprehension_windows.parquet")[["session_id","i"]].drop_duplicates()
r = pd.read_parquet("data/derived/comprehension_requests.parquet")[["session_id","t","cat"]]
P = con.sql("""select session_id, turn_number t, content from 'data/swe-chat/conversations.parquet' where agent='Claude Code' and turn_type='user_prompt'
 and session_id in (select distinct session_id from 'data/derived/comprehension_windows.parquet') and content not like '<%' and content not like '[Request interrupted%'""").df()
P = P.sort_values(["session_id","t"]); P["i"] = P.groupby("session_id").cumcount()
P = P.merge(w, on=["session_id","i"]).merge(r, on=["session_id","t"], how="left")
q = P[(P.content.str.len()<=300) & P.content.str.contains(r"\?|？")]
print(len(P), len(q), q.cat.notna().sum())
for _, x in q.sample(60, random_state=1).iterrows():
    print("-", x["cat"] if isinstance(x["cat"],str) else "", "|", re.sub(r"\s+"," ",x.content)[:200])

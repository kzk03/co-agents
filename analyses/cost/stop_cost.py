"""R3・R4: 止めることの手間。止め方(4 区分)ごとに、
  再開までの時間 : 止めた呼び出しから、次にエージェントの呼び出しが通る(成功する)までの分
  人が書いた量   : 止めた理由の文(拒否に添えた文、無ければ直後の発話)の文字数
  その後の続き   : 止めた後に、セッションの中で人の発話が何回あるか / 止めた後 3 往復以内にセッションが終わった割合
出力: data/derived/stop_cost.csv
実行: docker compose run --rm -T app python analyses/cost/stop_cost.py
"""
import duckdb
import numpy as np
import pandas as pd

C = "'data/swe-chat/conversations.parquet'"
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外") & v.ts.notna()].copy()
s = pd.read_parquet("data/derived/stop_split.parquet", columns=["tool_call_id", "stop_kind"])
v = v.merge(s, on="tool_call_id", how="left")
v["lab4"] = v.label_k3.where(v.label_k3 != "やめさせた",
                             v.stop_kind.map({"別の作業に移った": "別の作業に変えさせた"}).fillna("止めたまま"))
con = duckdb.connect()
con.register("vs", v[["session_id"]].drop_duplicates())
ok = con.sql("""select session_id, turn_number t, timestamp ts from 'data/derived/tool_calls_cond.parquet'
                join vs using (session_id) where outcome = 'ok' and timestamp is not null""").df().sort_values("ts")
up = con.sql(f"""select session_id, turn_number t from {C} join vs using (session_id)
                 where agent = 'Claude Code' and turn_type = 'user_prompt'
                   and content not like '[Request interrupted%' and content not like '<%'""").df()
v["ts"] = pd.to_datetime(v.ts, utc=True)
ok["ts"] = pd.to_datetime(ok.ts, utc=True)
v = v.sort_values("ts")
m = pd.merge_asof(v, ok.rename(columns={"ts": "ts_next", "t": "t_next"}), left_on="ts", right_on="ts_next", by="session_id",
                  direction="forward", allow_exact_matches=False)
m["minutes"] = (m.ts_next - m.ts).dt.total_seconds() / 60
m["chars"] = m.reason_text.fillna("").astype(str).str.len()
cnt = up.groupby("session_id").t.apply(np.sort).to_dict()
m["prompts_after"] = [int((cnt.get(sid, np.array([])) > t).sum()) for sid, t in zip(m.session_id, m.t)]
m["ended_soon"] = m.prompts_after <= 2
r = m.groupby("lab4").agg(件数=("minutes", "size"), 再開までの分_中央値=("minutes", "median"),
                         再開しなかった=("minutes", lambda x: x.isna().mean() * 100),
                         人が書いた文字数_中央値=("chars", "median"), その後の人の発話_中央値=("prompts_after", "median"),
                         すぐ終わった=("ended_soon", lambda x: x.mean() * 100)).round(1)
r.loc["(全体)"] = [len(m), round(m.minutes.median(), 1), round(m.minutes.isna().mean() * 100, 1), m.chars.median(),
                  m.prompts_after.median(), round(m.ended_soon.mean() * 100, 1)]
r.to_csv("data/derived/stop_cost.csv")
pd.set_option("display.width", 220)
print(r.to_string())
print("\n再開までの分の分布(全体): 1 分以内", f"{(m.minutes <= 1).mean():.0%}", "、10 分以上", f"{(m.minutes >= 10).mean():.0%}",
      "、1 時間以上", f"{(m.minutes >= 60).mean():.0%}")

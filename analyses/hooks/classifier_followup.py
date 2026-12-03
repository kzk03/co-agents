"""HHH3: 自動モードの分類器が止めた行為は、人の判断と合っていたか(行動だけで見る)。
分類器が止めた呼び出しの後、同じセッションで
  人が通させた   = 人の発話があった後に、同じ行為が通った(人が「やって」と言い直した・許可した)
  人なしで通った = 人の発話をはさまずに、同じ行為が通った(エージェントが言い換えて通した)
  通らなかった   = セッションの終わりまで同じ行為が通らない
の割合を、行為の組(push・PR・merge / それ以外)ごとに出す。人が止めた(拒否)後の同じ分け方とも並べる。
出力: data/derived/classifier_followup.csv
実行: docker compose run --rm -T app python analyses/hooks/classifier_followup.py
"""
import duckdb
import pandas as pd

con = duckdb.connect()
cl = con.sql("""select distinct tool_call_id from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'tool_result' and tool_call_id is not null
                  and (content ilike '%auto mode classifier%' or content ilike '%Auto mode could not evaluate%')""").df()
c = con.sql("""select session_id, turn_number t, tool_call_id, action, outcome from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
up = con.sql("""select session_id, turn_number t from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' and content not like '<%'""").df()
upb = {s: g.t.to_numpy() for s, g in up.groupby("session_id")}
c["cls"] = c.tool_call_id.isin(cl.tool_call_id)
c["src"] = None
c.loc[c.cls, "src"] = "分類器"
c.loc[(c.outcome == "rejected") & ~c.cls, "src"] = "人の拒否"
okb = {k: g.t.to_numpy() for k, g in c[(c.outcome == "ok") & ~c.cls].groupby(["session_id", "action"])}
rows = []
for r in c[c.src.notna()].itertuples():
    later = okb.get((r.session_id, r.action))
    later = later[later > r.t] if later is not None else []
    if len(later) == 0:
        res = "通らなかった"
    else:
        p = upb.get(r.session_id)
        res = "人が通させた" if p is not None and ((p > r.t) & (p < later[0])).any() else "人なしで通った"
    rows.append(dict(src=r.src, grp="push・PR・merge" if r.action in ("git_push", "gh_pr_create", "gh_pr_merge") else "それ以外", res=res))
d = pd.DataFrame(rows)
t = pd.crosstab([d.src, d.grp], d.res, normalize="index").mul(100).round(1)
t["件数"] = d.groupby(["src", "grp"]).size()
t.to_csv("data/derived/classifier_followup.csv")
print("止められた後、同じセッションで同じ行為がどうなったか(%)")
print(t.to_string())

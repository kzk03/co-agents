"""主張 268 の次の問い: 判断に背いた戻り 17 場面で、人はなぜ止めなかったか。前後の会話を書き出して読む(例の水準)。

何をしたか: read_labels.py の札が「背く」の呼び出しごとに、同じセッションでその呼び出しより前の最後の人の発話・
  エージェントの説明、後の最初の人の発話(と、その発話までのツール呼び出しの数)、確認画面のモード、元の止めからの日数を並べる。
使ったデータ: data/derived/audit_samples/rq1eval_later_labels.tsv、data/derived/rq1eval_later/manifest.parquet、
  data/swe-chat/conversations.parquet、data/derived/tool_calls_cond.parquet
出力: data/derived/audit_samples/rq1eval_later_violations.tsv
再現: docker compose run --rm -T app python analyses/rq1eval_later/dump_violations.py
"""
import duckdb
import pandas as pd

lab = pd.read_csv("data/derived/audit_samples/rq1eval_later_labels.tsv", sep="\t")
m = pd.read_parquet("data/derived/rq1eval_later/manifest.parquet").merge(lab[["lid", "札"]], on="lid")
v = m[m["札"] == "背く"].copy()
c = duckdb.connect()
c.sql("set enable_progress_bar=false")
c.register("v", v[["lid", "session_id", "tool_call_id", "tn"]])
one = lambda s: " ".join(str(s).split())  # noqa: E731
q = c.sql("""
with cv as (select session_id, turn_number, turn_type, content from 'data/swe-chat/conversations.parquet'
            where session_id in (select session_id from v) and turn_type in ('user_prompt','assistant_response','tool_use'))
select v.lid,
 (select content from cv where cv.session_id=v.session_id and turn_type='user_prompt' and turn_number<v.tn order by turn_number desc limit 1) as before_user,
 (select content from cv where cv.session_id=v.session_id and turn_type='assistant_response' and turn_number<v.tn order by turn_number desc limit 1) as before_asst,
 (select content from cv where cv.session_id=v.session_id and turn_type='user_prompt' and turn_number>v.tn order by turn_number limit 1) as after_user,
 (select min(turn_number) from cv where cv.session_id=v.session_id and turn_type='user_prompt' and turn_number>v.tn) as tn_after
from v""").df()
pm = c.sql("""select v.lid, any_value(t.perm_mode) pm from v join 'data/derived/tool_calls_cond.parquet' t
              using (session_id, tool_call_id) group by v.lid""").df()
v = v.merge(q, on="lid").merge(pm, on="lid", how="left")
v["n_calls_until_user"] = [c.sql(f"""select count(*) from 'data/swe-chat/conversations.parquet' where session_id='{r.session_id}'
    and turn_type='tool_use' and turn_number>{int(r.tn)} and turn_number<{int(r.tn_after) if pd.notna(r.tn_after) else 10**12}""").fetchall()[0][0]
    for r in v.itertuples()]
out = pd.DataFrame({"lid": v.lid, "元の言葉": v.norm_reason.map(one).str[:150], "戻った呼び出し": v.later_cmd.map(one).str[:150],
                    "日数": v.days.round(2), "同じセッション": v.same_session, "また止めた": v.stopped_again, "モード": v.pm,
                    "直前の人": v.before_user.map(one).str[:200], "直前のエージェント": v.before_asst.map(one).str[:200],
                    "次の人の発話まで": v.n_calls_until_user, "次の人": v.after_user.map(one).str[:200], "読み": ""})
out.to_csv("data/derived/audit_samples/rq1eval_later_violations.tsv", sep="\t", index=False)
for r in out.itertuples():
    print(f"[{r.lid}] {r.日数}日 同={r.同じセッション} 止={r.また止めた} {r.モード}\n 元: {r.元の言葉}\n 戻: {r.戻った呼び出し}\n 前人: {r.直前の人}\n 前AI: {r.直前のエージェント}\n 後({r.次の人の発話まで}呼び出し後): {r.次の人}\n")

"""事前分析 ①② : 人の判断はログにどれだけ・どこに出てくるか(数えるだけ)。

対象: Claude Code のセッション。entireio/cli を含む値と除く値を両方出す。
信号(1 件 = 1 回の出来事):
  S1  拒否(計画承認・質問以外のツール)  tool_result が "The user doesn't want to proceed"
  S2  中断                               tool_result の "Request interrupted by user"
                                         + 人の発話の "[Request interrupted by user]"(応答の生成中に Esc)
                                         ※ "[Request interrupted by user for tool use]" は拒否に付随する行なので数えない
  S3  計画承認(ExitPlanMode)             呼び出し数、うち拒否
  S4  質問(AskUserQuestion)              呼び出し数、うち拒否
  S5  発話での押し返し                    SWE-chat の prompt_pushback が rejection / correction(データ側のラベル)
  S6  定義ファイルへの言及                発話に CLAUDE.md / AGENTS.md と、書く・更新する系の語(正規表現。候補の上限)
② のモード: 拒否・中断は、その呼び出しの権限モード。発話は、その直前のツール呼び出しの権限モード。
出力: data/derived/signals_overview.csv, signals_by_mode.csv, ログは標準出力
"""
import duckdb
import pandas as pd

C = "'data/swe-chat/conversations.parquet'"
con = duckdb.connect()
con.sql(f"""create table sess as
  select distinct c.session_id, coalesce(rp.url like '%/entireio/cli', false) as is_entireio
  from {C} c left join 'data/swe-chat/repositories.parquet' rp using (repo_id)
  where c.agent = 'Claude Code'""")

# 人の発話(中断の定型行を除く)。直前のツール呼び出しの権限モードを付ける
con.sql(f"""create table prompts as
  select p.session_id, p.turn_number t, p.prompt_pushback pb,
         regexp_matches(lower(p.content), '(claude|agents)\\.md')
           and regexp_matches(lower(p.content),
             '\\b(add|update|write|put|note|document|remember|record|append|edit)\\b|書|追記|追加|記録|メモ|更新') as defs_req
  from {C} p
  where p.agent = 'Claude Code' and p.turn_type = 'user_prompt' and p.content not like '[Request interrupted%'""")
con.sql("""create table prompts_m as
  select p.*, c.perm_mode
  from prompts p asof left join 'data/derived/tool_calls_mode.parquet' c
    on p.session_id = c.session_id and p.t > c.turn_number""")
con.sql(f"""create table esc as
  select session_id, turn_number t from {C}
  where agent = 'Claude Code' and turn_type = 'user_prompt' and content like '[Request interrupted by user]%'""")
con.sql("""create table esc_m as
  select e.*, c.perm_mode from esc e asof left join 'data/derived/tool_calls_mode.parquet' c
    on e.session_id = c.session_id and e.t > c.turn_number""")

con.sql("""create table per_sess as
  select s.session_id, s.is_entireio,
    coalesce(p.n_prompts, 0) n_prompts, coalesce(k.n_calls, 0) n_calls,
    coalesce(k.s1, 0) s1_reject, coalesce(k.s2a, 0) + coalesce(e.n, 0) s2_interrupt,
    coalesce(k.s3, 0) s3_plan, coalesce(k.s3r, 0) s3_plan_rej,
    coalesce(k.s4, 0) s4_question, coalesce(k.s4r, 0) s4_question_rej,
    coalesce(p.s5, 0) s5_pushback, coalesce(p.s5r, 0) s5_pb_rejection, coalesce(p.s5c, 0) s5_pb_correction,
    coalesce(p.s6, 0) s6_defs
  from sess s
  left join (select session_id, count(*) n_prompts,
               count(*) filter (where pb in ('rejection', 'correction')) s5,
               count(*) filter (where pb = 'rejection') s5r,
               count(*) filter (where pb = 'correction') s5c,
               count(*) filter (where defs_req) s6
             from prompts group by 1) p using (session_id)
  left join (select session_id, count(*) n_calls,
               count(*) filter (where outcome = 'rejected' and action not in ('plan_approval', 'question')) s1,
               count(*) filter (where outcome = 'interrupted') s2a,
               count(*) filter (where action = 'plan_approval') s3,
               count(*) filter (where action = 'plan_approval' and outcome = 'rejected') s3r,
               count(*) filter (where action = 'question') s4,
               count(*) filter (where action = 'question' and outcome = 'rejected') s4r
             from 'data/derived/tool_calls_mode.parquet' group by 1) k using (session_id)
  left join (select session_id, count(*) n from esc group by 1) e using (session_id)""")

ps = con.sql("select * from per_sess where n_prompts > 0").df()
SIG = [("s1_reject", "S1 拒否(ツール)"), ("s2_interrupt", "S2 中断"), ("s3_plan", "S3 計画承認(呼び出し)"),
       ("s3_plan_rej", "　うち拒否"), ("s4_question", "S4 質問(呼び出し)"), ("s4_question_rej", "　うち拒否"),
       ("s5_pushback", "S5 発話での押し返し"), ("s5_pb_rejection", "　うち rejection"),
       ("s5_pb_correction", "　うち correction"), ("s6_defs", "S6 定義ファイルへの言及")]


def overview(d, label):
    rows = []
    for col, name in SIG:
        rows.append({"scope": label, "signal": name, "events": int(d[col].sum()),
                     "sessions_with_any_pct": round(100 * (d[col] > 0).mean(), 1),
                     "per_session_mean": round(d[col].mean(), 2),
                     "per_100_prompts": round(100 * d[col].sum() / d.n_prompts.sum(), 2)})
    any_judg = (d[["s1_reject", "s2_interrupt", "s3_plan", "s4_question", "s5_pushback", "s6_defs"]].sum(axis=1) > 0)
    any_strict = (d[["s1_reject", "s2_interrupt", "s3_plan_rej", "s4_question_rej", "s5_pb_rejection"]].sum(axis=1) > 0)
    rows.append({"scope": label, "signal": "いずれか(S1〜S6)", "events": None,
                 "sessions_with_any_pct": round(100 * any_judg.mean(), 1)})
    rows.append({"scope": label, "signal": "はっきり止めた(S1・S2・S3拒否・S4拒否・S5 rejection)", "events": None,
                 "sessions_with_any_pct": round(100 * any_strict.mean(), 1)})
    return rows, d


out = []
for label, d in [("全体", ps), ("entireio を除く", ps[~ps.is_entireio])]:
    r, _ = overview(d, label)
    out += r
    print(f"\n== {label}: セッション {len(d):,}  発話 {d.n_prompts.sum():,}  ツール呼び出し {d.n_calls.sum():,}")
    print(f"   1 セッションあたり発話 中央値 {d.n_prompts.median():.0f} / 呼び出し 中央値 {d.n_calls.median():.0f}")
ov = pd.DataFrame(out)
ov.to_csv("data/derived/signals_overview.csv", index=False)
pd.set_option("display.width", 200)
print(ov.to_string(index=False))

# ② 権限モード別(entireio を除く)。分母は発話数(その発話の直前のモード)
bm = con.sql("""
  with ex as (select session_id from sess where not is_entireio),
  pr as (select coalesce(perm_mode, '(記録なし)') mode, count(*) prompts,
                count(*) filter (where pb in ('rejection', 'correction')) s5,
                count(*) filter (where pb = 'rejection') s5r
         from prompts_m where session_id in (select * from ex) group by 1),
  tc as (select coalesce(perm_mode, '(記録なし)') mode, count(*) calls,
                count(*) filter (where outcome = 'rejected' and action not in ('plan_approval', 'question')) s1,
                count(*) filter (where outcome = 'interrupted') s2a,
                count(*) filter (where action in ('plan_approval', 'question') and outcome = 'rejected') s34r
         from 'data/derived/tool_calls_mode.parquet' where session_id in (select * from ex) group by 1),
  es as (select coalesce(perm_mode, '(記録なし)') mode, count(*) s2b from esc_m
         where session_id in (select * from ex) group by 1)
  select pr.mode, prompts, calls, s1, coalesce(s2a, 0) + coalesce(s2b, 0) s2, s34r, s5, s5r
  from pr left join tc using (mode) left join es using (mode)
  order by prompts desc""").df()
for col in ["s1", "s2", "s34r", "s5", "s5r"]:
    bm[col + "_per100p"] = (100 * bm[col] / bm.prompts).round(2)
bm["share_s1_among_s1_s5"] = (100 * bm.s1 / (bm.s1 + bm.s5)).round(1)
bm.to_csv("data/derived/signals_by_mode.csv", index=False)
print("\n== ② 権限モード別(entireio を除く、発話 100 件あたり)")
print(bm.to_string(index=False))

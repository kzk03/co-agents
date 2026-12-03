"""HHH6: 自動モードの分類器が止める行為と、人が止める行為は同じか。
行為ごとに: 分類器が止めた率(perm_mode = auto の呼び出し)と、人が止めた率(拒否、perm_mode = default・acceptEdits の呼び出し)。
両方の呼び出しが 300 回以上の行為で、順位相関を出す。
出力: data/derived/classifier_vs_human.csv
実行: docker compose run --rm -T app python analyses/hooks/classifier_vs_human.py
"""
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import group  # noqa: E402

con = duckdb.connect()
cl = con.sql("""select distinct tool_call_id from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'tool_result' and tool_call_id is not null
                  and (content ilike '%auto mode classifier%' or content ilike '%Auto mode could not evaluate%')""").df()
c = con.sql("""select tool_call_id, action, perm_mode, outcome = 'rejected' rej from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and perm_mode is not null and action not in ('plan_approval', 'question')""").df()
c["cls"] = c.tool_call_id.isin(cl.tool_call_id)
c["行為"] = c.action.map(group)
a = c[c.perm_mode == "auto"].groupby("行為").agg(auto_n=("cls", "size"), 分類器=("cls", "mean"))
h = c[c.perm_mode.isin(["default", "acceptEdits"])].groupby("行為").agg(conf_n=("rej", "size"), 人=("rej", "mean"))
t = a.join(h, how="inner")
t = t[(t.auto_n >= 300) & (t.conf_n >= 300)]
t[["分類器", "人"]] = (t[["分類器", "人"]] * 1000).round(2)
t = t.sort_values("人", ascending=False)
t.to_csv("data/derived/classifier_vs_human.csv")
print("行為ごとの止めた率(‰): 分類器(auto の呼び出し)と 人の拒否(default・acceptEdits の呼び出し)")
print(t.to_string())
print(f"\n順位相関(行為 {len(t)} 個): {t.分類器.corr(t.人, method='spearman'):.2f}")
# 自動モードの抜けを人が中断で埋めているか: 行為ごとの人の中断の率(auto と default・acceptEdits)
c2 = con.sql("""select action, perm_mode, outcome = 'interrupted' itr, outcome in ('rejected','interrupted') v from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio and perm_mode is not null and action not in ('plan_approval', 'question')""").df()
c2["行為"] = c2.action.map(group)
c2["モード"] = c2.perm_mode.map(lambda m: "auto" if m == "auto" else ("確認が出うる" if m in ("default", "acceptEdits") else None))
c2 = c2[c2.モード.notna()]
cl_rate = t.分類器
it = c2.groupby(["行為", "モード"]).itr.mean().unstack() * 1000
it.columns = [f"中断_{x}" for x in it.columns]
it = it.reindex(t.index).round(2)
it["分類器"] = cl_rate
it["人の拒否_確認"] = t.人
it["auto で止まる合計"] = (it["中断_auto"] + it["分類器"]).round(2)
it["確認で止まる合計"] = (it["中断_確認が出うる"] + it["人の拒否_確認"]).round(2)
print("\n行為ごと(‰): auto では 中断 + 分類器、確認が出うるモードでは 中断 + 人の拒否")
print(it[["中断_auto", "分類器", "auto で止まる合計", "中断_確認が出うる", "人の拒否_確認", "確認で止まる合計"]].to_string())
it.to_csv("data/derived/classifier_vs_human_interrupts.csv")
# ターンの途中の中断(turn_interrupts.py)を、中断の直前の行為とモードで数え、その行為の呼び出し 1000 回あたりにする
ti = pd.read_parquet("data/derived/turn_interrupts.parquet")
ti = ti[ti.action.notna() & ti.perm_mode.notna()].copy()
ti["行為"] = ti.action.map(group)
ti["モード"] = ti.perm_mode.map(lambda m: "auto" if m == "auto" else ("確認が出うる" if m in ("default", "acceptEdits") else None))
ti = ti[ti.モード.notna()]
den = c2.groupby(["行為", "モード"]).size()
num = ti.groupby(["行為", "モード"]).size()
r = (1000 * num / den).unstack().reindex(t.index).fillna(0).round(2)
r.columns = [f"ターン中断_{x}" for x in r.columns]
r["分類器"] = t.分類器
r["人の拒否_確認"] = t.人
r["auto の合計"] = (r["ターン中断_auto"] + r.分類器).round(2)
r["確認の合計"] = (r["ターン中断_確認が出うる"] + r.人の拒否_確認).round(2)
print("\nターンの途中の中断を直前の行為で数えた(‰): auto では ターン中断 + 分類器、確認が出うるでは ターン中断 + 人の拒否")
print(r.to_string())
r.to_csv("data/derived/classifier_vs_human_interrupts.csv")
# 確かめ: 両方のモードを使ったことのある人だけ(その人たちの呼び出しをまとめた率)
c3 = con.sql("""select user_id, session_id, turn_number t, tool_call_id, action, perm_mode, outcome = 'rejected' rej from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio and perm_mode is not null and action not in ('plan_approval', 'question')""").df()
c3["行為"] = c3.action.map(group)
c3["モード"] = c3.perm_mode.map(lambda m: "auto" if m == "auto" else ("確認が出うる" if m in ("default", "acceptEdits") else None))
c3 = c3[c3.モード.notna()]
both = c3.groupby("user_id").モード.nunique()
both = both[both == 2].index
c3 = c3[c3.user_id.isin(both)]
c3["cls"] = c3.tool_call_id.isin(cl.tool_call_id)
ti2 = ti.merge(c3[["session_id", "t", "user_id"]].rename(columns={"t": "t_call"}), on=["session_id", "t_call"])
den3 = c3.groupby(["行為", "モード"]).size()
stop = c3.groupby(["行為", "モード"]).apply(lambda g: (g.cls.sum() if g.name[1] == "auto" else g.rej.sum()))
itn = ti2.groupby(["行為", "モード"]).size()
tot = ((stop.add(itn, fill_value=0)) * 1000 / den3).unstack().round(2)
tot["auto の呼び出し"] = den3.unstack()["auto"]
tot["確認の呼び出し"] = den3.unstack()["確認が出うる"]
print(f"\n両方のモードを使った {len(both)} 人だけ: 止まる合計(‰、auto = 中断 + 分類器、確認 = 中断 + 人の拒否)")
print(tot.reindex(["commit", "削除", "サブエージェントの起動", "ファイル操作", "push", "PR・merge", "実行"]).to_string())

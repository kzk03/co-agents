"""EEE2: 同じセッションの中で、止めた直後にモードを確認の出る側へ切り替えるか。
確認の出ないモード(auto・bypassPermissions)の呼び出しで、モードが分かる次の呼び出し(30 回先まで)が確認の出るモード(default・acceptEdits・plan)に変わっている割合を、
その呼び出しが 拒否・中断された場合 と 通った場合 で比べる。逆向き(確認の出るモード → 出ないモード)も出す。
出力: data/derived/mode_switch_in_session.csv
実行: docker compose run --rm -T app python analyses/settings/mode_switch_in_session.py
"""
import duckdb
import pandas as pd

c = duckdb.sql("""select session_id, user_id, turn_number t, perm_mode m, outcome in ('rejected','interrupted') v
                  from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and perm_mode is not null and action not in ('plan_approval','question')""").df()
c = c.sort_values(["session_id", "t"])
CONF = {"default", "acceptEdits", "plan"}
c["conf"] = c.m.isin(CONF)
c["next_conf"] = c.groupby("session_id").conf.shift(-1)
c = c[c.next_conf.notna()].copy()
c["next_conf"] = c.next_conf.astype(bool)
c["切り替え"] = c.conf != c.next_conf
t = c.groupby(["conf", "v"]).agg(呼び出し=("切り替え", "size"), 人数=("user_id", "nunique"), 次で切り替え=("切り替え", "mean"))
t["次で切り替え"] = (t.次で切り替え * 100).round(2)
t.index = t.index.set_levels([["確認が出ない → 出る へ", "確認が出る → 出ない へ"], ["通った", "止めた"]])
t.to_csv("data/derived/mode_switch_in_session.csv")
print("モードが分かる次の呼び出しで、モードの側が変わっている割合(%)")
print(t.to_string())

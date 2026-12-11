"""2026-12-09: CCC6 のもとの次の問い「hook の中身は何を止めているか(行為・コマンド)。人が止めるものと重なるか」。

背景
  CCC6(`parallel_mechanisms.py`)は、並行して走らせているときに hook が人の代わりに止める割合が高いと示した(claims #54、
  2026-12-09 に hook 検出を訂正済み、`analyses/hooks/hook_precision.py`)。しかし hook が実際に何を止めているかは
  見ていなかった。人が確認画面で拒否する行為(action_c、claims #1 で push・commit が多い)と、hook が止める行為が
  同じなら「hook は人の判断の写し」、違うなら「hook は別の種類の安全装置」と言える。

何をしたか
  信頼できる hook 検出(`hook_precision.py` と同じ、content が 'PreToolUse:' で始まり 'hook' を含む)で止まった
  呼び出しを、tool_call_id で tool_calls_cond(action・action_c・command)につないだ(duplicated な tool_call_id は
  重複行を 1 つに畳んで使う。つないだ後の行数が hook の件数を超えないことを確かめた)。
  行為(action_c)の分布を、hook が止めた呼び出しと、人が確認画面で拒否した呼び出し(outcome <> 'ok'、hook・分類器は除く)
  で比べた。
  hook のメッセージ本文を seed 0 で 30 件抜いて読み、何を止めているか(危険コマンド・特定の道具の強制・ファイル保護・
  確認ゲート・プロジェクト固有の規則、など)を手で分類した(機械的な分類はしていない。この分類が最後の考察)。

使ったデータ
  data/swe-chat/conversations.parquet、data/derived/tool_calls_cond.parquet

出力
  data/derived/hook_content_action_dist.csv  行為ごとの hook/人の拒否の分布
  data/derived/audit_samples/hook_content_2026-12-09.csv  読んだ 30 件

再現手順
  docker compose run --rm -T app python analyses/hooks/hook_content.py(数分)
"""
import re

import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")

hook = con.sql("""select distinct session_id, turn_number, tool_call_id, content from 'data/swe-chat/conversations.parquet'
                   where agent = 'Claude Code' and turn_type = 'tool_result' and tool_call_id is not null
                     and content like 'PreToolUse:%hook%' """).df()
print(f"hook(信頼できる検出) {len(hook)} 件", flush=True)

tc = con.sql("""select tool_call_id, action, action_c, command, outcome, user_id
                from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
tc_dedup = tc.drop_duplicates("tool_call_id", keep="first")
hc = hook.merge(tc_dedup, on="tool_call_id", how="left")
assert len(hc) == len(hook), "join で行数が増えた"
print(f"つながった行 {hc.action.notna().sum()} / {len(hc)}", flush=True)

# ---------------------------------------------------------------- 行為の分布(hook 対 人の拒否)
reject = tc[(tc.outcome != "ok")]
hook_ids = set(hook.tool_call_id)
reject = reject[~reject.tool_call_id.isin(hook_ids)]  # 人の拒否から hook と重なる行を除く(CCC6 と同じ考え方)

t1 = hc.action_c.value_counts(normalize=True).rename("hook_が止めた割合")
t2 = reject.action_c.value_counts(normalize=True).rename("人が拒否した割合")
tab = pd.concat([t1, t2], axis=1).fillna(0).sort_values("hook_が止めた割合", ascending=False)
tab["hook_件数"] = hc.action_c.value_counts().reindex(tab.index).fillna(0).astype(int)
tab["人の拒否_件数"] = reject.action_c.value_counts().reindex(tab.index).fillna(0).astype(int)
tab.round(4).to_csv("data/derived/hook_content_action_dist.csv")
pd.set_option("display.width", 200)
print(tab.round(3).to_string(), flush=True)

# ---------------------------------------------------------------- hook のコマンド(プログラム名)
print("\nhook が止めたコマンドの最初のプログラム名:", flush=True)
prog = hc[hc.command.notna()].command.str.extract(r"^\s*([A-Za-z0-9_.\-]+)")[0].value_counts().head(15)
print(prog.to_string(), flush=True)

# ---------------------------------------------------------------- 読む例
rng = np.random.default_rng(0)
samp = hc.sample(min(30, len(hc)), random_state=0)
out = []
for _, r in samp.iterrows():
    t = re.sub(r"\s+", " ", str(r.content).replace("\\n", " "))
    cmd = r.command if isinstance(r.command, str) else ""
    out.append(dict(tool_call_id=r.tool_call_id, action_c=r.action_c, action=r.action,
                     command=cmd[:200], hook_msg=t[:400]))
pd.DataFrame(out).to_csv("data/derived/audit_samples/hook_content_2026-12-09.csv", index=False)
print(f"\n読む例 {len(out)} 件を data/derived/audit_samples/hook_content_2026-12-09.csv に書き出した", flush=True)
print("done", flush=True)

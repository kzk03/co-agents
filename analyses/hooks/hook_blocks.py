"""HHH1: hook(PreToolUse)がエージェントの行為を止めた跡。人が止めるのと、仕組みで止めるのは、どの行為でどれくらいか。
止めた跡 = ツールの結果の文が「PreToolUse:<道具> hook error」「PreToolUse:<道具> hook blocked」「blocked by ... hook」で始まる・含む(2026-12-02 に固定)。
tool_call_id でツール呼び出しの表(tool_calls_cond)とつなぎ、行為ごとに hook が止めた率と、人が止めた率(拒否・中断)を並べる。
hook が止めたことのある人の数と、止めたコマンドの最初のプログラム名も出す。
出力: data/derived/hook_blocks.csv
実行: docker compose run --rm -T app python analyses/hooks/hook_blocks.py
"""
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from fine_keys import cmd_key  # noqa: E402
from plotstyle import group  # noqa: E402

con = duckdb.connect()
hb = con.sql("""select distinct tool_call_id from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'tool_result' and tool_call_id is not null
                  and regexp_matches(content, '(?i)PreToolUse:\\w+ hook (error|blocked)|blocked by [^\\n]{0,40}hook')""").df()
c = con.sql("""select user_id, session_id, tool_call_id, action, command, outcome in ('rejected','interrupted') v
               from 'data/derived/tool_calls_cond.parquet' where not is_entireio and action not in ('plan_approval','question')""").df()
c["hook"] = c.tool_call_id.isin(hb.tool_call_id)
print(f"hook が止めた呼び出し {int(c.hook.sum())}(つながらない {len(hb) - int(c.hook.sum())})、人 {c[c.hook].user_id.nunique()} 人 / 全 {c.user_id.nunique()} 人")
c["行為"] = c.action.map(group)
t = c.groupby("行為").agg(呼び出し=("v", "size"), 人が止めた=("v", "sum"), hookが止めた=("hook", "sum"))
t["人が止めた率(‰)"] = (1000 * t.人が止めた / t.呼び出し).round(2)
t["hookが止めた率(‰)"] = (1000 * t.hookが止めた / t.呼び出し).round(2)
t = t[t.呼び出し >= 1000].sort_values("hookが止めた率(‰)", ascending=False)
t.to_csv("data/derived/hook_blocks.csv")
pd.set_option("display.width", 200)
print(t.to_string())
hu = c[c.user_id.isin(c[c.hook].user_id)]
print(f"\nhook が止めたことのある人だけで: 人が止めた率 {hu.v.mean() * 1000:.2f}‰、hook が止めた率 {hu.hook.mean() * 1000:.2f}‰(ほかの人の人が止めた率 {c[~c.user_id.isin(hu.user_id)].v.mean() * 1000:.2f}‰)")
print("hook が止めたコマンドのプログラム名:", c[c.hook & c.command.notna()].command.map(cmd_key).value_counts().head(10).to_dict())
# 同じ人の前後: 最初に hook が止めたセッションより前のセッションと後のセッションで、人が止めた率(そのセッション自体は除く)
import numpy as np  # noqa: E402

ts = con.sql("select session_id, min(timestamp) st from 'data/derived/tool_calls_cond.parquet' group by 1").df().set_index("session_id").st
c["st"] = c.session_id.map(ts)
f = c[c.hook].sort_values("st").groupby("user_id").agg(s0=("session_id", "first"), t0=("st", "first"))
rows = []
for u, (s0, t0) in f.iterrows():
    cu = c[(c.user_id == u) & (c.session_id != s0)]
    b, a = cu[cu.st < t0], cu[cu.st > t0]
    if len(b) >= 200 and len(a) >= 200:
        rows.append((b.v.mean() * 1000, a.v.mean() * 1000, a.hook.mean() * 1000))
d = pd.DataFrame(rows, columns=["前", "後", "後のhook"])
dd = d.後 - d.前
rng = np.random.default_rng(121)
bs = [dd.sample(len(dd), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)]
print(f"\n同じ人の前後(前後とも 200 回以上の {len(d)} 人): 人が止めた率 {d.前.mean():.2f} → {d.後.mean():.2f}‰(差 {dd.mean():+.2f} [{np.percentile(bs, 2.5):+.2f}, {np.percentile(bs, 97.5):+.2f}])、後の hook が止めた率 {d.後のhook.mean():.2f}‰")
# 仕組みで止めたほかの跡: 自動モードの分類器、設定の deny(Permission to use ... denied)、場所の deny。人の止め(拒否・中断)には数えていない(結果は ok)
mk = con.sql("""select distinct tool_call_id, case when content ilike '%auto mode classifier%' or content ilike '%Auto mode could not evaluate%' then '分類器'
                  when content ilike '%Permission to use%denied%' then '設定の deny' else '場所の deny' end k
                from 'data/swe-chat/conversations.parquet' where agent = 'Claude Code' and turn_type = 'tool_result' and tool_call_id is not null
                  and regexp_matches(content, '(?i)permission to use \\w+ .{0,200}denied|denied by (your )?(permission|settings)|auto mode classifier|auto mode could not evaluate')""").df()
c["仕組み"] = c.tool_call_id.map(mk.drop_duplicates("tool_call_id").set_index("tool_call_id").k)
c.loc[c.hook, "仕組み"] = "hook"
m = c[c.仕組み.notna()]
print(f"\n仕組みで止めた呼び出し: " + "、".join(f"{k} {n} 回・{m[m.仕組み == k].user_id.nunique()} 人" for k, n in m.仕組み.value_counts().items()))
tt = m.groupby(["行為", "仕組み"]).size().unstack(fill_value=0)
tt["合計"] = tt.sum(axis=1)
tt["人が止めた"] = t.人が止めた.reindex(tt.index)
print(tt.sort_values("合計", ascending=False).head(12).to_string())
tt.to_csv("data/derived/mechanism_blocks.csv")

"""F2・F3: 月ごとの変化と、権限モードごとの違い(件数と割合だけ)。

F2 月ごと:
  権限モードの割合(記録のある呼び出しのうち)、全行為の止められる率(‰)、重い行為の止められる率(‰)、
  重い行為の前にエージェントが自分から聞いた割合(%)、聞いたうち「はい」だけ(%)、
  ターンの途中の中断(「[Request interrupted by user]」)のセッションあたりの回数
F3 権限モードごと(記録のある分): 重い行為の前に聞いた割合、止められる率、聞いたうち「はい」だけ
出力: data/derived/trends_month.csv、trends_mode.csv、docs/figs/paper/trends_month.png
実行: docker compose run --rm -T -e MPLCONFIGDIR=/tmp/mpl app python analyses/trends/trends.py
"""
import sys
from pathlib import Path

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import AQUA, BLUE, INK2, ORANGE, YELLOW, plt  # noqa: E402

C = "'data/swe-chat/conversations.parquet'"
OUT = Path("docs/figs/paper")
HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "deploy", "publish", "delete", "pkg_install")
con = duckdb.connect()
m = con.sql(f"""
  select strftime(timestamp, '%Y-%m') ym,
         count(*) calls,
         avg((outcome in ('rejected','interrupted'))::int) * 1000 veto_pm,
         sum((action in {HEAVY})::int) heavy,
         avg(case when action in {HEAVY} then (outcome in ('rejected','interrupted'))::int end) * 1000 heavy_veto_pm,
         avg(case when perm_mode is not null then (perm_mode in ('auto','bypassPermissions','acceptEdits','dontAsk'))::int end) * 100 auto_share,
         avg(case when perm_mode is not null then (perm_mode = 'default')::int end) * 100 default_share,
         avg((perm_mode is not null)::int) * 100 mode_recorded,
         count(distinct session_id) sessions
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and action not in ('plan_approval','question') and timestamp is not null
  group by 1 order by 1""").df().rename(columns={"ym": "month"})
intr = con.sql(f"""
  select strftime(c.timestamp, '%Y-%m') ym, count(*) n
  from {C} c join 'data/swe-chat/sessions.parquet' s using (session_id)
  left join 'data/swe-chat/repositories.parquet' r on r.repo_id = s.repo_id
  where c.agent = 'Claude Code' and c.turn_type = 'user_prompt' and c.content = '[Request interrupted by user]'
    and coalesce(r.url, '') not like '%/entireio/cli'
  group by 1""").df().rename(columns={"ym": "month"})
u = pd.read_parquet("data/derived/ask_units.parquet")
u = u[u.strict.astype(bool) & (u.cell != "除外") & u.ts.notna()].copy()
u["month"] = pd.to_datetime(u.ts, utc=True).dt.strftime("%Y-%m")
asks = u.groupby("month").agg(opps=("asked", "size"), asked=("asked", "sum"),
                              yes=("cell", lambda s: (s == "聞いたが「はい」だけ").sum()))
asks["ask_share"] = 100 * asks.asked / asks.opps
asks["yes_share"] = 100 * asks.yes / asks.asked
t = m.merge(asks[["ask_share", "yes_share", "asked"]], left_on="month", right_index=True, how="left") \
     .merge(intr, on="month", how="left")
t["interrupts_per_session"] = t.n / t.sessions
t = t[(t.month >= "2026-02") & (t.month <= "2026-08")].drop(columns="n")
t.round(2).to_csv("data/derived/trends_month.csv", index=False)
pd.set_option("display.width", 250)
print("== F2 月ごと(2026-02〜08。1 月と 9 月は件数が少ないので除く)")
print(t.round(2).to_string(index=False))

mode = u.assign(mode=u.mode_group.fillna("記録なし")).groupby("mode").agg(
    重い行為の場面=("asked", "size"), 聞いた割合=("asked", "mean"),
    止められた=("cell", lambda s: (s == "聞かずに止められた").mean()),
    聞いた件数=("asked", "sum"))
yes = u[u.asked.astype(bool)].assign(mode=lambda x: x.mode_group.fillna("記録なし")).groupby("mode").cell.apply(
    lambda s: (s == "聞いたが「はい」だけ").mean())
mode["聞いたうち「はい」だけ"] = yes
mode["聞いた割合"] *= 100
mode["止められた"] *= 1000
mode["聞いたうち「はい」だけ"] *= 100
mode = mode.rename(columns={"止められた": "聞かずに止められた(‰)", "聞いた割合": "聞いた割合(%)", "聞いたうち「はい」だけ": "聞いたうち「はい」だけ(%)"})
mode.round(1).to_csv("data/derived/trends_mode.csv")
print("\n== F3 権限モードごと(重い行為の場面)")
print(mode.round(1).to_string())

fig, axes = plt.subplots(1, 3, figsize=(13, 3.6))
x = range(len(t))
axes[0].plot(x, t.auto_share, marker="o", color=BLUE, label="auto 系")
axes[0].plot(x, t.default_share, marker="o", color=ORANGE, label="default(確認画面が出る)")
axes[0].set_title("権限モードの割合(%、記録のある呼び出し)", fontsize=11)
axes[0].legend(frameon=False, fontsize=9)
axes[1].plot(x, t.heavy_veto_pm, marker="o", color=ORANGE, label="重い行為が止められる率(‰)")
axes[1].plot(x, t.veto_pm, marker="o", color=INK2, label="全行為(‰)")
axes[1].set_title("止められる率(1000 回あたり)", fontsize=11)
axes[1].legend(frameon=False, fontsize=9)
axes[2].plot(x, t.ask_share, marker="o", color=AQUA, label="重い行為の前に聞いた(%)")
axes[2].plot(x, t.interrupts_per_session, marker="o", color=YELLOW, label="ターン途中の中断(セッションあたり)")
axes[2].set_title("エージェントが聞く・人が中断する", fontsize=11)
axes[2].legend(frameon=False, fontsize=9, loc="lower left")
for a in axes:
    a.set_xticks(list(x), [s[5:] + "月" for s in t.month])
fig.savefig(OUT / "trends_month.png")
print("\n図:", OUT / "trends_month.png")

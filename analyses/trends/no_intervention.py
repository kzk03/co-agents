"""TT1・TT2: 一度も止めたことのない人の割合と、人が一度も割って入らなかったセッション(任せきり)の割合と月ごとの変化。
割って入った = ツールの拒否・実行中の中断(計画の承認・質問の拒否を含む)、またはターンの途中の中断(「[Request interrupted by user]」)。
出力: data/derived/no_intervention.csv
実行: docker compose run --rm -T app python analyses/trends/no_intervention.py
"""
import duckdb
import pandas as pd

c = duckdb.sql("""select user_id, session_id, timestamp ts, outcome from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and timestamp is not null""").df()
it = pd.read_parquet("data/derived/turn_interrupts.parquet", columns=["session_id"])
c["veto"] = c.outcome.isin(["rejected", "interrupted"])
s = c.groupby(["user_id", "session_id"]).agg(ts=("ts", "min"), veto=("veto", "any"), calls=("veto", "size")).reset_index()
s["intr"] = s.session_id.isin(set(it.session_id))
s["any"] = s.veto | s.intr
s["month"] = pd.to_datetime(s.ts, utc=True).dt.strftime("%Y-%m")
u = s.groupby("user_id")["any"].any()
print(f"人 {len(u)}: 一度も割って入らなかった人 {(~u).mean():.0%}(拒否・中断のどちらも無い)")
print(f"セッション {len(s):,}: 割って入らなかった(任せきりの)セッション {(~s['any']).mean():.0%}")
m = s[(s.month >= "2026-02") & (s.month <= "2026-08")].groupby("month").agg(セッション=("any", "size"), 割って入った=("any", "mean"),
                                                                            拒否あり=("veto", "mean"), 中断あり=("intr", "mean"))
m = (m.assign(**{k: (100 * m[k]).round(1) for k in ["割って入った", "拒否あり", "中断あり"]}))
m.to_csv("data/derived/no_intervention.csv")
pd.set_option("display.width", 200)
print("\n月ごと(%):")
print(m.to_string())

"""行為の種類ごとに、拒否・中断の数と率を出す(記述の土台)。

分母を 3 通りで並べる(拒否は確認画面が出るときしか起きないため):
  全体        : すべての呼び出し
  default     : 権限モードが default と記録された呼び出し(確認画面が出る)
  拒否ありセッション : そのセッションで 1 回以上拒否があった呼び出し(確認画面が出ていたことが確かなセッション)
偏りの確認:
  1 人 1 票   : その行為を 10 回以上呼んだ利用者ごとの拒否率の平均
  上位 1 人   : 拒否のうち、最も多く拒否した 1 人が占める割合
除外: entireio/cli のリポジトリ、計画承認(ExitPlanMode)と質問(AskUserQuestion)。
出力: data/derived/rejection_by_action.csv
実行: docker compose run --rm -T app python analyses/by_action/rejection_by_action.py
"""
import duckdb
import numpy as np
import pandas as pd

MIN_CALLS_PER_USER = 10

d = duckdb.sql("""select session_id, user_id, action, outcome, perm_mode
                  from 'data/derived/tool_calls_cond.parquet'
                  where not coalesce(is_entireio, false)
                    and tool_name not in ('ExitPlanMode', 'AskUserQuestion')""").df()
d["rej"] = d.outcome == "rejected"
d["intr"] = d.outcome == "interrupted"
rej_sess = set(d.loc[d.rej, "session_id"])
d["in_rej_sess"] = d.session_id.isin(rej_sess)


def wilson(k, n, z=1.96):
    if n == 0:
        return np.nan, np.nan
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


rows = []
for act, g in d.groupby("action"):
    r = {"action": act, "calls": len(g), "rejected": int(g.rej.sum()), "interrupted": int(g.intr.sum()),
         "users_rejecting": g.loc[g.rej, "user_id"].nunique()}
    for name, sub in [("all", g), ("default", g[g.perm_mode == "default"]), ("rej_sess", g[g.in_rej_sess])]:
        n, k = len(sub), int(sub.rej.sum())
        lo, hi = wilson(k, n)
        r[f"n_{name}"], r[f"rate_{name}"] = n, (k / n * 1000 if n else np.nan)
        r[f"lo_{name}"], r[f"hi_{name}"] = lo * 1000, hi * 1000
    pu = g.groupby("user_id").agg(n=("rej", "size"), k=("rej", "sum"))
    pu = pu[pu.n >= MIN_CALLS_PER_USER]
    r["users_vote"] = len(pu)
    r["rate_vote"] = (pu.k / pu.n).mean() * 1000 if len(pu) else np.nan
    top = g.loc[g.rej, "user_id"].value_counts()
    r["top1_share"] = top.iloc[0] / top.sum() * 100 if len(top) else np.nan
    rows.append(r)

t = pd.DataFrame(rows).sort_values("rate_rej_sess", ascending=False)
t.to_csv("data/derived/rejection_by_action.csv", index=False)

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", None)
print("呼び出し", len(d), "/ 拒否", int(d.rej.sum()), "/ 中断", int(d.intr.sum()),
      "/ 拒否ありセッション", len(rej_sess), "(", d.loc[d.in_rej_sess, "session_id"].nunique(), ")")
show = t[["action", "calls", "rejected", "interrupted", "users_rejecting", "top1_share",
          "rate_all", "n_default", "rate_default", "n_rej_sess", "rate_rej_sess", "lo_rej_sess", "hi_rej_sess",
          "users_vote", "rate_vote"]].round(1)
print("率は ‰(1000 回あたり)。lo/hi は拒否ありセッションでの 95% 区間(Wilson)。top1_share は % ")
print(show.to_string(index=False))

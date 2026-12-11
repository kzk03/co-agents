"""2026-12-11: 1 回見に行くとき、何を見せればよいか(主張 162 の次)。

なぜ
  主張 161・162 で「見る単位はセッション以上にし、その中で選ぶ努力はしない」が出た。
  だが**1 回あたり何を見せるか**はまだ決めていない。
  セッション全部(中央 56 本)を見せるのか、**序盤の file_edit だけ**(主張 128)でよいのか。
  後者なら**見に行く回数はそのままで、読む量だけ減らせる**。
  手間を「見に行く回数 × 1 回の読む量」で測り直す。

やったこと
  セッションを単位に、**見せる中身**をいくつか変えて
    - 1 セッションあたり読む呼び出しの中央値
    - そのセッションの止めのうち、見せた中に入っている割合(セッションごとに計算して平均)
    - セッション全体の止めのうち拾える割合(プールして計算)
  を出す。見せる中身:
    (A) 全部 / (B) 最初の 32 本 / (C) 最初の 32 本の file_edit だけ /
    (D) file_edit 全部 / (E) 重い行為全部 / (F) 最初の 32 本の file_edit と重い行為
  人を単位の bootstrap 2,000 回・seed 0。

出力
  data/derived/what_to_show.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/what_to_show.py(約 4 分)
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "delete", "pkg_install", "deploy", "publish")

calls = con.sql("""select session_id, user_id, tool_call_id, action, timestamp as ts
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and timestamp is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
calls = calls.sort_values(["session_id", "ts"]).reset_index(drop=True)
calls["位置"] = calls.groupby("session_id").cumcount() + 1
stop = con.sql("""select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
                  where not is_entireio and label_k3 is not null""").df()
calls["止め"] = calls.set_index(["session_id", "tool_call_id"]).index.isin(
    stop.set_index(["session_id", "tool_call_id"]).index).astype(float)
calls["重い"] = calls.action.isin(HEAVY)
print(f"== 呼び出し {len(calls):,}・セッション {calls.session_id.nunique():,}・止め {int(calls.止め.sum()):,} ==")

VIEWS = [
    ("(A) 全部", np.ones(len(calls), dtype=bool)),
    ("(B) 最初の 32 本", (calls.位置 <= 32).values),
    ("(C) 最初の 32 本の file_edit", ((calls.位置 <= 32) & (calls.action == "file_edit")).values),
    ("(D) file_edit 全部", (calls.action == "file_edit").values),
    ("(E) 重い行為 全部", calls.重い.values),
    ("(F) 最初の 32 本の file_edit と重い行為",
     ((calls.位置 <= 32) & ((calls.action == "file_edit") | calls.重い)).values),
]
users = calls.user_id.dropna().unique()
uidx = {u: g.index.values for u, g in calls[calls.user_id.notna()].groupby("user_id")}
rng = np.random.default_rng(0)
BOOT = [np.concatenate([uidx[u] for u in rng.choice(users, len(users), replace=True)]) for _ in range(500)]
TOT = calls.止め.sum()
rows = []
for nm, m in VIEWS:
    per = calls[m].groupby("session_id").size()
    med = per.reindex(calls.session_id.unique()).fillna(0).median()
    rec = calls.止め[m].sum() / TOT * 100
    rs = []
    for b in BOOT:
        s = calls.止め.values[b]
        mm = m[b]
        if s.sum() > 0:
            rs.append(s[mm].sum() / s.sum() * 100)
    rows.append({"見せる中身": nm, "1 セッションで読む(中央値)": round(float(med), 1),
                 "拾える割合(%)": round(rec, 1),
                 "95%下": round(np.percentile(rs, 2.5), 1), "95%上": round(np.percentile(rs, 97.5), 1),
                 "読む総数": int(m.sum()),
                 "読む 1 本あたりの当たり(permil)": round(calls.止め[m].sum() / m.sum() * 1000, 2)})
t = pd.DataFrame(rows)
print("\n== 1 回見に行くときに何を見せるか(セッションを単位に)==")
print(t.to_string(index=False))
print("\n  『1 セッションで読む』は、そのセッションで見せる呼び出しの数の中央値。")
print("  『拾える割合』は、全部の止めのうち見せた中に入っているもの。")
t.to_csv(f"{OUT}/what_to_show.csv", index=False)
print(f"\n{OUT}/what_to_show.csv を書いた")

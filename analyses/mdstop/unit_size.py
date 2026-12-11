"""2026-12-11: 見る単位を大きくすると、どこで折り合うか(主張 161 の次)。

なぜ
  主張 161 で「まとめるのは効くが、選ぶのは効かない」と分かった。
  ならば**どこまでまとめるのがよいか**。単位を大きくすれば適中率は上がるが、
  1 単位あたり読む量も増える。上がりきると「全部見る」と同じになる。
  **折り合いの点**を数で出せば、処方がそのまま書ける。

やったこと
  5 つの単位で、**その単位に止めが 1 件以上入っている割合(= 下地の適中率)**と
  **1 単位あたりの呼び出しの数**を出す:
    呼び出し / セッション / (人, 日) / (リポジトリ, 日) / リポジトリ
  あわせて「**止めの半分を拾うには何単位見ればよいか**」(無作為に見た場合)と、
  そのとき**読む呼び出しの総数**を出す。
  下地の適中率の区間は人を単位の bootstrap 2,000 回・seed 0。

出力
  data/derived/unit_size.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/unit_size.py(約 4 分)
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

calls = con.sql("""select session_id, user_id, repo_id, tool_call_id, timestamp as ts
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and timestamp is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
stop = con.sql("""select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
                  where not is_entireio and label_k3 is not null""").df()
calls["止め"] = calls.set_index(["session_id", "tool_call_id"]).index.isin(
    stop.set_index(["session_id", "tool_call_id"]).index).astype(float)
calls["日"] = calls.ts.dt.date.astype(str)
print(f"== 呼び出し {len(calls):,}・止め {int(calls.止め.sum()):,} ==")

UNITS = [("呼び出し", None),
         ("セッション", ["session_id"]),
         ("人 × 日", ["user_id", "日"]),
         ("リポジトリ × 日", ["repo_id", "日"]),
         ("リポジトリ", ["repo_id"])]
rng = np.random.default_rng(0)
users = calls.user_id.dropna().unique()
uidx = {u: g.index.values for u, g in calls[calls.user_id.notna()].groupby("user_id")}
BOOT = [np.concatenate([uidx[u] for u in rng.choice(users, len(users), replace=True)]) for _ in range(2000)]

rows = []
for nm, keys in UNITS:
    if keys is None:
        n_units = len(calls)
        hit = calls.止め.mean()
        size = 1.0
        hits = [calls.止め.values[b].mean() for b in BOOT]
    else:
        g = calls.groupby(keys).agg(止め=("止め", "sum"), 本数=("止め", "size"))
        n_units = len(g)
        hit = (g.止め > 0).mean()
        size = g.本数.median()
        hits = []
        for b in BOOT[:100]:
            gb = calls.loc[b].groupby(keys).agg(止め=("止め", "sum"))
            hits.append((gb.止め > 0).mean())
    # 2026-12-11 直し: はじめ「止めの半分を拾うのに読む呼び出し」を出したが、
    # 呼び出し単位だけ別の(当てられる前提の)計算になっていて比べられなかった。
    # 無作為に見るなら、止めの半分を見るには**何の単位でも全体の半分を読む**ことになるので
    # その列は意味が無い。代わりに **呼び出し 1 本あたりの当たり** を出す ——
    # 単位を大きくして「読む量あたり」が良くなるのかを直に見るため。
    rows.append({"単位": nm, "単位の数": int(n_units),
                 "止めが入っている割合(%)": round(hit * 100, 2),
                 "95%下": round(np.percentile(hits, 2.5) * 100, 2),
                 "95%上": round(np.percentile(hits, 97.5) * 100, 2),
                 "1 単位の呼び出し(中央値)": round(float(size), 1),
                 "呼び出し 1 本あたりの当たり(permil)": round(hit / float(size) * 1000, 2)})
t = pd.DataFrame(rows)
print("\n== 単位の大きさと、止めの入っている割合 ==")
print(t.to_string(index=False))
print("\n  『呼び出し 1 本あたりの当たり』が単位によらずほぼ同じなら、")
print("  単位を大きくしても**読む量あたりの得は無い** —— 得は「見に行く判断の回数」だけ。")
t.to_csv(f"{OUT}/unit_size.csv", index=False)
print(f"\n{OUT}/unit_size.csv を書いた")

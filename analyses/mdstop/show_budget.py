"""2026-12-11: 「序盤 × 初めて触るファイル」で、見せる量と拾える割合はどう変わるか(主張 159 の次)。

なぜ
  主張 128 の実用の数字は「セッション最初の 10 本の file_edit の 3% を見せて止めの 21.4% を拾える」。
  主張 159 で**初めて触るファイル**という別の手がかりが見つかり、位置と独立に効くと分かった。
  2 つを合わせると、**同じ量を見せてどれだけ多く拾えるか**が変わるはず。
  これは処方そのものなので、曲線を引き直す。

やったこと
  `file_edit` でパスのあるもの 226,703 本・止め 274 件(主張 159 と同じ母集団)。
  いくつかの規則について、**見せる割合(file_edit のうち何 % を人に見せるか)**・
  **拾える割合(止めのうち何 % がその中に入るか)**・**適中率**を出す。
    (a) 主張 128 の規則: 位置 ≤ 10
    (b) 位置 ≤ 32
    (c) 初めて触るファイルだけ
    (d) 位置 ≤ 32 かつ 初めて触る
    (e) 位置 ≤ 10 かつ 初めて触る
  さらに、**同じ見せる量でそろえた比べ**も出す ——
  (c) と (b) は見せる量が違うので、そのままでは比べられない。
  位置の閾値を動かして、(c) と同じ量を見せたときの拾える割合を出す。
  人を単位の bootstrap 2,000 回・seed 0 で拾える割合の区間を出す。

出力
  data/derived/show_budget.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/show_budget.py(約 4 分)
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

calls = con.sql("""select session_id, user_id, tool_call_id, action,
                          lower(coalesce(file_path,'')) as fp, timestamp as ts
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and timestamp is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
calls = calls.sort_values(["session_id", "ts"]).reset_index(drop=True)
calls["位置"] = calls.groupby("session_id").cumcount() + 1
stop = con.sql("""select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
                  where not is_entireio and label_k3 is not null""").df()
calls["止め"] = calls.set_index(["session_id", "tool_call_id"]).index.isin(
    stop.set_index(["session_id", "tool_call_id"]).index).astype(float)
e = calls[(calls.action == "file_edit") & (calls.fp != "") & calls.user_id.notna()].copy()
e["何度目"] = e.groupby(["session_id", "fp"]).cumcount() + 1
e["初めて"] = e.何度目 == 1
e = e.reset_index(drop=True)
print(f"== file_edit {len(e):,}・止め {int(e.止め.sum()):,}・初めて触る {int(e.初めて.sum()):,} ==")

users = e.user_id.unique()
idx = {u: g.index.values for u, g in e.groupby("user_id")}
rng = np.random.default_rng(0)
BOOT = [np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)]) for _ in range(2000)]


def row(name, mask):
    m = mask.values if hasattr(mask, "values") else mask
    cov = m.mean() * 100
    rec = e.止め[m].sum() / e.止め.sum() * 100
    prec = e.止め[m].mean() * 100 if m.sum() else np.nan
    rs = []
    for b in BOOT:
        mm = m[b]
        s = e.止め.values[b]
        if s.sum() > 0:
            rs.append(s[mm].sum() / s.sum() * 100)
    return {"規則": name, "見せる割合(%)": round(cov, 2), "拾える割合(%)": round(rec, 1),
            "95%下": round(np.percentile(rs, 2.5), 1), "95%上": round(np.percentile(rs, 97.5), 1),
            "適中率(%)": round(prec, 3), "見せる本数": int(m.sum()), "拾える止め": int(e.止め[m].sum())}


rows = [row("(a) 位置 ≤ 10(主張 128)", (e.位置 <= 10).values),
        row("(b) 位置 ≤ 32", (e.位置 <= 32).values),
        row("(c) 初めて触る", e.初めて.values),
        row("(d) 位置 ≤ 32 かつ 初めて触る", ((e.位置 <= 32) & e.初めて).values),
        row("(e) 位置 ≤ 10 かつ 初めて触る", ((e.位置 <= 10) & e.初めて).values)]
t = pd.DataFrame(rows)
print("\n== 規則ごとの 見せる量 と 拾える割合 ==")
print(t.to_string(index=False))

print("\n== 同じ見せる量でそろえた比べ ==")
# (c) と同じ量を 位置だけ の規則で見せるには、閾値をどこにするか
target = e.初めて.mean()
k = int(np.quantile(e.位置, target))
rows2 = [row(f"初めて触る(見せる {target*100:.1f}%)", e.初めて.values),
         row(f"位置 ≤ {k}(同じ量)", (e.位置 <= k).values)]
# (d) と同じ量を 位置だけ で
t2 = ((e.位置 <= 32) & e.初めて).mean()
k2 = int(np.quantile(e.位置, t2))
rows2 += [row(f"位置 ≤ 32 かつ 初めて(見せる {t2*100:.1f}%)", ((e.位置 <= 32) & e.初めて).values),
          row(f"位置 ≤ {k2}(同じ量)", (e.位置 <= k2).values)]
t3 = pd.DataFrame(rows2)
print(t3.to_string(index=False))
pd.concat([t.assign(表="規則ごと"), t3.assign(表="同じ量でそろえた")],
          ignore_index=True).to_csv(f"{OUT}/show_budget.csv", index=False)
print(f"\n{OUT}/show_budget.csv を書いた")

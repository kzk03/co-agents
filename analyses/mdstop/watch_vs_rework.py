"""2026-12-11: 人が止めている場所と、後で手戻りする場所はずれているか(主張 142 の次)。

なぜ
  主張 141 で、見張りは極端に選んで使われていると分かった(人が居ても重い行為の 98.4% を通す)。
  主張 142 で、見張りの**効き目**は内生性のせいで測れないと分かった。
  では**向き先**はどうか —— 人が止めている場所と、**後で手戻りする**場所が一致していなければ、
  「人がやるべきこと」の置き場がずれていることになる。

やったこと
  **`file_edit` の呼び出しだけ**を見る(手戻りは行を足す呼び出しからしか出ないので、
  行為をまたいで比べると「手戻りの 100% は file_edit」という自明な結果にしかならない。
  最初にそれをやって気づいたので、行為を固定した)。
  セッション内の位置(1-10 / 11-32 / 33-100 / 101-316 / 317+)で 3 つの分布を並べる:
    (A) **止めの分布**  … 止められた file_edit がどの位置にあるか
    (B) **手戻りの分布** … 後から消された行(`手戻り`)がどの位置の file_edit から出たか
    (C) **呼び出しの分布**(参考)… file_edit 自体がどの位置にあるか
  (A) − (B) が見張りの向き先のずれ。(C) − (B) は「でたらめに見たときのずれ」で、
  **(A) のずれが (C) より小さければ、人の向き先は偶然よりは手戻りに合っている**。

  人を単位の bootstrap 2,000 回・seed 0。
  **注意**: 手戻り = 止めるべきだった、ではない。作りながら直すのは普通のこと。
  ここで言えるのは「置き場が一致しているか」だけ。

出力
  data/derived/watch_vs_rework.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/watch_vs_rework.py(約 3 分)
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

calls = con.sql("""select session_id, user_id, tool_call_id, action, timestamp as ts
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and timestamp is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
calls = calls.sort_values(["session_id", "ts"]).reset_index(drop=True)
calls["位置"] = calls.groupby("session_id").cumcount() + 1
CATS = ["1-10", "11-32", "33-100", "101-316", "317+"]
calls["位置段"] = pd.cut(calls.位置, [0, 10, 32, 100, 316, 10**9], labels=CATS)
stop = con.sql("""select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
                  where not is_entireio and label_k3 is not null""").df()
calls["止め"] = calls.set_index(["session_id", "tool_call_id"]).index.isin(
    stop.set_index(["session_id", "tool_call_id"]).index).astype(float)
rw = con.sql("""select session_id, add_call as tool_call_id,
                       sum(case when kind = '手戻り' then 1 else 0 end) as 手戻り行
                from 'data/derived/file_rework_items.parquet'
                where add_call is not null group by 1,2""").df()
n0 = len(calls)
calls = calls.merge(rw.drop_duplicates(["session_id", "tool_call_id"]),
                    on=["session_id", "tool_call_id"], how="left")
assert len(calls) == n0
calls["手戻り行"] = calls.手戻り行.fillna(0)
d = calls[calls.action == "file_edit"].copy().reset_index(drop=True)
d["呼び出し"] = 1.0
print(f"== file_edit {len(d):,}・止め {int(d.止め.sum()):,}・手戻り行 {int(d.手戻り行.sum()):,} ==")


def dist(x, col):
    g = x.groupby("位置段", observed=False)[col].sum().reindex(CATS).fillna(0)
    return (g / g.sum() * 100).values


users = d.user_id.dropna().unique()
idx = {u: g.index.values for u, g in d[d.user_id.notna()].groupby("user_id")}
rng = np.random.default_rng(0)
bs = []
for _ in range(2000):
    x = d.loc[np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)])]
    bs.append(np.concatenate([dist(x, "止め") - dist(x, "手戻り行"),
                              dist(x, "呼び出し") - dist(x, "手戻り行")]))
bs = np.array(bs)
A, B, C = dist(d, "止め"), dist(d, "手戻り行"), dist(d, "呼び出し")
rows = []
for k, c in enumerate(CATS):
    rows.append({"位置": c, "止めの割合(%)": round(A[k], 1), "手戻りの割合(%)": round(B[k], 1),
                 "呼び出しの割合(%)": round(C[k], 1),
                 "止め−手戻り(pt)": round(A[k] - B[k], 1),
                 "95%下": round(np.nanpercentile(bs[:, k], 2.5), 1),
                 "95%上": round(np.nanpercentile(bs[:, k], 97.5), 1),
                 "[参考] 呼び出し−手戻り(pt)": round(C[k] - B[k], 1)})
t = pd.DataFrame(rows)
print("\n== セッション内の位置(file_edit だけ)==")
print(t.to_string(index=False))

# ずれの大きさ(絶対値の和)を、止め と 呼び出し で比べる
l1_a = np.abs(bs[:, :5]).sum(axis=1)
l1_c = np.abs(bs[:, 5:]).sum(axis=1)
dd = l1_a - l1_c
print(f"\n  ずれの合計(絶対値の和): 止め {np.abs(A-B).sum():.1f}pt ・ 呼び出し {np.abs(C-B).sum():.1f}pt")
print(f"  差(止め − 呼び出し) {np.mean(dd):+.1f}pt [{np.percentile(dd,2.5):.1f}, {np.percentile(dd,97.5):.1f}]"
      f"・MDE {2.8*np.std(dd):.1f}pt")
t.to_csv(f"{OUT}/watch_vs_rework.csv", index=False)
print(f"\n{OUT}/watch_vs_rework.csv を書いた")

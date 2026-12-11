"""2026-12-11: 序盤のファイル編集を止めるとき、人は何を言っているか。

なぜ
  主張 128・129 で「止めるファイル編集はセッションの序盤に集中(19.3 倍)」と分かった。
  **序盤の止めは中身も違うのか**を見れば、「人はセッションの頭で何を確かめているのか」が言える。
  主張 109(書けない止めの中身は成果物への判断が最多)・主張 116(時機と中身は別の軸)とつながる。
  主張 116 は**中断**について「時機と中身は別」だったが、ここは**止め(拒否)**で、しかも
  **位置**という別の時機の軸で見る。

やったこと
  単位は file_edit の止め(`reason_types.parquet` にラベルのあるもの)。
  セッション内の位置で 2 つに分ける: **序盤(1-32 本目)** と **後半(33 本目以降)**。
  既にあるラベル 11 種(先に別の作業・対象の指定・場所の指定・文面の指定・やり方の指定・不要・
  待って・自分で・誤りの指摘・質問・続けて・中身なし)の付く割合を比べる。
  区間は人を単位の bootstrap 2,000 回・seed 0。
  **ラベルを一度にたくさん見るので**、ラベルをまたいだ最大統計量の並べ替え検定(2,000 回)も出す。
  比べる相手として、**すべての行為**でも同じ比べをする(file_edit に特有かを見る)。

出力
  data/derived/early_edit_content.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/early_edit_content.py(約 2 分)
"""
import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)
LAB = ["先に別の作業", "対象の指定", "場所の指定", "文面の指定", "やり方の指定", "不要",
       "待って・自分で", "誤りの指摘", "質問", "続けて", "中身なし"]

c = con.sql("""
  select session_id, user_id, timestamp, tool_call_id, turn_number, action
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and user_id is not null and timestamp is not null
""").df().sort_values(["session_id", "timestamp", "turn_number"]).reset_index(drop=True)
c["位置"] = c.groupby("session_id").cumcount() + 1
rt = con.sql(f"""select tool_call_id, {', '.join(f'"{x}"' for x in LAB)}
                 from 'data/derived/reason_types.parquet' where tool_call_id is not null""").df()
rt = rt.drop_duplicates("tool_call_id")
d = c.merge(rt, on="tool_call_id", how="inner")
for x in LAB:
    d[x] = d[x].fillna(False).astype(bool)
d["序盤"] = d.位置 <= 32
print(f"ラベルのある止め {len(d):,}・人 {d.user_id.nunique():,}")
print(f"  file_edit {int((d.action=='file_edit').sum()):,}"
      f"(序盤 {int(((d.action=='file_edit') & d.序盤).sum()):,})")


def boot(df, f, B=2000):
    us = df.user_id.unique()
    idx = {u: g.index.values for u, g in df.groupby("user_id")}
    out = []
    for _ in range(B):
        pick = RNG.choice(us, len(us), replace=True)
        out.append(f(df.loc[np.concatenate([idx[u] for u in pick])]))
    return np.array(out, dtype=float)


rows = []
for tag, sub in [("file_edit", d[d.action == "file_edit"]), ("すべての行為", d)]:
    a, b = sub[sub.序盤], sub[~sub.序盤]
    if len(a) < 20 or len(b) < 20:
        continue
    obs = (a[LAB].mean() - b[LAB].mean()) * 100
    n1 = len(a)
    mx = []
    for _ in range(2000):
        pr = RNG.permutation(len(sub))
        v = sub[LAB].values[pr]
        mx.append(np.abs((v[:n1].mean(0) - v[n1:].mean(0)) * 100).max())
    mx = np.array(mx)
    for x in LAB:
        f = lambda s, xx=x: (s[s.序盤][xx].mean() - s[~s.序盤][xx].mean()) * 100 \
            if s.序盤.any() and (~s.序盤).any() else np.nan
        bs = boot(sub, f)
        rows.append({"母集団": tag, "ラベル": x, "序盤(%)": round(a[x].mean() * 100, 1),
                     "後半(%)": round(b[x].mean() * 100, 1), "差(pt)": round(float(obs[x]), 1),
                     "95%下": round(float(np.nanpercentile(bs, 2.5)), 1),
                     "95%上": round(float(np.nanpercentile(bs, 97.5)), 1),
                     "まとめて見たときの p": round(float((mx >= abs(obs[x])).mean()), 3)})
t = pd.DataFrame(rows)
t.to_csv("data/derived/early_edit_content.csv", index=False)
for tag in t.母集団.unique():
    sub = t[t.母集団 == tag].sort_values("差(pt)", ascending=False)
    n1 = int(((d.action == "file_edit") & d.序盤).sum()) if tag == "file_edit" else int(d.序盤.sum())
    n0 = int((d.action == "file_edit").sum() - n1) if tag == "file_edit" else int((~d.序盤).sum())
    print(f"\n== {tag}: 序盤(1-32 本目、{n1} 件)対 後半({n0} 件)==")
    print(sub[["ラベル", "序盤(%)", "後半(%)", "差(pt)", "95%下", "95%上", "まとめて見たときの p"]].to_string(index=False))

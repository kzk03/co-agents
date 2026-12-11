"""2026-12-10: 黙って止めたのは、何をしているときか。

なぜ
  主張 117・118 で「割り込みの約半分は黙って止め、あとからも理由を言わない」と分かった。
  では**何を止めているのか**。
    長く走る行為(実行・テスト・サブエージェント)に偏る → 「暴走を止めた」型で、中身の判断ではない
    編集や commit に偏る                                → 「成果物への判断」型
    言葉つきと変わらない                                → 黙るかどうかは行為で決まらない
  主張 109(書けない止めの中身は成果物への判断が最多)と突き合わせられる。

やったこと
  単位は中断(`turn_interrupts` の呼び出しに結びつくもの 2,938 件)。
  `action` の分布を、黙って止めた(中身なし)と 言葉つきで止めた で比べる。
  区間は人を単位の bootstrap 2,000 回・seed 0(session から user_id を引く)。
  **行為を一度にたくさん見るので**、行為をまたいだ最大統計量の並べ替え検定(2,000 回)も出す。

出力
  data/derived/silent_what_action.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/silent_what_action.py(約 2 分)
"""
import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)

it = con.sql("""select session_id, action, "中身なし" nn from 'data/derived/turn_interrupts.parquet'
                where t_call is not null and action is not null""").df()
it["黙って"] = it.nn.fillna(False).astype(bool)
u = con.sql("""select session_id, any_value(user_id) user_id from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and user_id is not null group by session_id""").df()
d = it.merge(u, on="session_id", how="inner")
print(f"中断 {len(d):,}(黙って {int(d.黙って.sum()):,}・言葉つき {int((~d.黙って).sum()):,})・人 {d.user_id.nunique():,}")

top = d.action.value_counts().head(10).index.tolist()
d["act"] = np.where(d.action.isin(top), d.action, "そのほか")
ACTS = top + ["そのほか"]


def shares(df):
    return pd.crosstab(df.黙って, df.act, normalize="index").reindex(columns=ACTS).fillna(0) * 100


pt = shares(d)
us = d.user_id.unique()
idx = {x: g.index.values for x, g in d.groupby("user_id")}
acc = []
for _ in range(2000):
    pick = RNG.choice(us, len(us), replace=True)
    sub = d.loc[np.concatenate([idx[x] for x in pick])].reset_index(drop=True)
    v = shares(sub)
    acc.append(v.reindex([False, True]).values if v.shape[0] == 2 else np.full((2, len(ACTS)), np.nan))
acc = np.array(acc, dtype=float)

rows = []
for i, g in enumerate([False, True]):
    for j, a in enumerate(ACTS):
        rows.append({"群": "黙って止めた" if g else "言葉つきで止めた", "行為": a,
                     "件数": int(((d.黙って == g) & (d.act == a)).sum()),
                     "割合(%)": round(float(pt.loc[g, a]), 1),
                     "95%下": round(float(np.nanpercentile(acc[:, i, j], 2.5)), 1),
                     "95%上": round(float(np.nanpercentile(acc[:, i, j], 97.5)), 1),
                     "MDE": round(2.8 * float(np.nanstd(acc[:, i, j])), 1)})
t = pd.DataFrame(rows)
t.to_csv("data/derived/silent_what_action.csv", index=False)
print("\n== 止めた行為の分布(%)==")
print(pt.round(1).rename(index={True: "黙って止めた", False: "言葉つきで止めた"}).to_string())

obs = (pt.loc[True] - pt.loc[False])
n1 = int(d.黙って.sum())
mx = []
for _ in range(2000):
    pr = RNG.permutation(len(d))
    sa = d.act.values[pr]
    v1 = pd.Series(sa[:n1]).value_counts(normalize=True).reindex(ACTS).fillna(0) * 100
    v0 = pd.Series(sa[n1:]).value_counts(normalize=True).reindex(ACTS).fillna(0) * 100
    mx.append(np.abs((v1 - v0).values).max())
mx = np.array(mx)
res = pd.DataFrame({"行為": ACTS, "差(黙って−言葉つき, pt)": obs.values.round(1)})
res["まとめて見たときの p"] = [round(float((mx >= abs(v)).mean()), 3) for v in obs.values]
res.to_csv("data/derived/silent_what_action_diff.csv", index=False)
print("\n== 差と、まとめて見たときの検定 ==")
print(res.sort_values("差(黙って−言葉つき, pt)", ascending=False).to_string(index=False))

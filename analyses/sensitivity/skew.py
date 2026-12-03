"""C5(偏り): 少数の人・セッションが件数を占めていて、行為ごとの比較が引っぱられていないかを確かめる。

1. 偏りの大きさ: 止めた場面の上位 1 人・上位 5 人・上位 1 セッションの占める割合
2. 止める頻度(1000 回あたり)を、全体で数えた場合と、1 人 1 票(人ごとの率の平均)の場合で比べる
3. 止めた後の内訳(やめさせた / 直させた / 確認してから通した)を、
   全体 / 1 人あたり 5 件まで / 1 セッションあたり 3 件まで / 件数の多い上位 5 人を除く で比べる
出力: data/derived/skew_*.csv
実行: docker compose run --rm -T app python analyses/sensitivity/skew.py
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import group  # noqa: E402

LABS = ["やめさせた", "確認してから通した", "直させた"]
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & v.label_k3.isin(LABS)].copy()
v["grp"] = v.act.map(group)

# 1. 偏りの大きさ
uc = v.user_id.value_counts()
sc = v.session_id.value_counts()
print(f"止めた場面 {len(v)} 件、{v.user_id.nunique()} 人、{v.session_id.nunique()} セッション")
print(f"  上位 1 人 {uc.iloc[0] / len(v):.1%}、上位 5 人 {uc.head(5).sum() / len(v):.1%}、上位 10 人 {uc.head(10).sum() / len(v):.1%}")
print(f"  上位 1 セッション {sc.iloc[0] / len(v):.1%}、上位 10 セッション {sc.head(10).sum() / len(v):.1%}")
print(f"  1 人あたりの件数: 中央値 {uc.median():.0f}、最大 {uc.max()}")

# 2. 止める頻度: 全体 対 1 人 1 票
calls = duckdb.sql("""select user_id, action, outcome from 'data/derived/tool_calls_cond.parquet'
                      where not is_entireio and action not in ('plan_approval', 'question')""").df()
calls["grp"] = calls.action.map(group)
calls["veto"] = calls.outcome.isin(["rejected", "interrupted"]).astype(int)
pu = calls.groupby(["grp", "user_id"]).agg(n=("veto", "size"), v=("veto", "sum")).reset_index()
pu = pu[pu.n >= 20]  # 呼び出しが少ない人は率が不安定なので除く
rate = pd.DataFrame({
    "全体(‰)": calls.groupby("grp").veto.mean() * 1000,
    "1 人 1 票(‰)": pu.assign(r=pu.v / pu.n).groupby("grp").r.mean() * 1000,
    "止めたことのある人の割合": pu.assign(a=pu.v > 0).groupby("grp").a.mean(),
    "人数": pu.groupby("grp").size()})
keep = ["サブエージェントの結果待ち", "サブエージェントの起動", "commit", "push", "ネットワーク・Web", "テスト・ビルド", "実行",
        "ファイル編集", "読み取り"]
rate = rate.reindex(keep).round(2)
rate.to_csv("data/derived/skew_rate.csv")
pd.set_option("display.width", 200)
print("\n== 止める頻度: 全体で数えた場合と 1 人 1 票(その行為を 20 回以上呼んだ人)")
print(rate.to_string())

# 3. 止めた後の内訳
rng = np.random.default_rng(0)


def mix(d):
    t = pd.crosstab(d.grp, d.label_k3).reindex(columns=LABS).fillna(0)
    return (t.div(t.sum(axis=1), axis=0) * 100).round(1)


cap_u = v.sample(frac=1, random_state=0).groupby("user_id").head(5)
cap_s = v.sample(frac=1, random_state=0).groupby("session_id").head(3)
no_top = v[~v.user_id.isin(uc.head(5).index)]
rows = []
for name, d in [("全体", v), ("1 人 5 件まで", cap_u), ("1 セッション 3 件まで", cap_s), ("上位 5 人を除く", no_top)]:
    m = mix(d)
    for g in ["サブエージェントの起動", "commit", "push", "実行", "ファイル編集", "読み取り"]:
        if g in m.index:
            rows.append(dict(数え方=name, 行為=g, n=int((d.grp == g).sum()), **m.loc[g].to_dict()))
    rows.append(dict(数え方=name, 行為="(全体)", n=len(d),
                     **(d.label_k3.value_counts(normalize=True) * 100).round(1).reindex(LABS).to_dict()))
res = pd.DataFrame(rows)
res.to_csv("data/derived/skew_mix.csv", index=False)
print("\n== 止めた後の内訳(%): 偏りをならした場合")
print(res.pivot_table(index="行為", columns="数え方", values="やめさせた").round(1).to_string())
print("\n(やめさせた の割合。行為どうしの差が、数え方を変えても同じくらい小さいかを見る)")
print(res[res.行為 == "(全体)"].to_string(index=False))

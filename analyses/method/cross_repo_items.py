"""XXX1: 行動から作った Human.md の項目は、別のプロジェクト(リポジトリ)に持ち運べるか。
同じ人が新しく使い始めたリポジトリで、前のリポジトリだけから作った項目が当たるかを見る(時期をずらした評価のリポジトリ版)。

何をするか:
  1. humanmd_method.load() のセッション × 行為の表 t に、セッションのリポジトリ(tool_calls_cond の repo_id の最頻、同数は名前順)を付ける。
  2. 人ごとに、リポジトリを最初のセッションの時刻で並べ、いちばん後に始めたリポジトリ R を「新しいリポジトリ」とする
     (リポジトリが 2 つ以上の人だけ)。
     作る側 = R を始めた時刻より前の、R 以外のリポジトリのセッション。確かめる側 = R のセッション。
  3. 項目は behavior_items(作る側, X=0.8, M=5)。当たりの決まりは humanmd_eval と同じ(人がやる h2 ≥ 0.8、聞いてから h2 ≥ 0.5、
     任せる h2 ≤ 0.2。h2 = 確かめる側でその行為が起きたセッションのうち人が持った割合、条件 main・master は main のセッションだけ)。
  4. 比べる基準: 多数派(作る側の全員の行為ごとの h が 0.5 以上なら「聞いてから」扱いで人が持つ、未満なら任せる、を全員に)。
     同じリポジトリの中の比べ(参考): 同じ人の R の中で前半から作った項目を後半で確かめる(R のセッションが 4 以上の人)。
  人ごとの当たりの割合の平均と、人を単位にした bootstrap(2000 回、seed 0)。
使ったデータ: humanmd_method.load() の入力(tool_calls_cond・veto_labels・ask_units・requested_v2・checkpoints・commits)。
出力: data/derived/cross_repo_items.csv(項目ごとの当たり)
再現: humanmd_method.py と同じ前提で docker compose run --rm -T app python analyses/method/cross_repo_items.py
結果(2026-12-04): リポジトリ 2 つ以上の人 90、項目 70(確かめられる 62・32 人)。前のリポジトリからの項目の当たり 49% [35, 63]、
  同じ人・行為での多数派 46% [33, 57]、新しいリポジトリの中で前半→後半 62% [46, 77](28 人)。commit は 28%(18 項目)、push 56%(27)。
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/method")
from humanmd_method import behavior_items, load  # noqa: E402

THR = {"人がやる": ("ge", 0.8), "聞いてから": ("ge", 0.5), "任せる": ("le", 0.2)}
ses, t, v = load()
rp = duckdb.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and repo_id is not null group by 1, 2)
                   select session_id, repo_id from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
ses = ses.merge(rp, on="session_id", how="inner")
t = t.merge(rp, on="session_id", how="inner")
first = ses.groupby(["user_id", "repo_id"]).st.min().reset_index().sort_values(["user_id", "st", "repo_id"], kind="stable")
multi = first.groupby("user_id").filter(lambda g: len(g) >= 2)
newest = multi.groupby("user_id").tail(1).set_index("user_id")
print("リポジトリが 2 つ以上の人:", len(newest))


def evaluate(items, test):
    out = []
    for r in items.itertuples():
        d = test[(test.user_id == r.user_id) & (test.A == r.何を)]
        if r.条件 == "main・master":
            d = d[d.main]
        if len(d) == 0:
            continue
        h2 = d.owned.mean()
        op, th = THR[r.どう確認するか]
        out.append(dict(user_id=r.user_id, act=r.何を, type=r.どう確認するか, n2=len(d), h2=h2, hit=(h2 >= th) if op == "ge" else (h2 <= th)))
    return pd.DataFrame(out)


tr_rows, te_rows, in_tr, in_te = [], [], [], []
for u, r in newest.iterrows():
    tu = t[t.user_id == u]
    tr_rows.append(tu[(tu.repo_id != r.repo_id) & (tu.st < r.st)])
    te = tu[tu.repo_id == r.repo_id]
    te_rows.append(te)
    s = te.drop_duplicates("session_id").sort_values("st")
    if len(s) >= 4:
        cut = s.st.iloc[len(s) // 2]
        in_tr.append(te[te.st < cut])
        in_te.append(te[te.st >= cut])
TR, TE = pd.concat(tr_rows), pd.concat(te_rows)
I = behavior_items(TR)
E = evaluate(I, TE).assign(method="前のリポジトリから")
# 基準: 多数派
maj = TR.groupby("A").owned.mean()
bm = pd.DataFrame([dict(user_id=u, 何を=a, 条件="—", どう確認するか="聞いてから" if maj.get(a, 0) >= 0.5 else "任せる")
                   for u in newest.index for a in maj.index])
Eb = evaluate(bm, TE).assign(method="基準: 多数派")
# 参考: 同じリポジトリの中の前半 → 後半
Ii = behavior_items(pd.concat(in_tr)) if in_tr else pd.DataFrame()
Ei = evaluate(Ii, pd.concat(in_te)).assign(method="(参考)新しいリポジトリの中で前半→後半") if len(Ii) else pd.DataFrame()
A = pd.concat([E, Eb, Ei], ignore_index=True)
A.to_csv("data/derived/cross_repo_items.csv", index=False)
rng = np.random.default_rng(0)
print("項目の数(作る側):", len(I), " 型:", I["どう確認するか"].value_counts().to_dict())
for m, g in A.groupby("method", sort=False):
    pu = g.groupby("user_id").hit.mean().to_numpy()
    bs = [rng.choice(pu, len(pu)).mean() for _ in range(2000)]
    print(f"{m}: 項目 {len(g)}・人 {len(pu)}  当たり(人の平均){pu.mean() * 100:.0f}% [{np.percentile(bs, 2.5) * 100:.0f}, {np.percentile(bs, 97.5) * 100:.0f}]"
          f"  項目単位 {g.hit.mean() * 100:.0f}%")
    if m == "前のリポジトリから":
        print("   型ごと:", g.groupby("type").hit.agg(["size", "mean"]).round(2).to_dict("index"))
        print("   行為ごと:", g.groupby("act").hit.agg(["size", "mean"]).round(2).to_dict("index"))

# 同じ (人, 行為) の上で比べる: 前のリポジトリから項目が立った (人, 行為) だけで多数派の基準を確かめる
keys = set(zip(E.user_id, E.act))
Eb2 = Eb[[k in keys for k in zip(Eb.user_id, Eb.act)]]
pu = Eb2.groupby("user_id").hit.mean().to_numpy()
bs = [rng.choice(pu, len(pu)).mean() for _ in range(2000)]
print(f"基準: 多数派(項目と同じ人・行為だけ): 項目 {len(Eb2)}・人 {len(pu)}  当たり {pu.mean() * 100:.0f}% [{np.percentile(bs, 2.5) * 100:.0f}, {np.percentile(bs, 97.5) * 100:.0f}]")

# ---- 2026-12-04 追加(件数を増やす確かめ): いちばん後のリポジトリだけでなく、2 つ目以降のすべてのリポジトリ R について、
# R を始める前の別のリポジトリから作った項目を R で確かめる(人 × R ごと)。人の平均は、人の中で項目をまとめた当たり。
allr = []
for u, g in multi.groupby("user_id"):
    tu = t[t.user_id == u]
    for r in g.iloc[1:].itertuples():
        it_r = behavior_items(tu[(tu.repo_id != r.repo_id) & (tu.st < r.st)])
        if len(it_r) == 0:
            continue
        e = evaluate(it_r, tu[tu.repo_id == r.repo_id])
        if len(e):
            allr.append(e.assign(repo=r.repo_id))
        b = bm[(bm.user_id == u)]
        eb = evaluate(b, tu[tu.repo_id == r.repo_id])
        if len(e) and len(eb):
            k = set(zip(e.user_id, e.act))
            allr.append(eb[[x in k for x in zip(eb.user_id, eb.act)]].assign(repo=r.repo_id, method="基準"))
X = pd.concat(allr, ignore_index=True)
X["method"] = X["method"].fillna("前のリポジトリから(全部の後のリポジトリ)") if "method" in X else "前のリポジトリから(全部の後のリポジトリ)"
X.to_csv("data/derived/cross_repo_items_all.csv", index=False)
for m, g in X.groupby("method"):
    pu = g.groupby("user_id").hit.mean().to_numpy()
    bs = [rng.choice(pu, len(pu)).mean() for _ in range(2000)]
    print(f"[全部の後のリポジトリ] {m}: 項目 {len(g)}・人 {len(pu)}・(人, リポジトリ) {g.groupby(['user_id', 'repo']).ngroups}  当たり {pu.mean() * 100:.0f}% [{np.percentile(bs, 2.5) * 100:.0f}, {np.percentile(bs, 97.5) * 100:.0f}]")
    if not m.startswith("基準"):
        print("   行為ごと:", g.groupby("act").hit.agg(["size", "mean"]).round(2).to_dict("index"))

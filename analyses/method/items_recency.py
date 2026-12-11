"""BBB2: YYY1・XXX1(慣れで手放す・プロジェクトで切り替わる)を項目の作り方に入れると、後半の当たりは上がるか。

何をするか(分け方は humanmd_method.split の人ごとの真ん中、評価の決まりは humanmd_eval と同じ: 人がやる h2 ≥ 0.8、聞いてから ≥ 0.5、任せる ≤ 0.2):
  A 今の作り方     : 前半のすべての場面から behavior_items(X 0.8、M 5)。後半のすべての場面で確かめる。
  B 最近だけ       : 前半の、人×行為ごとの最後の 5 場面だけから(M 3)。後半のすべての場面で確かめる。
  C リポジトリごと : 人×リポジトリごとに前半の場面から項目(M 5)を作り、後半の同じリポジトリの場面で確かめる。
  D C + 最近だけ   : C を人×リポジトリ×行為の最後の 5 場面(M 3)で。
  当たりは人ごとの平均と人を単位の bootstrap(2000 回、seed 0)。項目の数・確かめられた人・行為ごとの当たりも出す。
  A と B・C・D は確かめる場面の数が違うので、同じ (人, 行為) に項目がある組だけでも比べる(A 対 C)。
使ったデータ: humanmd_method.load() の入力、tool_calls_cond(リポジトリ。最頻、同数は名前順)。
出力: data/derived/items_recency.csv(項目ごとの当たり)
再現: humanmd_method.py と同じ前提で docker compose run --rm -T app python analyses/method/items_recency.py
結果(2026-12-04): A 61% [55, 67](365 項目・182 人)、B 62% [57, 67](497・237 人)、C 61% [55, 67](372・175)、D 62% [56, 67](512・225)。
  同じ (人, 行為) で A 64% 対 C 62%。当たりは変わらず、最近だけ(B・D)は同じ当たりで項目のある人が 3 割増える。
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/method")
from humanmd_method import behavior_items, load, split  # noqa: E402

THR = {"人がやる": ("ge", 0.8), "聞いてから": ("ge", 0.5), "任せる": ("le", 0.2)}
ses, t, v = load()
rp = duckdb.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and repo_id is not null group by 1, 2)
                   select session_id, repo_id from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
t = t.merge(rp, on="session_id", how="left")
t["repo_id"] = t.repo_id.fillna("(不明)")
late = split(ses)
t["late"] = t.session_id.map(late).astype(bool)
t = t.sort_values(["user_id", "st", "session_id"], kind="stable")
t1, t2 = t[~t.late], t[t.late]


def hits(items, test, by_repo=False):
    out = []
    for r in items.itertuples():
        d = test[(test.user_id == r.user_id) & (test.A == r.何を)]
        if by_repo:
            d = d[d.repo_id == r.repo_id]
        if r.条件 == "main・master":
            d = d[d.main]
        if len(d) == 0:
            continue
        h2 = d.owned.mean()
        op, th = THR[r.どう確認するか]
        out.append(dict(user_id=r.user_id, repo_id=getattr(r, "repo_id", None), act=r.何を, type=r.どう確認するか, n2=len(d),
                        hit=(h2 >= th) if op == "ge" else (h2 <= th)))
    return pd.DataFrame(out)


def per_repo(t1_, M):
    parts = []
    for rp_, g in t1_.groupby("repo_id"):
        b = behavior_items(g, M=M)
        if len(b):
            parts.append(b.assign(repo_id=rp_))
    return pd.concat(parts, ignore_index=True)


recent = t1.groupby(["user_id", "A"]).tail(5)
recent_r = t1.groupby(["user_id", "repo_id", "A"]).tail(5)
R = pd.concat([hits(behavior_items(t1), t2).assign(method="A 今の作り方"),
               hits(behavior_items(recent, M=3), t2).assign(method="B 最近だけ"),
               hits(per_repo(t1, 5), t2, by_repo=True).assign(method="C リポジトリごと"),
               hits(per_repo(recent_r, 3), t2, by_repo=True).assign(method="D リポジトリごと+最近")], ignore_index=True)
R.to_csv("data/derived/items_recency.csv", index=False)
rng = np.random.default_rng(0)


def summ(g):
    pu = g.groupby("user_id").hit.mean().to_numpy()
    bs = [rng.choice(pu, len(pu)).mean() for _ in range(2000)]
    return f"項目 {len(g)}・人 {len(pu)}  当たり {pu.mean() * 100:.0f}% [{np.percentile(bs, 2.5) * 100:.0f}, {np.percentile(bs, 97.5) * 100:.0f}]  項目単位 {g.hit.mean() * 100:.0f}%"


for m, g in R.groupby("method", sort=False):
    print(m + ":", summ(g))
    print("   型ごと:", g.groupby("type").hit.agg(["size", "mean"]).round(2).to_dict("index"))
ka = set(zip(R[R.method == "A 今の作り方"].user_id, R[R.method == "A 今の作り方"].act))
kc = set(zip(R[R.method == "C リポジトリごと"].user_id, R[R.method == "C リポジトリごと"].act))
both = ka & kc
print(f"\n同じ (人, 行為) に A と C の両方の項目がある組 {len(both)}:")
for m in ["A 今の作り方", "C リポジトリごと"]:
    g = R[(R.method == m) & pd.Series([k in both for k in zip(R.user_id, R.act)])]
    print("  ", m + ":", summ(g))

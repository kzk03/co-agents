"""WWW1: 「人がやる」人がエージェントの手出しを黙って通すのは、受け入れか、後始末か。
エージェントが書いた行(debt_churn.py の書き込み単位 W、attr = agent_only)が、14 日以内に別セッションの「人だけの」commit
(c1_attr = human_only)で 30% 以上消された(churn)割合を、前半の項目の型ごとに比べる。

何をするか:
  1. 項目: humanmd_method の load() と build()(分け目 0.5、X 0.8、M 5)の method="行動"。人ごとに commit・push の型
     (人がやる / 聞いてから / 任せる / 項目なし)を決める(commit と push で別々に見る)。
  2. W の人: commits.parquet の user_id(W の sha)。後半の W だけ(W の commit 日時が、その人の後半のセッションの最初より後)。
  3. 後始末の印:
       cleanup_h = churn かつ 最初に消したコミット c1 が human_only(人が手で書き直した)
       cleanup_any = churn(だれが消したかを問わない)
       debt = debt_strict(バグ修正・取り消し)
     人ごとの割合の平均と、人を単位にした bootstrap(2000 回、seed 0)。W が 5 以上の人だけ。
使ったデータ: data/derived/debt_churn.parquet(debt_churn.py)、data/swe-chat/commits.parquet(user_id)、humanmd_method.load() の入力。
出力: data/derived/silent_cleanup.csv
再現: debt_churn.py と humanmd_method.py の前提の後に docker compose run --rm -T app python analyses/method/silent_cleanup.py
結果(2026-12-04): 後半のエージェントの書き込み 4,283(109 人)。人だけの commit で 30% 以上書き直された割合(人の平均)は 0.3〜3.5%。
  commit: 人がやる 0.5% [0.0, 1.1](11 人)・任せる 1.1% [0.0, 3.3](22 人)。push: 人がやる 3.0% [0.4, 7.0](26 人)・任せる 0.0%(12 人)。
  どれも少なく、型の間の差ははっきりしない(区間が重なる)。
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/method")
from humanmd_method import build, load  # noqa: E402

ses, t, v = load()
it, users1, late = build(ses, t, v)
B = it[it.method == "行動"]
D = pd.read_parquet("data/derived/debt_churn.parquet")
D = D[D.attr == "agent_only"].copy()
cu = duckdb.sql("select commit_sha sha, any_value(user_id) user_id from 'data/swe-chat/commits.parquet' where user_id is not null group by 1").df()
D = D.merge(cu, on="sha", how="inner")
ses2 = ses[ses.session_id.map(late).astype(bool)]
start2 = ses2.groupby("user_id").st.min()
D["st2"] = D.user_id.map(start2)
D["st2"] = pd.to_datetime(D.st2, utc=True)
D = D[D.st2.notna() & (D.date > D.st2) & D.user_id.isin(users1)].copy()
D["cleanup_h"] = D.churn & (D.c1_attr == "human_only")
print("後半のエージェントの書き込み単位:", len(D), "/ 人", D.user_id.nunique())

rng = np.random.default_rng(0)
rows = []
for act in ["commit", "push"]:
    typ = B[B.何を == act].groupby("user_id")["どう確認するか"].agg(lambda s: "人がやる" if "人がやる" in set(s) else "聞いてから" if "聞いてから" in set(s) else "任せる")
    D["type"] = D.user_id.map(typ).fillna("項目なし")
    pu = D.groupby(["type", "user_id"]).agg(n=("sha", "size"), ch=("churn", "mean"), chh=("cleanup_h", "mean"), debt=("debt_strict", "mean")).reset_index()
    pu = pu[pu.n >= 5]
    for ty, g in pu.groupby("type"):
        r = {"act": act, "type": ty, "users": len(g), "units": int(g.n.sum())}
        for c in ["ch", "chh", "debt"]:
            x = g[c].to_numpy()
            bs = [rng.choice(x, len(x)).mean() for _ in range(2000)]
            r[c] = x.mean() * 100
            r[c + "_lo"], r[c + "_hi"] = np.percentile(bs, 2.5) * 100, np.percentile(bs, 97.5) * 100
        rows.append(r)
R = pd.DataFrame(rows)
R.to_csv("data/derived/silent_cleanup.csv", index=False)
pd.set_option("display.width", 220)
print("人ごとの割合の平均(%)。ch = 別セッションで 30% 以上書き直された、chh = そのうち人だけの commit で、debt = バグ修正・取り消し")
print(R.round(1).to_string(index=False))

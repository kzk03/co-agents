"""2026-12-11: PR の場で「人のレビューが付くか」は当てられるか(チャット側との対)。

なぜ
  チャットでは、人がどこを見るかを当てる試みが一貫して弱かった
  (主張 125・127 の AUC 0.54、主張 161 のセッション単位 0.56)。
  **PR の場でも同じか**を見れば、「人の注意の向き先はどちらの媒体でも当てられない」という
  媒体をまたいだ対になる。当てられるなら、非同期の場では**仕組みで補える**ことになり、処方が分かれる。

やったこと
  AIDev の PR 361,296 本。正解は **人のレビューが 1 件以上付いたか**。
  手がかりは **PR が作られた時点で分かるもの**だけ:
    - 題の長さ・本文の長さ・本文の行数・箇条書きの数・コードブロックの数
    - エージェントの種類
    - そのリポジトリの PR の多さ(log10)
    - 作られた曜日・時刻(UTC)
  **リポジトリを held-out にした GroupKFold 5 分割**のロジスティック回帰。偽薬も出す。
  上位 X% を見せたときの拾える割合・適中率も出す(主張 161 と同じ形)。

出力
  data/derived/aidev_predict_review.csv

再現手順
  docker compose run --rm -T app python analyses/aidev/predict_review.py(約 5 分)
"""
import duckdb
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

p = con.sql("""select id, agent, title, body, created_at, repo_id from 'data/aidev/pull_request.parquet'""").df()
p["created_at"] = pd.to_datetime(p.created_at, utc=True, errors="coerce")
p = p[p.created_at.notna() & p.repo_id.notna()].copy()
rv = con.sql("""select distinct pr_id from 'data/aidev/pr_reviews.parquet'
                where lower(coalesce(user_type,'')) != 'bot'""").df()
p["正解"] = p.id.isin(set(rv.pr_id)).astype(int)
b = p.body.fillna("")
p["題の長さ"] = np.log10(1 + p.title.fillna("").str.len())
p["本文の長さ"] = np.log10(1 + b.str.len())
p["行数"] = np.log10(1 + b.str.count("\n"))
p["箇条書き"] = np.log10(1 + b.str.count(r"(?m)^\s*[-*+]\s"))
p["コード"] = b.str.count("```") / 2
p["リポジトリのPR数"] = np.log10(p.repo_id.map(p.repo_id.value_counts()))
p["曜日"] = p.created_at.dt.dayofweek
p["時刻"] = p.created_at.dt.hour
for a in sorted(p.agent.dropna().unique()):
    p[f"agent_{a}"] = (p.agent == a).astype(int)
F = (["題の長さ", "本文の長さ", "行数", "箇条書き", "コード", "リポジトリのPR数", "曜日", "時刻"]
     + [c for c in p.columns if c.startswith("agent_")])
p = p.replace([np.inf, -np.inf], np.nan).dropna(subset=F + ["正解"]).reset_index(drop=True)
print(f"== PR {len(p):,}・リポジトリ {p.repo_id.nunique():,}・人のレビューあり {int(p.正解.sum()):,}"
      f"({p.正解.mean()*100:.1f}%)==")

X, y, g = p[F].values, p.正解.values, p.repo_id.values
pred = np.zeros(len(p))
for tr, te in GroupKFold(n_splits=5).split(X, y, g):
    m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    m.fit(X[tr], y[tr])
    pred[te] = m.predict_proba(X[te])[:, 1]
auc = roc_auc_score(y, pred)
rng = np.random.default_rng(0)
pl = []
for _ in range(3):
    yy = rng.permutation(y)
    p2 = np.zeros(len(p))
    for tr, te in GroupKFold(n_splits=5).split(X, yy, g):
        m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
        m.fit(X[tr], yy[tr])
        p2[te] = m.predict_proba(X[te])[:, 1]
    pl.append(roc_auc_score(yy, p2))
print(f"\n== 全部の手がかり AUC = {auc:.4f}(偽薬 {np.mean(pl):.4f})==")
print("  参考: チャット側は 主張 125・127 で 0.54、主張 161 のセッション単位で 0.56")

print("\n== 手がかりを 1 つずつ抜いたとき ==")
for f in F[:8]:
    a = [c for c in F if c != f]
    q = np.zeros(len(p))
    for tr, te in GroupKFold(n_splits=5).split(p[a].values, y, g):
        m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
        m.fit(p[a].values[tr], y[tr])
        q[te] = m.predict_proba(p[a].values[te])[:, 1]
    print(f"  − {f}: {roc_auc_score(y, q):.4f}(落ち方 {auc - roc_auc_score(y, q):+.4f})")

print("\n== 上位 X% を見せたとき ==")
o = np.argsort(-pred)
rows = []
for q in [1, 5, 10, 20, 50]:
    k = max(1, int(len(p) * q / 100))
    sel = o[:k]
    rows.append({"見せる PR(%)": q, "本数": k, "拾える割合(%)": round(y[sel].sum() / y.sum() * 100, 1),
                 "適中率(%)": round(y[sel].mean() * 100, 1),
                 "下地の何倍": round(y[sel].mean() / y.mean(), 2)})
t = pd.DataFrame(rows)
print(t.to_string(index=False))
t["AUC"] = round(auc, 4)
t["偽薬"] = round(float(np.mean(pl)), 4)
t.to_csv(f"{OUT}/aidev_predict_review.csv", index=False)
print(f"\n{OUT}/aidev_predict_review.csv を書いた")

# ---- エージェントの種類がどれだけ効いているか ----
# 上では最初の 8 つしか抜いていない。AUC 0.66 の中身がエージェントの種類なら、
# 「どのエージェントが作った PR か」で決まっていることになり、**中身とは関係ない**。
print("\n== エージェントの種類の寄与 ==")
AG = [c for c in F if c.startswith("agent_")]
CT = [c for c in F if not c.startswith("agent_")]
for nm, cols in [("エージェントだけ", AG), ("エージェント以外だけ", CT),
                 ("中身だけ(題・本文・行数・箇条書き・コード)",
                  ["題の長さ", "本文の長さ", "行数", "箇条書き", "コード"]),
                 ("時と場所だけ(曜日・時刻・リポジトリのPR数)", ["曜日", "時刻", "リポジトリのPR数"])]:
    q = np.zeros(len(p))
    for tr, te in GroupKFold(n_splits=5).split(p[cols].values, y, g):
        m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
        m.fit(p[cols].values[tr], y[tr])
        q[te] = m.predict_proba(p[cols].values[te])[:, 1]
    print(f"  {nm}: AUC {roc_auc_score(y, q):.4f}")

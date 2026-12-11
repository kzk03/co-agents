"""2026-12-11: 人が見る単位をセッションにまとめると、適中率は上がるか(主張 160 の次)。

なぜ
  主張 160 で、呼び出しを 1 本ずつ見せる規則は**適中率がどれも 1% 未満**だと分かった。
  人の手間を考えると、1 本ずつ見せるのは現実的でない。
  **「このセッションを見てください」**なら、まとめる分だけ適中率は上がるはず。
  上がるなら、処方の形が変わる(呼び出しの通知 → セッションの札)。

やったこと
  セッションを単位にする。**最初の 32 本の呼び出しだけで分かる手がかり**を使う
  (後から分かるものを使うと、前もって札を立てられない):
    - file_edit の本数・初めて触るファイルの数・重い行為の本数
    - 確認モード(主張 108 でいちばん効く)・使った道具の種類の数
  **32 本以上あるセッション**に限る(札を立てる時点で 32 本見ている)。
  正解は **33 本目以降に止めが 1 件以上あるか**(札を立てた後に起きる止め)。
  **リポジトリではなく人を held-out にした GroupKFold 5 分割**のロジスティック回帰で順位をつけ、
  上位 X% のセッションを見せたときの **拾える割合**と**適中率**を出す。偽薬も出す。

出力
  data/derived/session_budget.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/session_budget.py(約 4 分)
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

calls = con.sql("""select session_id, user_id, tool_call_id, action, perm_mode, tool_name,
                          lower(coalesce(file_path,'')) as fp, timestamp as ts
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and timestamp is not null and user_id is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
calls = calls.sort_values(["session_id", "ts"]).reset_index(drop=True)
calls["位置"] = calls.groupby("session_id").cumcount() + 1
stop = con.sql("""select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
                  where not is_entireio and label_k3 is not null""").df()
calls["止め"] = calls.set_index(["session_id", "tool_call_id"]).index.isin(
    stop.set_index(["session_id", "tool_call_id"]).index).astype(float)
HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "delete", "pkg_install", "deploy", "publish")

n = calls.groupby("session_id").size()
keep = n[n >= 33].index
c = calls[calls.session_id.isin(keep)].copy()
head = c[c.位置 <= 32]
tail = c[c.位置 > 32]
f = head.groupby("session_id").agg(
    file_edit=("action", lambda x: (x == "file_edit").sum()),
    重い=("action", lambda x: x.isin(HEAVY).sum()),
    道具の種類=("tool_name", "nunique"),
    触ったファイル=("fp", lambda x: x[x != ""].nunique()),
)
# perm_mode が全部 null のセッションがあるので、mode() が空のときに落ちないようにする
def _mode(x):
    m = x.dropna().mode()
    return m.iat[0] if len(m) else "記録無し"
f["確認モード"] = head.groupby("session_id").perm_mode.agg(_mode)
f["人"] = head.groupby("session_id").user_id.first()
f["正解"] = (tail.groupby("session_id").止め.sum() > 0).reindex(f.index).fillna(False).astype(int)
f = f.reset_index()
for m in sorted(f.確認モード.dropna().unique()):
    f[f"モード_{m}"] = (f.確認モード == m).astype(int)
F = ["file_edit", "重い", "道具の種類", "触ったファイル"] + [c2 for c2 in f.columns if c2.startswith("モード_")]
print(f"== 33 本以上のセッション {len(f):,}・人 {f.人.nunique():,}・"
      f"33 本目以降に止めのあるもの {int(f.正解.sum()):,}({f.正解.mean()*100:.1f}%)==")

X, y, g = f[F].values, f.正解.values, f.人.values
pred = np.zeros(len(f))
for tr, te in GroupKFold(n_splits=5).split(X, y, g):
    m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))
    m.fit(X[tr], y[tr])
    pred[te] = m.predict_proba(X[te])[:, 1]
auc = roc_auc_score(y, pred)
rng = np.random.default_rng(0)
pl = []
for _ in range(5):
    yy = rng.permutation(y)
    p2 = np.zeros(len(f))
    for tr, te in GroupKFold(n_splits=5).split(X, yy, g):
        m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))
        m.fit(X[tr], yy[tr])
        p2[te] = m.predict_proba(X[te])[:, 1]
    pl.append(roc_auc_score(yy, p2))
print(f"  AUC = {auc:.4f}(偽薬 {np.mean(pl):.4f})")

print("\n== 上位 X% のセッションを見せたとき ==")
o = np.argsort(-pred)
rows = []
for q in [1, 2, 5, 10, 20, 30, 50]:
    k = max(1, int(len(f) * q / 100))
    sel = o[:k]
    rows.append({"見せるセッション(%)": q, "本数": k,
                 "拾える割合(%)": round(y[sel].sum() / y.sum() * 100, 1),
                 "適中率(%)": round(y[sel].mean() * 100, 1),
                 "何倍濃いか": round(y[sel].mean() / y.mean(), 2)})
t = pd.DataFrame(rows)
print(t.to_string(index=False))
print(f"\n  参考: 呼び出しを 1 本ずつ見せる規則の適中率は 1% 未満(主張 160)。"
      f"セッションを単位にすると下地が {f.正解.mean()*100:.1f}%")
print("\n== 手がかりを 1 つだけ使ったときの AUC ==")
for one in F:
    p1 = np.zeros(len(f))
    for tr, te in GroupKFold(n_splits=5).split(X, y, g):
        m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))
        m.fit(f[[one]].values[tr], y[tr])
        p1[te] = m.predict_proba(f[[one]].values[te])[:, 1]
    print(f"  {one}: {roc_auc_score(y, p1):.4f}")
t.to_csv(f"{OUT}/session_budget.csv", index=False)
print(f"\n{OUT}/session_budget.csv を書いた")

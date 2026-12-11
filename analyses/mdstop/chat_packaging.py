"""2026-12-11: チャットでも「包み」(文章の形)を使えば注意の向き先が当たるか(主張 168 の次)。

なぜ
  主張 168 で、PR では**中身(題と本文の長さ・行数・箇条書き・コードブロック)だけで AUC 0.641**
  まで当たると分かった。チャットの呼び出し単位は 0.54、セッション単位でも 0.56(主張 161)。
  違いは「**人に読ませるために作られた包みがあるか**」ではないか、と読んだ。
  だとすれば、チャットでも**エージェントの文章の形**を手がかりに足せば上がるはず。
  上がらなければ、違いは包みではなく**媒体そのもの**にある。

やったこと
  主張 161 と同じ枠(33 本以上のセッション・最初の 32 本だけで分かる手がかり・
  人を held-out にした GroupKFold 5 分割・正解は 33 本目以降に止めがあるか)に、
  **文章の形**の手がかりを足す(PR 側と同じ種類にそろえる):
    最初の 32 本の間の `assistant_response` について
    文字数の合計・1 件あたりの文字数・件数・箇条書きの数・コードブロックの数・疑問符の数
  足す前(主張 161)と足した後で AUC を比べる。偽薬も出す。

出力
  data/derived/chat_packaging.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/chat_packaging.py(約 5 分)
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
HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "delete", "pkg_install", "deploy", "publish")

calls = con.sql("""select session_id, user_id, tool_call_id, action, perm_mode, tool_name, timestamp as ts
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and timestamp is not null and user_id is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
calls = calls.sort_values(["session_id", "ts"]).reset_index(drop=True)
calls["位置"] = calls.groupby("session_id").cumcount() + 1
stop = con.sql("""select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
                  where not is_entireio and label_k3 is not null""").df()
calls["止め"] = calls.set_index(["session_id", "tool_call_id"]).index.isin(
    stop.set_index(["session_id", "tool_call_id"]).index).astype(float)
n = calls.groupby("session_id").size()
c = calls[calls.session_id.isin(n[n >= 33].index)].copy()
head = c[c.位置 <= 32]
tail = c[c.位置 > 32]


def _mode(x):
    m = x.dropna().mode()
    return m.iat[0] if len(m) else "記録無し"


f = head.groupby("session_id").agg(
    file_edit=("action", lambda x: (x == "file_edit").sum()),
    重い=("action", lambda x: x.isin(HEAVY).sum()),
    道具の種類=("tool_name", "nunique"),
)
f["確認モード"] = head.groupby("session_id").perm_mode.agg(_mode)
f["人"] = head.groupby("session_id").user_id.first()
f["t32"] = head.groupby("session_id").ts.max()
f["正解"] = (tail.groupby("session_id").止め.sum() > 0).reindex(f.index).fillna(False).astype(int)
f = f.reset_index()

# 文章の形(最初の 32 本の間の assistant_response)
sids = tuple(f.session_id)
ar = con.sql(f"""select session_id, timestamp as ts, content from 'data/swe-chat/conversations.parquet'
                 where session_id in {sids} and turn_type = 'assistant_response'
                   and content is not null and timestamp is not null""").df()
ar["ts"] = pd.to_datetime(ar.ts, utc=True).dt.tz_localize(None)
lim = dict(zip(f.session_id, f.t32))
ar = ar[ar.apply(lambda r: r.ts <= lim.get(r.session_id, r.ts), axis=1)]
g = ar.groupby("session_id").content.agg(
    文字の合計=lambda x: x.str.len().sum(),
    発言の数="size",
    箇条書き=lambda x: x.str.count(r"(?m)^\s*[-*+]\s").sum(),
    コード=lambda x: (x.str.count("```") / 2).sum(),
    疑問符=lambda x: x.str.count(r"\?").sum(),
)
f = f.merge(g.reset_index(), on="session_id", how="left")
for csv in ["文字の合計", "発言の数", "箇条書き", "コード", "疑問符"]:
    f[csv] = np.log10(1 + f[csv].fillna(0))
f["1件の文字"] = f.文字の合計 - f.発言の数
for m in sorted(f.確認モード.dropna().unique()):
    f[f"モード_{m}"] = (f.確認モード == m).astype(int)
BASE = ["file_edit", "重い", "道具の種類"] + [x for x in f.columns if x.startswith("モード_")]
TEXT = ["文字の合計", "発言の数", "箇条書き", "コード", "疑問符", "1件の文字"]
f = f.replace([np.inf, -np.inf], np.nan).dropna(subset=BASE + TEXT + ["正解"]).reset_index(drop=True)
print(f"== セッション {len(f):,}・人 {f.人.nunique():,}・正解 {int(f.正解.sum()):,}({f.正解.mean()*100:.1f}%)==")

y, gg = f.正解.values, f.人.values


def auc(cols, yy=None):
    Y = y if yy is None else yy
    X = f[cols].values
    pr = np.zeros(len(f))
    for tr, te in GroupKFold(n_splits=5).split(X, Y, gg):
        m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))
        m.fit(X[tr], Y[tr])
        pr[te] = m.predict_proba(X[te])[:, 1]
    return roc_auc_score(Y, pr)


rng = np.random.default_rng(0)
rows = []
for nm, cols in [("(1) 主張 161 と同じ(数だけ)", BASE),
                 ("(2) 文章の形だけ", TEXT),
                 ("(3) 両方", BASE + TEXT)]:
    a = auc(cols)
    pl = np.mean([auc(cols, rng.permutation(y)) for _ in range(3)])
    rows.append({"手がかり": nm, "AUC": round(a, 4), "偽薬": round(pl, 4)})
    print(f"  {nm}: AUC {a:.4f}(偽薬 {pl:.4f})")
t = pd.DataFrame(rows)
print("\n  参考: PR 側は 中身だけで 0.6407・全部で 0.6625(主張 168)")
t.to_csv(f"{OUT}/chat_packaging.csv", index=False)
print(f"{OUT}/chat_packaging.csv を書いた")

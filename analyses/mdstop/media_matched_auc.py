"""2026-12-11: 正解と held-out をそろえて、媒体の当てやすさを比べる(主張 169 の次)。

なぜ
  主張 168・169 で「非同期(PR)のほうが人の注意の向き先を当てやすい」と読んだが、
  **正解も held-out の単位も違う**ので向きの話に留めていた。
  そろえれば、媒体の差を正面から言える。

やったこと
  **正解をそろえる**: どちらも「**人がこの単位について何か言うか**」
    - チャット: 33 本以上のセッションで、**33 本目以降に人の発話・中断・止めが 1 つでもあるか**
    - PR: 人のレビュー(どの種類でも)が 1 件以上あるか
  **held-out をそろえる**: どちらも**人**(チャットは `user_id`、PR は作った人)で GroupKFold 5 分割。
  **手がかりの種類もそろえる**: どちらも「その単位が始まった時点で分かる、文章と構造の形」
    - チャット: 最初の 32 本の間のエージェントの発言(文字の合計・件数・1 件の文字・箇条書き・コード・疑問符)
      と 行為の数(file_edit・重い行為・道具の種類)
    - PR: 題と本文(文字数・行数・箇条書き・コード)と エージェントの種類
  偽薬(正解をシャッフル)も出す。

出力
  data/derived/media_matched_auc.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/media_matched_auc.py(約 6 分)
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


def auc(X, y, g, seed=None):
    if seed is not None:
        y = np.random.default_rng(seed).permutation(y)
    pr = np.zeros(len(y))
    for tr, te in GroupKFold(n_splits=5).split(X, y, g):
        m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))
        m.fit(X[tr], y[tr])
        pr[te] = m.predict_proba(X[te])[:, 1]
    return roc_auc_score(y, pr)


# ---------- チャット ----------
calls = con.sql("""select session_id, user_id, tool_call_id, turn_number, action, tool_name, timestamp as ts
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and timestamp is not null and user_id is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
calls = calls.sort_values(["session_id", "ts"]).reset_index(drop=True)
calls["位置"] = calls.groupby("session_id").cumcount() + 1
stop = con.sql("""select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
                  where not is_entireio and label_k3 is not null""").df()
calls["止め"] = calls.set_index(["session_id", "tool_call_id"]).index.isin(
    stop.set_index(["session_id", "tool_call_id"]).index).astype(float)
it = con.sql("""select distinct session_id, t_call from 'data/derived/turn_interrupts.parquet'
                where t_call is not null""").df()
it["turn_number"] = it.t_call.astype("int64")
it["中断"] = 1.0
n0 = len(calls)
calls = calls.merge(it[["session_id", "turn_number", "中断"]].drop_duplicates(),
                    on=["session_id", "turn_number"], how="left")
assert len(calls) == n0
calls["中断"] = calls.中断.fillna(0)
n = calls.groupby("session_id").size()
c = calls[calls.session_id.isin(n[n >= 33].index)].copy()
head, tail = c[c.位置 <= 32], c[c.位置 > 32]
up = con.sql("""select session_id, timestamp as ts from 'data/swe-chat/conversations.parquet'
                where turn_type = 'user_prompt' and timestamp is not null""").df()
up["ts"] = pd.to_datetime(up.ts, utc=True).dt.tz_localize(None)
t32 = head.groupby("session_id").ts.max()
up = up[up.session_id.isin(set(t32.index))]
up["後"] = up.ts > up.session_id.map(t32)
f = head.groupby("session_id").agg(file_edit=("action", lambda x: (x == "file_edit").sum()),
                                   重い=("action", lambda x: x.isin(HEAVY).sum()),
                                   道具の種類=("tool_name", "nunique"))
f["人"] = head.groupby("session_id").user_id.first()
y1 = ((tail.groupby("session_id")[["止め", "中断"]].sum().sum(axis=1) > 0)
      | up[up.後].groupby("session_id").size().reindex(f.index).fillna(0).gt(0))
f["正解"] = y1.reindex(f.index).fillna(False).astype(int)
f = f.reset_index()
sids = tuple(f.session_id)
ar = con.sql(f"""select session_id, timestamp as ts, content from 'data/swe-chat/conversations.parquet'
                 where session_id in {sids} and turn_type = 'assistant_response'
                   and content is not null and timestamp is not null""").df()
ar["ts"] = pd.to_datetime(ar.ts, utc=True).dt.tz_localize(None)
ar = ar[ar.ts <= ar.session_id.map(t32)]
g1 = ar.groupby("session_id").content.agg(
    文字=lambda x: x.str.len().sum(), 件数="size",
    箇条書き=lambda x: x.str.count(r"(?m)^\s*[-*+]\s").sum(),
    コード=lambda x: (x.str.count("```") / 2).sum(),
    疑問符=lambda x: x.str.count(r"\?").sum())
f = f.merge(g1.reset_index(), on="session_id", how="left")
for col in ["文字", "件数", "箇条書き", "コード", "疑問符", "file_edit", "重い", "道具の種類"]:
    f[col] = np.log10(1 + f[col].fillna(0))
f["1件の文字"] = f.文字 - f.件数
FC = ["文字", "件数", "1件の文字", "箇条書き", "コード", "疑問符", "file_edit", "重い", "道具の種類"]
f = f.replace([np.inf, -np.inf], np.nan).dropna(subset=FC + ["正解", "人"]).reset_index(drop=True)
print(f"== チャット: セッション {len(f):,}・人 {f.人.nunique():,}・正解 {f.正解.mean()*100:.1f}% ==")
a1 = auc(f[FC].values, f.正解.values, f.人.values)
p1 = np.mean([auc(f[FC].values, f.正解.values, f.人.values, seed=s) for s in range(3)])
print(f"  AUC {a1:.4f}(偽薬 {p1:.4f})")

# ---------- PR ----------
p = con.sql("""select id, agent, title, body, user_id as 作った人 from 'data/aidev/pull_request.parquet'""").df()
p = p[p.作った人.notna()].copy()
rv = con.sql("""select distinct pr_id from 'data/aidev/pr_reviews.parquet'
                where lower(coalesce(user_type,'')) != 'bot'""").df()
p["正解"] = p.id.isin(set(rv.pr_id)).astype(int)
b = p.body.fillna("")
p["文字"] = np.log10(1 + b.str.len())
p["件数"] = np.log10(1 + p.title.fillna("").str.len())
p["1件の文字"] = p.文字 - p.件数
p["箇条書き"] = np.log10(1 + b.str.count(r"(?m)^\s*[-*+]\s"))
p["コード"] = np.log10(1 + b.str.count("```") / 2)
p["疑問符"] = np.log10(1 + b.str.count(r"\?"))
for a in sorted(p.agent.dropna().unique()):
    p[f"ag_{a}"] = (p.agent == a).astype(int)
FP = ["文字", "件数", "1件の文字", "箇条書き", "コード", "疑問符"] + [x for x in p.columns if x.startswith("ag_")]
p = p.replace([np.inf, -np.inf], np.nan).dropna(subset=FP + ["正解"]).reset_index(drop=True)
print(f"\n== PR: {len(p):,}・作った人 {p.作った人.nunique():,}・正解 {p.正解.mean()*100:.1f}% ==")
a2 = auc(p[FP].values, p.正解.values, p.作った人.values)
p2 = np.mean([auc(p[FP].values, p.正解.values, p.作った人.values, seed=s) for s in range(3)])
print(f"  AUC {a2:.4f}(偽薬 {p2:.4f})")

t = pd.DataFrame([{"媒体": "同期(チャットのセッション)", "AUC": round(a1, 4), "偽薬": round(p1, 4),
                   "単位": len(f), "正解の割合(%)": round(f.正解.mean() * 100, 1)},
                  {"媒体": "非同期(PR)", "AUC": round(a2, 4), "偽薬": round(p2, 4),
                   "単位": len(p), "正解の割合(%)": round(p.正解.mean() * 100, 1)}])
print("\n== 正解も held-out もそろえた比べ ==")
print(t.to_string(index=False))
t.to_csv(f"{OUT}/media_matched_auc.csv", index=False)
print(f"\n{OUT}/media_matched_auc.csv を書いた")

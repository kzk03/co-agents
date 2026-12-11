"""2026-12-11: file_edit の止めだけ読めるのはなぜか。

なぜ
  主張 127 で、行為を固定すると瞬間の特徴だけでは AUC 0.52〜0.54 しか出ないと分かった。
  ところが **file_edit の止めだけ AUC 0.7352**(偽の対照 0.4905)と、ひとつだけ高い。
  file_edit は呼び出し 226,771 件(全体の 2 割)で止め 274 件と、いちばん大きい行為。
  **何が効いているのか**が分かれば、「人がファイル編集を止めたくなる瞬間」という具体的な形になる。

やったこと
  file_edit の呼び出しだけに絞り、主張 127 と同じ組み方(瞬間の特徴 4 列、人の中で中心化、
  人を外した 5 分割の交差検証)で:
    (1) 特徴を 1 つずつ抜いたときの AUC(どれを抜くと落ちるか)
    (2) 特徴を 1 つだけ使ったときの AUC
    (3) 係数(標準化後)
    (4) 効いている特徴の用量反応(止める率を段で見る)
  偽の対照(正解を人の中で並べ替え)も同じ形で取る。

出力
  data/derived/file_edit_why.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/file_edit_why.py(約 3 分)
"""
import duckdb
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)
READ_ACT = ("read", "read_only", "git_read", "git_history")
FEAT = ["間", "間2", "位置", "直前が読み"]

c = con.sql("""
  select session_id, user_id, timestamp, tool_call_id, turn_number, action
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and user_id is not null and timestamp is not null
""").df().sort_values(["session_id", "timestamp", "turn_number"]).reset_index(drop=True)
c["timestamp"] = pd.to_datetime(c.timestamp, utc=True)
c["前の間"] = c.groupby("session_id").timestamp.diff().dt.total_seconds()
c["2つ前の間"] = c.groupby("session_id").前の間.shift(1)
c["前の行為"] = c.groupby("session_id").action.shift(1)
c["pos"] = c.groupby("session_id").cumcount() + 1
c = c[c.前の間.notna() & (c.前の間 >= 0)].copy()
c["2つ前の間"] = c["2つ前の間"].fillna(c.前の間.median())
v = con.sql("""select distinct session_id, tool_call_id, true 止め
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null and tool_call_id is not null""").df()
n0 = len(c)
c = c.merge(v, on=["session_id", "tool_call_id"], how="left")
assert len(c) == n0
c["y"] = c.止め.fillna(False).astype(int)
c["間"] = np.log10(1 + c.前の間)
c["間2"] = np.log10(1 + c["2つ前の間"])
c["位置"] = np.log10(1 + c.pos)
c["直前が読み"] = c.前の行為.isin(READ_ACT).astype(float)

d = c[c.action == "file_edit"].reset_index(drop=True)
print(f"file_edit {len(d):,} 件・止め {int(d.y.sum()):,}({d.y.mean()*1000:.2f}permil)・人 {d.user_id.nunique():,}")


def run(cols, shuffle=False):
    y = d.y.values.copy()
    g = d.user_id.values
    if shuffle:
        for u, idx in pd.Series(np.arange(len(y))).groupby(g).groups.items():
            idx = np.array(idx)
            y[idx] = RNG.permutation(y[idx])
    X = d[cols].copy()
    X = X - X.groupby(pd.Series(g)).transform("mean")
    oof = np.zeros(len(y))
    for tr, te in GroupKFold(n_splits=5).split(X, y, g):
        m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, C=1.0))
        m.fit(X.iloc[tr], y[tr])
        oof[te] = m.predict_proba(X.iloc[te])[:, 1]
    return float(roc_auc_score(y, oof))


rows = [{"模型": "全部(4 列)", "AUC": round(run(FEAT), 4)},
        {"模型": "[偽の対照] 全部", "AUC": round(run(FEAT, True), 4)}]
for f in FEAT:
    rows.append({"模型": f"{f} を抜く", "AUC": round(run([x for x in FEAT if x != f]), 4)})
for f in FEAT:
    rows.append({"模型": f"{f} だけ", "AUC": round(run([f]), 4)})
t = pd.DataFrame(rows)
t.to_csv("data/derived/file_edit_why.csv", index=False)
print("\n== file_edit の止め: どの特徴が効いているか ==")
print(t.to_string(index=False))

X = d[FEAT] - d[FEAT].groupby(pd.Series(d.user_id.values)).transform("mean")
m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, C=1.0)).fit(X, d.y)
print("\n== 係数(標準化後)==")
print(pd.Series(m[-1].coef_[0], index=FEAT).sort_values(key=abs, ascending=False).round(3).to_string())

print("\n== 効いている特徴の用量反応(止める率 permil)==")
for f, bins, labs in [("位置", [0, 1, 1.5, 2, 2.5, 9], ["1-10", "10-32", "32-100", "100-316", "316+"]),
                      ("間", [-0.01, 0.78, 1.5, 2.1, 2.8, 9], ["0-5 秒", "5-30", "30-120", "120-600", "600+"])]:
    d["seg"] = pd.cut(d[f], bins, labels=labs)
    g = d.groupby("seg", observed=True).agg(呼び出し=("y", "size"), 止め=("y", "sum"))
    g["止める率(permil)"] = (g.止め / g.呼び出し * 1000).round(2)
    print(f"\n{f}:")
    print(g.to_string())

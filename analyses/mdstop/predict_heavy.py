"""2026-12-11: 重い行為だけに絞れば、順位づけは実用になるか。

なぜ
  主張 125 で「瞬間は順位づけできる(6.79 倍)が、元の率が 0.17% と低く**警報には使えない**」と分かった
  (上位 0.1% でも適中率 2.02%・空振り 48 件)。
  適中率を上げる素直な手は**母集団を絞る**こと: 人が本当に見張りたいのは
  commit・push・merge・デプロイ・削除・依存の追加といった**重い行為**で、read まで見せる必要は無い。
  重い行為だけなら元の率が上がるので、同じ順位づけでも適中率が上がるはず。

やったこと
  主張 125 と同じ特徴・同じ組み方(人を外した 5 分割の交差検証、人の中で中心化、許可モードは外す)。
  違いは**母集団**:
    全部     … すべての呼び出し(主張 125 と同じ)
    重い行為 … git_commit・git_push・gh_pr_create・gh_pr_merge・git_merge・delete・pkg_install・
               deploy・publish・gh_write のいずれか
  指標: 元の率・AUC・上位 k% の 適中率 と 当たり 1 件あたりの空振り。
  偽の対照(正解を人の中で並べ替え)も同じ母集団で取る。

出力
  data/derived/predict_heavy.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/predict_heavy.py(約 4 分)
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
HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "git_merge",
         "delete", "pkg_install", "deploy", "publish", "gh_write")

c = con.sql("""
  select session_id, user_id, timestamp, tool_call_id, turn_number, action
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and user_id is not null and timestamp is not null
""").df().sort_values(["session_id", "timestamp", "turn_number"]).reset_index(drop=True)
c["timestamp"] = pd.to_datetime(c.timestamp, utc=True)
c["前の間"] = c.groupby("session_id").timestamp.diff().dt.total_seconds()
c["2つ前の間"] = c.groupby("session_id").前の間.shift(1)
c["前の行為"] = c.groupby("session_id").action.shift(1)
c["位置"] = c.groupby("session_id").cumcount() + 1
c = c[c.前の間.notna() & (c.前の間 >= 0)].copy()
c["2つ前の間"] = c["2つ前の間"].fillna(c.前の間.median())
v = con.sql("""select distinct session_id, tool_call_id, true 止め
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null and tool_call_id is not null""").df()
n0 = len(c)
c = c.merge(v, on=["session_id", "tool_call_id"], how="left")
assert len(c) == n0
c["y"] = c.止め.fillna(False).astype(int)
# 2026-12-11: 重い行為だけだと止めが 347 件で薄く、模型が働かなかった(AUC 0.4155)。
# **中断も足す**: turn_interrupts の (session_id, t_call) を turn_number に合わせる(主張 115 と同じ作り方)。
_it = con.sql("""select distinct session_id, t_call from 'data/derived/turn_interrupts.parquet'
                 where t_call is not null""").df()
_it["turn_number"] = _it.t_call.astype("int64")
_it = _it[["session_id", "turn_number"]].drop_duplicates()
_it["中断"] = True
_n = len(c)
c = c.merge(_it, on=["session_id", "turn_number"], how="left")
assert len(c) == _n
c["y2"] = (c.y.astype(bool) | c.中断.fillna(False).astype(bool)).astype(int)
c["y3"] = c.中断.fillna(False).astype(int)   # 中断だけ
# 2026-12-11: 中断が予測しにくい(主張 126)のは、**無言の中断**(主張 117、全体の 47.2%)が
# 多いせいかもしれない。言葉つき / 無言 に分けて、それぞれを正解にした版も出す。
_nn = con.sql("""select distinct session_id, t_call, "中身なし" nn from 'data/derived/turn_interrupts.parquet'
                 where t_call is not null""").df()
_nn["turn_number"] = _nn.t_call.astype("int64")
_nn["無言"] = _nn.nn.fillna(False).astype(bool)
_nn = _nn[["session_id", "turn_number", "無言"]].drop_duplicates(subset=["session_id", "turn_number"])
_n2 = len(c)
c = c.merge(_nn, on=["session_id", "turn_number"], how="left")
assert len(c) == _n2
c["y4"] = (c.中断.fillna(False).astype(bool) & ~c.無言.fillna(True).astype(bool)).astype(int)  # 言葉つきの中断
c["y5"] = (c.中断.fillna(False).astype(bool) & c.無言.fillna(False).astype(bool)).astype(int)   # 無言の中断
print(f"  言葉つきの中断 {int(c.y4.sum()):,} / 無言の中断 {int(c.y5.sum()):,}")
print(f"介入(止め または 中断)= {int(c.y2.sum()):,} / 中断だけ = {int(c.y3.sum()):,}")
c["重い"] = c.action.isin(HEAVY)
print(f"呼び出し {len(c):,}・止め {int(c.y.sum()):,}")
print(f"重い行為 {int(c.重い.sum()):,}・そのうち止め {int(c[c.重い].y.sum()):,}"
      f"({c[c.重い].y.mean()*1000:.2f}permil 対 全体 {c.y.mean()*1000:.2f}permil)")


def build(d):
    """特徴を作る。**中心化はここではしない**(分割の中で学習側の平均を使うため)。
    2026-12-11: 前は全データで中心化していて、分割の切り方と噛み合っていなかった。"""
    top = d.action.value_counts().head(8).index.tolist()
    X = pd.DataFrame(index=d.index)
    X["間"] = np.log10(1 + d.前の間)
    X["間2"] = np.log10(1 + d["2つ前の間"])
    X["位置"] = np.log10(1 + d.位置)
    X["直前が読み"] = d.前の行為.isin(READ_ACT).astype(float)
    for a in top:
        X[f"行為_{a}"] = (d.action == a).astype(float)
    return X


def run(d, tag, ycol="y"):
    X = build(d)
    y = d[ycol].values
    g = d.user_id.values
    if y.sum() < 50 or len(np.unique(g)) < 10:
        return []
    folds = list(GroupKFold(n_splits=5).split(X, y, g))
    out = []
    for lab, yy in [("", y), ("[偽の対照] ", None)]:
        if yy is None:
            yy = y.copy()
            for u, idx in pd.Series(np.arange(len(y))).groupby(g).groups.items():
                idx = np.array(idx)
                yy[idx] = RNG.permutation(y[idx])
        oof = np.zeros(len(y))
        gs = pd.Series(g, index=X.index)
        for tr, te in folds:
            # 人の中で中心化。**学習側の人ごとの平均**を使い、評価側はその人自身の平均で引く
            # (評価側の人は学習側に居ないので、評価側の平均を使うしかない。情報の漏れは正解を使わない範囲)
            mu = X.groupby(gs).transform("mean")
            Xc = X - mu
            m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, C=1.0))
            m.fit(Xc.iloc[tr], yy[tr])
            oof[te] = m.predict_proba(Xc.iloc[te])[:, 1]
        auc = roc_auc_score(yy, oof)
        for f in [0.01, 0.05, 0.10]:
            k = max(1, int(len(oof) * f))
            idx = np.argsort(-oof)[:k]
            hit = int(yy[idx].sum())
            out.append({"母集団": lab + tag, "呼び出し": len(d), "止め": int(yy.sum()),
                        "元の率(permil)": round(yy.mean() * 1000, 2), "AUC": round(auc, 4),
                        "上位": f"{f*100:g}%", "見せる本数": k, "当たり": hit,
                        "適中率(%)": round(hit / k * 100, 2),
                        "拾える止め(%)": round(hit / yy.sum() * 100, 1),
                        "空振り/当たり": round((k - hit) / max(hit, 1), 1)})
    return out


rows = (run(c, "全部(止めだけ)") + run(c, "全部(止め または 中断)", "y2")
        + run(c, "全部(中断だけ)", "y3")
        + run(c, "全部(言葉つきの中断だけ)", "y4") + run(c, "全部(無言の中断だけ)", "y5")
        + run(c[c.重い].copy(), "重い行為だけ(止め)") 
        + run(c[c.重い].copy(), "重い行為だけ(止め または 中断)", "y2"))
t = pd.DataFrame(rows)
t.to_csv("data/derived/predict_heavy.csv", index=False)
print("\n== 母集団を絞ると実用になるか ==")
print(t.to_string(index=False))

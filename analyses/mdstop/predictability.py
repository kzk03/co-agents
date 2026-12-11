"""2026-12-11: 人の介入はどこまで先読みできるか(予測可能性の上限)。

なぜ
  ここまでの結論は「md には書けない(主張 105)・書いても効かない(主張 100・101・122・123)」という
  **否定の形**ばかり。査読者は「では何ができるのか」と聞く。
  **規則として書けなくても、いつ人が割り込みたくなるかを順位づけできる**なら、それが出口になる
  (「規則を書かせる」のではなく「その瞬間を見せる」)。
  主張 112・115 で「間」が効くと分かったので、それを含む**安い特徴だけ**でどこまで行けるかを測る。

やったこと
  単位は呼び出し(entireio を除く、補っていない user_id、時刻のあるもの)。
  正解は「人に止められたか」(veto_labels の label_k3 つき)。全体の 0.17%。
  特徴は **md も中身も使わない、どの環境でも取れるものだけ**:
    log10(1+直前の間の秒)・log10(1+2 つ前の間の秒)
    行為の種類(上位 10 を one-hot、残りは「そのほか」)
    許可モード(自動系 / 確認系 / 不明)
    セッション内の位置 log10(1+何本目か)
    直前が読み系の行為だったか
  模型はロジスティック回帰(標準化 + L2)。
  **人を外した交差検証**(GroupKFold、user_id で 5 分割)で、同じ人が学習と評価に跨がらないようにする。
  指標: AUC、**上位 1% / 5% に止めが何倍集まるか(lift)**、上位 1% を拾ったときの再現率。
  比べる相手:
    ベースライン A: 行為の種類だけ
    ベースライン B: 直前の間だけ
    偽の対照: 正解を人の中で並べ替えた版(AUC が 0.5 付近に落ちることを確かめる)

出力
  data/derived/predictability.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/predictability.py(約 6 分)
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
AUTO = ("bypassPermissions", "auto", "acceptEdits", "dontAsk")

c = con.sql("""
  select session_id, user_id, timestamp, tool_call_id, turn_number, action, perm_mode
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
assert len(c) == n0, (len(c), n0)
c["y"] = c.止め.fillna(False).astype(int)
print(f"呼び出し {len(c):,}・止め {int(c.y.sum()):,}({c.y.mean()*100:.3f}%)・人 {c.user_id.nunique():,}")

TOP = c.action.value_counts().head(10).index.tolist()
X = pd.DataFrame(index=c.index)
X["間"] = np.log10(1 + c.前の間)
X["間2"] = np.log10(1 + c["2つ前の間"])
X["位置"] = np.log10(1 + c.位置)
X["直前が読み"] = c.前の行為.isin(READ_ACT).astype(float)
X["自動系"] = c.perm_mode.isin(AUTO).astype(float)
X["確認系"] = c.perm_mode.isin(("default", "plan")).astype(float)
for a in TOP:
    X[f"行為_{a}"] = (c.action == a).astype(float)
ACT_COLS = [f"行為_{a}" for a in TOP]
print(f"特徴 {X.shape[1]} 列")

# 2026-12-11: 偽の対照が 0.5426 に留まるのは、許可モードや行為の構成が**人ごとに固定**で、
# 人の止めやすさを読めてしまうため。**瞬間だけ**の版を作る:
#   (a) 許可モードを外す(人・セッションの属性)
#   (b) 残りの特徴を**人の中で中心化**(各人の平均を引く)→ 人の違いが消える
Xw = X.drop(columns=["自動系", "確認系"]).copy()
Xw = Xw - Xw.groupby(c.user_id.values).transform("mean")
WCOLS = list(Xw.columns)

MODELS = {
    "全部": list(X.columns),
    "[ベースライン A] 行為だけ": ACT_COLS,
    "[ベースライン B] 直前の間だけ": ["間"],
    "行為 + 間": ACT_COLS + ["間"],
}
y = c.y.values
g = c.user_id.values
gkf = GroupKFold(n_splits=5)
folds = list(gkf.split(X, y, g))


def lift(yt, p, frac):
    k = max(1, int(len(p) * frac))
    idx = np.argsort(-p)[:k]
    return float(yt[idx].mean() / yt.mean()), float(yt[idx].sum() / yt.sum())


def topk_detail(yt, p, frac):
    """上位 k% を見せたときの、見せる本数・当たり・適中率・空振り 1 件あたりの当たり。"""
    k = max(1, int(len(p) * frac))
    idx = np.argsort(-p)[:k]
    hit = int(yt[idx].sum())
    prec = hit / k
    return {"見せる本数": k, "当たり": hit, "適中率(%)": round(prec * 100, 2),
            "当たり 1 件あたりの空振り": round((k - hit) / max(hit, 1), 1)}


rows = []
for name, cols in MODELS.items():
    oof = np.zeros(len(y))
    for tr, te in folds:
        m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, C=1.0))
        m.fit(X.iloc[tr][cols], y[tr])
        oof[te] = m.predict_proba(X.iloc[te][cols])[:, 1]
    auc = roc_auc_score(y, oof)
    l1, r1 = lift(y, oof, 0.01)
    l5, r5 = lift(y, oof, 0.05)
    rows.append({"模型": name, "特徴": len(cols), "AUC": round(auc, 4),
                 "上位 1% の lift": round(l1, 2), "上位 1% で拾える止め(%)": round(r1 * 100, 1),
                 "上位 5% の lift": round(l5, 2), "上位 5% で拾える止め(%)": round(r5 * 100, 1)})
    print(f"  {name}: AUC {auc:.4f} / 上位1% lift {l1:.2f}")

# 瞬間だけの版(人の属性を外し、人の中で中心化)。偽の対照も同じ特徴で取る。
for nm, Xu in [("瞬間だけ(人の中で中心化)", Xw)]:
    for lab, yy in [("", y), ("[偽の対照] ", None)]:
        if yy is None:
            yy = y.copy()
            for u, idx in pd.Series(np.arange(len(y))).groupby(g).groups.items():
                idx = np.array(idx)
                yy[idx] = RNG.permutation(y[idx])
        oo = np.zeros(len(y))
        for tr, te in folds:
            mm = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, C=1.0))
            mm.fit(Xu.iloc[tr], yy[tr])
            oo[te] = mm.predict_proba(Xu.iloc[te])[:, 1]
        au = roc_auc_score(yy, oo)
        l1, r1 = lift(yy, oo, 0.01)
        l5, r5 = lift(yy, oo, 0.05)
        rows.append({"模型": lab + nm, "特徴": Xu.shape[1], "AUC": round(au, 4),
                     "上位 1% の lift": round(l1, 2), "上位 1% で拾える止め(%)": round(r1 * 100, 1),
                     "上位 5% の lift": round(l5, 2), "上位 5% で拾える止め(%)": round(r5 * 100, 1)})
        print(f"  {lab}{nm}: AUC {au:.4f} / 上位1% lift {l1:.2f}")

# 偽の対照: 正解を人の中で並べ替える(人ごとの止めの数は保つ)
yp = y.copy()
for u, idx in pd.Series(np.arange(len(y))).groupby(g).groups.items():
    idx = np.array(idx)
    yp[idx] = RNG.permutation(y[idx])
oof = np.zeros(len(y))
for tr, te in folds:
    m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, C=1.0))
    m.fit(X.iloc[tr], yp[tr])
    oof[te] = m.predict_proba(X.iloc[te])[:, 1]
auc = roc_auc_score(yp, oof)
l1, r1 = lift(yp, oof, 0.01)
rows.append({"模型": "[偽の対照] 正解を人の中で並べ替え", "特徴": X.shape[1], "AUC": round(auc, 4),
             "上位 1% の lift": round(l1, 2), "上位 1% で拾える止め(%)": round(r1 * 100, 1),
             "上位 5% の lift": np.nan, "上位 5% で拾える止め(%)": np.nan})
print(f"  偽の対照: AUC {auc:.4f} / 上位1% lift {l1:.2f}")

# 較正と、上位 k% を見せたときの実用上の数字(本命の「瞬間だけ」の模型で)
oofw = np.zeros(len(y))
for tr, te in folds:
    mm = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, C=1.0))
    mm.fit(Xw.iloc[tr], y[tr])
    oofw[te] = mm.predict_proba(Xw.iloc[te])[:, 1]
print("\n== 上位 k% を見せたときの実用上の数字(瞬間だけの模型)==")
det = []
for f in [0.001, 0.005, 0.01, 0.05, 0.10]:
    d = topk_detail(y, oofw, f)
    d["上位"] = f"{f*100:g}%"
    d["拾える止め(%)"] = round(d["当たり"] / y.sum() * 100, 1)
    det.append(d)
dt = pd.DataFrame(det)[["上位", "見せる本数", "当たり", "拾える止め(%)", "適中率(%)", "当たり 1 件あたりの空振り"]]
dt.to_csv("data/derived/predictability_topk.csv", index=False)
print(dt.to_string(index=False))

print("\n== 較正(予測確率の十分位ごとの、予測 対 実際)==")
q = pd.qcut(oofw, 10, labels=False, duplicates="drop")
cal = pd.DataFrame({"予測(permil)": pd.Series(oofw).groupby(q).mean() * 1000,
                    "実際(permil)": pd.Series(y).groupby(q).mean() * 1000,
                    "件数": pd.Series(y).groupby(q).size()}).round(2)
cal.index.name = "十分位"
cal.to_csv("data/derived/predictability_calib.csv")
print(cal.to_string())

t = pd.DataFrame(rows)
t.to_csv("data/derived/predictability.csv", index=False)
print("\n== 介入はどこまで先読みできるか(人を外した 5 分割の交差検証)==")
print(t.to_string(index=False))

m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, C=1.0))
m.fit(X, y)
co = pd.Series(m[-1].coef_[0], index=X.columns).sort_values(key=abs, ascending=False)
print("\n== 係数(標準化後、絶対値の大きい順)==")
print(co.head(12).round(3).to_string())

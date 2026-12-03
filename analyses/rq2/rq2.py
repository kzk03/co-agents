"""RQ2: 止めた時点で見える手がかりだけで、その後の行動(やめさせたか直させたか)を当てられるか。

正解: veto_labels.parquet の label_k3(やめさせた 対 直させた。確認してから通したと除外は外す)。人の判定も LLM も使わない。
手がかり(止めた時点で見えるものだけ。その後の行動は使わない):
  struct : 行為の大分類、権限モード、理由の文があるか、頼まれたか、自律の深さ、並行の拒否か
  lexicon: 理由の文(拒否の理由、無ければ次の人の発話)に、決まった語があるか(待つ・止める系 / 代わり・直す系 / 問い)
  text   : 理由の文の文字 n-gram(2〜4)の TF-IDF
  all    : struct + lexicon + text
評価: (a) ユーザーで分けた 5 分割の交差検証、(b) 時間で分けた検証(〜4 月で学習、5 月〜で評価)。AUC と macro-F1。
出力: data/derived/rq2_results.csv、rq2_top_terms.csv、docs/figs/paper/rq2_auc.png
実行: docker compose run --rm -T -e MPLCONFIGDIR=/tmp/mpl app python analyses/rq2/rq2.py
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import OneHotEncoder

sys.path.insert(0, "lib")
from plotstyle import BLUE, GRAY, INK2, ORANGE, AQUA, group, plt  # noqa: E402

K = 3
SEED = 3
B = 500
SPLIT = "2026-05"
OUT = Path("docs/figs/paper")
rng = np.random.default_rng(SEED)

# 語の一覧(2026-12-01 に、評価の前に固定)
LEX = {
    "lx_wait": r"\b(wait|hold on|hold off|not yet|stop|don'?t|do not|no+\b|never|pause|let me|i'?ll do|myself|later)\b"
               r"|まだ|待って|まって|止め|やめ|しないで|しなくて|自分で|後で|あとで",
    "lx_instead": r"\b(instead|rather|use|should|actually|wrong|fix|change|rename|but|need to|make sure|first)\b"
                  r"|代わり|ではなく|じゃなく|違う|修正|直して|変えて|先に|まず",
    "lx_question": r"\?|？|\b(why|what|how|is this|are we)\b|なぜ|なんで|どうして",
    "lx_ok": r"\b(ok|okay|looks good|lgtm|continue|go ahead|proceed|yes)\b|続けて|進めて|ok|いいよ|大丈夫",
}
LEX_RE = {k: re.compile(v, re.I) for k, v in LEX.items()}

d = pd.read_parquet("data/derived/veto_labels.parquet")
d = d[~d.is_entireio.fillna(False)]
d = d[d[f"label_k{K}"].isin(["やめさせた", "直させた"])].copy()
d["y"] = (d[f"label_k{K}"] == "やめさせた").astype(int)
d["grp"] = d.act.map(group)
d["mode"] = d.perm_mode.fillna("記録なし")
d["req"] = d.requested.astype("boolean").fillna(False).astype(str)
d["depth_s"] = d.depth.fillna("nan").astype(str)
d["batch"] = (d.n_batch > 1).astype(str)
d["fb"] = d.has_fb.astype(str)
d["text"] = d.reason_text.fillna("").astype(str).str.slice(0, 1000)
d["text_len"] = np.log1p(d.text.str.len())
for k, rx in LEX_RE.items():
    d[k] = d.text.map(lambda s: int(bool(rx.search(s))))
print(f"単位: {len(d)}(やめさせた {d.y.sum()}、直させた {len(d) - d.y.sum()})、人 {d.user_id.nunique()}")
print("語の一覧ごとのやめさせたの割合(%):")
for k in LEX:
    print(f"  {k:12s} あり {100 * d[d[k] == 1].y.mean():.1f}%(n={int(d[k].sum())})  なし {100 * d[d[k] == 0].y.mean():.1f}%")

CAT = ["grp", "mode", "req", "depth_s", "batch", "fb"]


def featurize(tr, te, kind):
    mats_tr, mats_te = [], []
    if kind in ("struct", "all"):
        oh = OneHotEncoder(handle_unknown="ignore", min_frequency=5).fit(tr[CAT])
        mats_tr.append(oh.transform(tr[CAT]))
        mats_te.append(oh.transform(te[CAT]))
    if kind in ("lexicon", "all"):
        cols = list(LEX) + ["text_len"]
        mats_tr.append(csr_matrix(tr[cols].to_numpy(float)))
        mats_te.append(csr_matrix(te[cols].to_numpy(float)))
    if kind in ("text", "all"):
        tf = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), min_df=3, sublinear_tf=True, max_features=30000)
        mats_tr.append(tf.fit_transform(tr.text))
        mats_te.append(tf.transform(te.text))
    return hstack(mats_tr).tocsr(), hstack(mats_te).tocsr()


def fit_predict(tr, te, kind):
    Xtr, Xte = featurize(tr, te, kind)
    m = LogisticRegression(C=1.0, class_weight="balanced", max_iter=2000).fit(Xtr, tr.y)
    return m.predict_proba(Xte)[:, 1]


KINDS = ["struct", "lexicon", "text", "all"]
rows = []
# (a) ユーザーで分けた交差検証
gkf = GroupKFold(n_splits=5)
for kind in KINDS:
    p = np.zeros(len(d))
    for itr, ite in gkf.split(d, d.y, d.user_id):
        p[ite] = fit_predict(d.iloc[itr], d.iloc[ite], kind)
    d[f"p_cv_{kind}"] = p
    rows.append(dict(eval="user_cv", kind=kind, n=len(d), auc=roc_auc_score(d.y, p),
                     f1=f1_score(d.y, p > 0.5, average="macro")))
# (b) 時間で分けた検証
tr, te = d[d.month < SPLIT], d[d.month >= SPLIT].copy()
users = te.user_id.unique()
idx = {u: np.flatnonzero(te.user_id.to_numpy() == u) for u in users}
for kind in KINDS:
    p = fit_predict(tr, te, kind)
    te[f"p_{kind}"] = p
    bs = []
    for _ in range(B):
        ii = np.concatenate([idx[u] for u in rng.choice(users, len(users))])
        if te.y.iloc[ii].nunique() == 2:
            bs.append(roc_auc_score(te.y.iloc[ii], p[ii]))
    rows.append(dict(eval="temporal", kind=kind, n=len(te), auc=roc_auc_score(te.y, p),
                     auc_lo=np.percentile(bs, 2.5), auc_hi=np.percentile(bs, 97.5),
                     f1=f1_score(te.y, p > 0.5, average="macro")))
res = pd.DataFrame(rows)
res.to_csv("data/derived/rq2_results.csv", index=False)
print(f"\n前の期間 {len(tr)} 件で学習、後の期間 {len(te)} 件で評価")
print(res.round(3).to_string(index=False))

# やめさせたを示す語、修正を示す語(全体で学習した text のモデルの係数の上位)
tf = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), min_df=5, sublinear_tf=True, max_features=30000)
X = tf.fit_transform(d.text)
m = LogisticRegression(C=1.0, class_weight="balanced", max_iter=2000).fit(X, d.y)
coef = pd.Series(m.coef_[0], index=tf.get_feature_names_out()).sort_values()
top = pd.DataFrame({"直させた寄り": coef.head(30).index, "修正_coef": coef.head(30).round(2).values,
                    "やめさせた寄り": coef.tail(30).index[::-1], "やめさせた_coef": coef.tail(30).round(2).values[::-1]})
top.to_csv("data/derived/rq2_top_terms.csv", index=False)
print("\n文字 n-gram の上位(やめさせた寄り / 直させた寄り):")
print(top.head(20).to_string(index=False))

# 図
fig, ax = plt.subplots(figsize=(6.5, 3.2))
NAMES = {"struct": "構造(行為・モードなど)", "lexicon": "決まった語", "text": "理由の文(n-gram)", "all": "すべて"}
t = res[res["eval"] == "temporal"].set_index("kind").reindex(KINDS)
c = res[res["eval"] == "user_cv"].set_index("kind").reindex(KINDS)
y = np.arange(len(KINDS))
ax.barh(y + 0.18, t.auc, height=0.34, color=BLUE, label="時間で分けた検証")
ax.errorbar(t.auc, y + 0.18, xerr=[t.auc - t.auc_lo, t.auc_hi - t.auc], fmt="none", ecolor=INK2, lw=1)
ax.barh(y - 0.18, c.auc, height=0.34, color=AQUA, label="ユーザーで分けた交差検証")
ax.axvline(0.5, color=GRAY, ls="--", lw=1)
ax.set_yticks(y, [NAMES[k] for k in KINDS])
ax.set_xlim(0.4, 0.85)
ax.set_xlabel("AUC(やめさせた 対 直させた)")
ax.set_title("止めた時点の手がかりで、その後の行動を当てられるか")
ax.legend(frameon=False, fontsize=8.5, loc="lower right")
ax.grid(axis="y", visible=False)
fig.savefig(OUT / "rq2_auc.png")
print("\n図:", OUT / "rq2_auc.png")

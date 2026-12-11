"""2026-12-12: 言葉で言った規則は、言葉の側から見て守られているか(主張 176 の言葉版)。

なぜ
  `docs/research/direction_rules_live_in_chat.md` の「次にやること (3)」。
  主張 176(行動から見た持ち越し)は、消えたトークンを人の言葉と結びつけると
  1 件ずつの妥当性が低かった(16 件中 1〜2 件だけが本物)。
  言葉の側(人が規則の形で止めた後、同じ人・同じリポジトリで、似た理由文の止めがまた
  出るか)なら、何と何を比べているかがはっきりする。再び似た理由で止められるなら、
  エージェントは前の規則を守れていないことになる。

やったこと
  `said_rules_all.py` と同じ「規則の形」の印(主張 177・178)で、理由文のある止めから
  規則の形の止め 248 件を取り出す。同じ人×同じリポジトリで 2 件以上あるもの(49 組・187 件)
  について、時刻順に並べた**隣り合う対**(規則を言った → その次に規則の形でまた止めた)の
  理由文どうしの類似度を 2 通りで測る:
    (a) TF-IDF コサイン類似度(英数字 2 文字以上のトークン、文字 n-gram は使わない)
    (b) 変わった文字数の比(主張 171 の教訓 —— 一致率は長い文字列で鈍いので、
        短い理由文向けに単語集合の Jaccard も出す)
  偶然の水準は、**同じ組の中の対はそのまま**、人をシャッフルして作った偽の「隣り合う対」
  (対を人の間で割り直す。主張 157・172 と同じ型。200 回・seed 0)と比べる。
  上位の類似対を読んで、本当に同じ話をしているかを確かめる(audit 用)。

出力
  data/derived/rule_said_again.csv              組ごとの最大類似度・本物と偶然の比較
  data/derived/audit_samples/rule_said_again.tsv  類似度上位 20 件(読む用)

再現手順
  docker compose run --rm -T app python analyses/decision/rule_said_again.py(約 1 分)
"""
import os
import re

import duckdb
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

OUT = "data/derived"
os.makedirs(f"{OUT}/audit_samples", exist_ok=True)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

PASTE = re.compile(r"teammate-message|tool exec_command result|^\s*(?:#|```|/\w+\b)", re.M)
RULE = re.compile(r"(?i)\b(?:don'?t|do not|never|always|should|must|instead of|rather than)\b"
                  r"|使わ|使って|してから|ではなく|必ず|いつも|やめ")

v = con.sql("""select session_id, user_id, repo_id, ts, act, reason_text
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null
                 and length(coalesce(reason_text,'')) >= 10""").df()
v = v[(v.reason_text.str.len() < 300) & (~v.reason_text.str.match(r"\s*[#`]"))
      & (~v.reason_text.str.contains(PASTE, regex=True))].copy()
v["規則の形"] = v.reason_text.str.contains(RULE, regex=True)
v["ts"] = pd.to_datetime(v.ts, utc=True).dt.tz_localize(None)
r = v[v.規則の形].copy().sort_values(["user_id", "repo_id", "ts"]).reset_index(drop=True)
print(f"== 規則の形の止め {len(r):,} 件・人 {r.user_id.nunique():,}・リポジトリ {r.repo_id.nunique():,} ==")

# 踏んだ落とし穴 5(同じ決定の重複)と同じ処理: 同じ人×同じリポジトリで、直前と理由文が
# 一致し(= エージェントが同じコマンドを出し直して同じように止められた)、5 分以内のものは
# 1 つの決定にまとめる(最初の 1 件だけ残す)。
r["_text"] = r.reason_text.map(lambda x: " ".join(str(x).split()))
r["_prev_same"] = (r.groupby(["user_id", "repo_id"])["_text"].shift(1) == r._text) & \
    (r.groupby(["user_id", "repo_id"])["ts"].diff().dt.total_seconds().abs() < 300)
n_before = len(r)
r = r[~r._prev_same].drop(columns=["_text", "_prev_same"]).reset_index(drop=True)
print(f"  同じ決定の重複(5 分以内の同一理由文)を除くと {n_before:,} → {len(r):,} 件")

cnt = r.groupby(["user_id", "repo_id"]).size()
keep = cnt[cnt >= 2].index
e = r[r.set_index(["user_id", "repo_id"]).index.isin(keep)].copy()
print(f"  同じ人×リポジトリで 2 件以上: {len(keep):,} 組・{len(e):,} 件")


def pair_sims(df):
    """グループ(人×リポジトリ)ごとに時刻順の隣り合う対の類似度を出す。df は既に時刻順。"""
    texts = df.reason_text.map(lambda x: " ".join(str(x).split())).tolist()
    if len(texts) < 2:
        return []
    vec = TfidfVectorizer(token_pattern=r"[A-Za-z0-9_./-]{2,}").fit(texts)
    X = vec.transform(texts)
    sims = []
    for i in range(len(texts) - 1):
        s = float(cosine_similarity(X[i], X[i + 1])[0, 0])
        sims.append((df.iloc[i].ts, df.iloc[i + 1].ts, texts[i], texts[i + 1], s))
    return sims


rows = []
for (u, rp), g in e.groupby(["user_id", "repo_id"]):
    g = g.sort_values("ts")
    for ts1, ts2, t1, t2, s in pair_sims(g):
        rows.append({"user_id": u, "repo_id": rp, "ts1": ts1, "ts2": ts2,
                     "理由文1": t1, "理由文2": t2, "類似度": s})
pairs = pd.DataFrame(rows)
real_mean = pairs.類似度.mean()
print(f"\n== 隣り合う対(同じ人×同じリポジトリ)の理由文コサイン類似度 {len(pairs)} 対 ==")
print(f"  本物の平均類似度: {real_mean:.4f}")

# 偶然の水準: 人×リポジトリの割り当てをシャッフルして、同じ「隣り合う対の数」をでっち上げる
rng = np.random.default_rng(0)
all_texts = e.reason_text.map(lambda x: " ".join(str(x).split())).tolist()
vec_all = TfidfVectorizer(token_pattern=r"[A-Za-z0-9_./-]{2,}").fit(all_texts)
X_all = vec_all.transform(all_texts)
n_pairs = len(pairs)
sh_means = []
idx = np.arange(len(e))
for _ in range(200):
    a = rng.choice(idx, size=n_pairs, replace=True)
    b = rng.choice(idx, size=n_pairs, replace=True)
    s = np.asarray(cosine_similarity(X_all[a], X_all[b]).diagonal())
    sh_means.append(float(s.mean()))
sh_mean = float(np.mean(sh_means))
lo, hi = np.percentile(sh_means, [2.5, 97.5])
print(f"  偶然の水準(無作為に組んだ対・200 回): {sh_mean:.4f} [{lo:.4f}, {hi:.4f}]")
print(f"  差(本物 − 偶然): {real_mean - sh_mean:+.4f}")

# 閾値を変えて「再び似た理由で止められた」割合も出す(記述として)
for th in (0.3, 0.5):
    real_rate = (pairs.類似度 >= th).mean()
    sh_rate = np.mean([np.mean(
        cosine_similarity(X_all[rng.choice(idx, n_pairs, replace=True)],
                           X_all[rng.choice(idx, n_pairs, replace=True)]).diagonal() >= th)
        for _ in range(50)])
    print(f"  類似度 >= {th} の割合: 本物 {real_rate*100:.1f}% 対 偶然 {sh_rate*100:.1f}%")

pairs.sort_values("類似度", ascending=False).to_csv(f"{OUT}/rule_said_again.csv", index=False)
a = pairs.sort_values("類似度", ascending=False).head(20).copy()
a["理由文1"] = a.理由文1.str.slice(0, 150)
a["理由文2"] = a.理由文2.str.slice(0, 150)
a["判定(同じ話か/別の話か)"] = ""
a.to_csv(f"{OUT}/audit_samples/rule_said_again.tsv", sep="\t", index=False)
print(f"\n{OUT}/rule_said_again.csv と 読む用 20 件({OUT}/audit_samples/rule_said_again.tsv)を書いた")

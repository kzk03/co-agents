"""2026-12-12: 言葉で言った規則の持続性を、同じセッション内/あとのセッションで分けて測る(主張 183 の次)。

なぜ
  主張 183(`rule_said_again.py`)は、規則の形の止めの隣り合う対の理由文の類似度を
  「同じ人×同じリポジトリ」でまとめて測り、本物 0.101 対 偶然 0.044(差 +0.057)と出た。
  しかし主張 176(行動版の持続性)は、同じセッションの中(−19.7pt)とあとのセッション
  (−6.9pt)で効きの大きさが約 3 倍違うと示していた。183 はこの切り分けをしていない。
  同じ切り分けを言葉の側にも当てれば、176 と直接比べられる形になり、
  「言葉の側の持続性は、同じセッション内のほうが強いか」を答えられる。

やったこと
  `rule_said_again.py` と同じ前処理(規則の形の止め・5 分以内の同一理由文の重複除去)をして、
  同じ人×同じリポジトリの隣り合う対を、**同じセッション ID かどうか**で 2 群に分け、
  それぞれ理由文の TF-IDF コサイン類似度の平均を、偶然の水準(同じ群の中で対を無作為に
  組み直す。200 回・seed 0)と比べる。

出力
  data/derived/rule_said_again_session_split.csv

再現手順
  docker compose run --rm -T app python analyses/decision/rule_said_again_session_split.py(約 1 分)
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

# 主張 183 と同じ重複除去(5 分以内の同一理由文)
r["_text"] = r.reason_text.map(lambda x: " ".join(str(x).split()))
r["_prev_same"] = (r.groupby(["user_id", "repo_id"])["_text"].shift(1) == r._text) & \
    (r.groupby(["user_id", "repo_id"])["ts"].diff().dt.total_seconds().abs() < 300)
r = r[~r._prev_same].drop(columns=["_prev_same"]).reset_index(drop=True)
print(f"== 規則の形の止め(重複除く) {len(r):,} 件 ==")

cnt = r.groupby(["user_id", "repo_id"]).size()
keep = cnt[cnt >= 2].index
e = r[r.set_index(["user_id", "repo_id"]).index.isin(keep)].copy()
print(f"  同じ人×リポジトリで 2 件以上: {len(keep):,} 組・{len(e):,} 件")

rows = []
for (u, rp), g in e.groupby(["user_id", "repo_id"]):
    g = g.sort_values("ts")
    texts = g._text.tolist()
    sids = g.session_id.tolist()
    if len(texts) < 2:
        continue
    vec = TfidfVectorizer(token_pattern=r"[A-Za-z0-9_./-]{2,}").fit(texts)
    X = vec.transform(texts)
    for i in range(len(texts) - 1):
        s = float(cosine_similarity(X[i], X[i + 1])[0, 0])
        same_session = sids[i] == sids[i + 1]
        rows.append({"user_id": u, "repo_id": rp, "同じセッション": same_session, "類似度": s})
pairs = pd.DataFrame(rows)
print(f"\n== 隣り合う対 {len(pairs)} 件(同じセッション {pairs.同じセッション.sum()}・"
      f"あとのセッション {(~pairs.同じセッション).sum()}) ==")

all_texts = e._text.tolist()
vec_all = TfidfVectorizer(token_pattern=r"[A-Za-z0-9_./-]{2,}").fit(all_texts)
X_all = vec_all.transform(all_texts)
rng = np.random.default_rng(0)
idx = np.arange(len(e))

out_rows = []
for label, sub in [("同じセッション", pairs[pairs.同じセッション]), ("あとのセッション", pairs[~pairs.同じセッション])]:
    n = len(sub)
    if n == 0:
        print(f"  {label}: 0 件(スキップ)")
        continue
    real_mean = sub.類似度.mean()
    sh_means = []
    for _ in range(200):
        a = rng.choice(idx, size=n, replace=True)
        b = rng.choice(idx, size=n, replace=True)
        s = np.asarray(cosine_similarity(X_all[a], X_all[b]).diagonal())
        sh_means.append(float(s.mean()))
    sh_mean = float(np.mean(sh_means))
    lo, hi = np.percentile(sh_means, [2.5, 97.5])
    print(f"  {label}({n} 件): 本物 {real_mean:.4f} 対 偶然 {sh_mean:.4f} [{lo:.4f}, {hi:.4f}]"
          f"(差 {real_mean - sh_mean:+.4f})")
    out_rows.append({"群": label, "件数": n, "本物": round(real_mean, 4), "偶然": round(sh_mean, 4),
                      "偶然95%下": round(lo, 4), "偶然95%上": round(hi, 4),
                      "差": round(real_mean - sh_mean, 4)})

pd.DataFrame(out_rows).to_csv(f"{OUT}/rule_said_again_session_split.csv", index=False)
print(f"\n{OUT}/rule_said_again_session_split.csv を書いた")

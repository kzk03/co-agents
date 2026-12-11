"""2026-12-10: 媒体が言語化を強制しても、「誰が決めるか」は言われるようになるか。

なぜ
  主張 117・118 で「チャットでの割り込みの 47.2% は一文字も書かれず、あとからも理由は言われない」と分かった。
  だがこれは**チャットという媒体**のせいかもしれない。Esc を押すだけで止められるので、書かなくて済む。
  **PR のレビュー**は違う: 変更を求めるには**必ず文を書く**。媒体が言語化を強制する。
  そこで同じ印で比べる:
    PR でも「誰が決めるか」の言い回しが稀なら → 言語化されないのは媒体のせいではなく、**中身がそうではない**
    PR では多いなら                          → チャットの沈黙は媒体の問題で、PR を見れば判断が取れる

やったこと
  印は `analyses/aidev/review_reasons.py` の `DEC`(決定権の言い回し)をそのまま使う。
    myself / I'll do|handle|fix|merge / manually / not yet / wait / hold / don't merge / no need /
    not needed / close this / won't merge / we don't want
  **AIDev 側**は既に計算済み(`data/derived/aidev_review_reasons.csv`)。ここでは計算し直さず写す。
  **SWE-chat 側**は同じ列が空なので、ここで埋める:
    止めた理由の文(`veto_labels` の `reason_text`、10 文字以上)に DEC が当たる割合。
    PR のレビューは必ず文があるので、**文のある止めだけ**に絞って比べる(媒体の差を揃える)。
  あわせて「そもそも文が無い割合」も出す(PR では 0、チャットでは主張 117 の 47.2%)。
  区間は人を単位の bootstrap 2,000 回・seed 0。MDE も出す。

出力
  data/derived/dec_across_media.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/dec_across_media.py(約 1 分)
"""
import re

import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)

# 元の印(review_reasons.py の DEC)。相づちの wait / hold を含むので精度が低い。
DEC_RAW = re.compile(r"(?i)\b(myself|i'?ll (do|handle|fix|merge)|manually|not yet|wait|hold|don'?t merge|do not merge|no need|unnecessary|"
                     r"not needed|close this|won'?t merge|we don'?t want)\b")
# 2026-12-10: 元の印を SWE-chat 側で 20 件読むと **5/20(25%)**。
# 当たりの大半は「Wait, …?」「hold up」のような**相づち**で、決定権ではなかった。
# そこで**締めた印**を作り、両データセットに当て直す:
#   人が自分でやる / 人の許可を要る / 人が決める、とはっきり言っているものだけ。
DEC = re.compile(
    r"(?i)\bi'?(?:ll|  will| am going to)\s+(?:do|handle|fix|merge|commit|push|deploy|release|review|take care)\b"
    r"|\bi\s+(?:will|'ll)\s+\w+\s+(?:it|this|that)\s+myself\b"
    r"|\b(?:i|we)\s+(?:did|have|already)\b[^.]{0,30}\bmanually\b"
    r"|\bmanually\b[^.]{0,20}\b(?:i|we|myself)\b"
    r"|\b(?:do|does|did)\s+(?:it|this|that)\s+myself\b|\bi'?ll\s+\w{0,12}\s*myself\b"
    r"|\b(?:don'?t|do not|never)\s+(?:merge|push|commit|deploy|release|publish)\b"
    r"|\b(?:wait|hold)\b[^.]{0,20}\b(?:for|until)\b[^.]{0,25}\b(?:me|my|i|approval|permission|review)\b"
    r"|\b(?:ask|check with|confirm with)\s+(?:me|the user|the human)\b"
    # 2026-12-10: `(?:my|our) review` を入れていたら、AIDev 側で「see my review comments」
    # 「Here's my review!」のような**PR レビューの定型句**を大量に拾い、精度が 9/20(45%)に落ちた。
    # チャット側には無い言い回しなので、`review` だけ外す(approval / permission / sign-off は残す)。
    r"|\b(?:my|our)\s+(?:approval|permission|sign[- ]?off)\b"
    r"|\bi(?:'ll| will)?\s+(?:decide|approve)\b")

v = con.sql("""select session_id, user_id, reason_text from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null""").df()
v["文あり"] = v.reason_text.fillna("").str.len() >= 10
w = v[v.文あり].copy()
w["DEC_RAW"] = w.reason_text.map(lambda s: bool(DEC_RAW.search(str(s))))
w["DEC"] = w.reason_text.map(lambda s: bool(DEC.search(str(s))))
print(f"止め {len(v):,}(文のあるもの {len(w):,} = {len(w)/len(v)*100:.1f}%)・人 {w.user_id.nunique():,}")


def boot(df, f, B=2000):
    us = df.user_id.dropna().unique()
    idx = {u: g.index.values for u, g in df.groupby("user_id")}
    out = []
    for _ in range(B):
        pick = RNG.choice(us, len(us), replace=True)
        out.append(f(df.loc[np.concatenate([idx[u] for u in pick])]))
    o = np.array(out, dtype=float)
    return np.nanpercentile(o, 2.5), np.nanpercentile(o, 97.5), np.nanstd(o)


f = lambda x: x.DEC.mean() * 100
lo, hi, se = boot(w, f)
chat = {"場面": "SWE-chat: 止めた理由(文のあるもの)", "件数": len(w),
        "決定権の言い回し(%)": round(f(w), 1), "95%下": round(lo, 1), "95%上": round(hi, 1),
        "MDE": round(2.8 * se, 1)}
print(f"\nSWE-chat: {chat['決定権の言い回し(%)']}% [{chat['95%下']}, {chat['95%上']}]")

# AIDev 側にも**同じ締めた印**を当て直す(元の印の値は比べられないため)
rv = con.sql("""select r.pr_id, upper(r.state) st, r.body, p.state pst, p.merged_at
                from 'data/aidev/pr_reviews.parquet' r join 'data/aidev/pull_request.parquet' p on p.id = r.pr_id
                where lower(coalesce(r.user_type, '')) <> 'bot' and length(coalesce(r.body, '')) >= 10""").df()
rv["closed_unmerged"] = (rv.pst == "closed") & rv.merged_at.isna()
rows = []
for nm, sub in [("AIDev: 変更を求めた", rv[rv.st == "CHANGES_REQUESTED"]),
                ("AIDev: 閉じた PR へのレビュー", rv[rv.closed_unmerged])]:
    rows.append({"場面": nm, "件数": len(sub),
                 "決定権の言い回し(%)": round(sub.body.map(lambda x: bool(DEC.search(str(x)))).mean() * 100, 1),
                 "[元の緩い印](%)": round(sub.body.map(lambda x: bool(DEC_RAW.search(str(x)))).mean() * 100, 1)})
chat["[元の緩い印](%)"] = round(w.DEC_RAW.mean() * 100, 1)
t = pd.concat([pd.DataFrame(rows), pd.DataFrame([chat])], ignore_index=True)
t.to_csv("data/derived/dec_across_media.csv", index=False)
print("\n== 「誰が決めるか」の言い回しが出る割合(同じ印)==")
print(t.to_string(index=False))
print("\n(締めた印は両データセットにこのスクリプトで当て直した。元の緩い印の値も並べた)")
print(f"\n参考: 文が無い止めの割合 SWE-chat {100-len(w)/len(v)*100:.1f}% / PR レビューは 0%(必ず文を書く)")

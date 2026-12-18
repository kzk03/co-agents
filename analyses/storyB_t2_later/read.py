"""dump.py の 20 件を Claude が読んだ判定と、母数への戻し(2026-12-15、トラック 2)。
判定: 書かれた / 関連(同じ話題の行だが判断そのものではない)/ 名前だけ(語の偶然の一致:commit・pull・test・add など)。
再現: docker compose run --rm -T app python analyses/storyB_t2_later/read.py
"""
import numpy as np
import pandas as pd
from statsmodels.stats.proportion import proportion_confint

L = {20: "名前だけ", 123: "名前だけ", 293: "名前だけ", 541: "名前だけ", 352: "名前だけ", 136: "名前だけ", 468: "名前だけ",
     6: "関連", 208: "書かれた", 50: "名前だけ", 561: "名前だけ", 710: "名前だけ", 528: "関連", 313: "名前だけ", 172: "関連",
     699: "名前だけ", 560: "名前だけ", 72: "名前だけ", 640: "名前だけ", 409: "関連"}
NOTE = {208: "人「agent-browser の CLI を使え」→ 2 日後に md「global の agent-browser を使う(推奨)」",
        6: "人「us-central-1 に絞れ」→ md は us-east5 の設定の書き方", 528: "人「global に入れる」→ md は gitnexus のスキルの表",
        172: "人「新しいコメントに分けろ」→ md「最後のコメントは自己完結に」", 409: "人「完了まで master に merge しない」→ md「worktree で master を綺麗に保つ」"}
s = pd.read_csv("data/derived/audit_samples/storyB_t2_later20.tsv", sep="\t")
assert set(s.pid) == set(L)
s["判定"] = s.pid.map(L)
s["メモ"] = s.pid.map(NOTE).fillna("")
s.to_csv("data/derived/audit_samples/storyB_t2_later20_read.tsv", sep="\t", index=False)
X = pd.read_parquet("data/derived/storyB_t2_later.parquet")
X = X[X.user_id.notna() & (X.user_id != "")]
n_hit, n_all = int(X.p_all.sum()), len(X)
print(s.判定.value_counts().to_dict(), f"足された対 {n_hit}/{n_all}")
for lab in ["書かれた", "関連"]:
    k = (s.判定 == lab).sum()
    lo, hi = proportion_confint(k, len(s), method="wilson")
    print(f"{lab}: {k}/20 [{lo*100:.1f}, {hi*100:.1f}]% → 全判断に戻すと {k/20*n_hit/n_all*100:.1f}% [{lo*n_hit/n_all*100:.1f}, {hi*n_hit/n_all*100:.1f}]")

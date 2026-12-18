"""突き合わせの最終版の表(2026-12-14 夜): 却下のコマンドの対 485 すべてに、広げた版の突き合わせ(段 1・2・2b・3)を当てる。
B2(判断の地図、tasks_overnight.md)がそのまま読める形で出す。あわせて理由文の言語ごとの当たり方を見る(再現率の限界の確認)。

定義
  突き合わせ = prompt_corrections_lib.anchor2(段 1・2・2b)+ anchor_code(段 3)。精度・再現率は anchor_eval_test.py(確かめ用 84% / 50%)。
  言語 = 理由文に CJK(漢字・かな・ハングル)が含まれれば「CJK」、それ以外は「英語ほか」。

出力
  data/derived/triples_anchor_final.parquet(session_id・tool_call_id・user_id・repo_id・ts・norm_reason・C・R・A・
  anchor_old(言葉に出た旧の要素)・anchor_new(言葉に出た新の要素)・lang)

再現手順
  docker compose run --rm -T app python analyses/triples/judgment_sort.py   (前提)
  docker compose run --rm -T app python analyses/triples/anchor_final.py
"""
import re
import sys

import pandas as pd

sys.path.insert(0, "analyses/triples")
from prompt_corrections_lib import anchor2, anchor_code  # noqa: E402

s = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
CJK = re.compile(r"[぀-ヿ㐀-鿿가-힯]")
rows = []
for r in s.itertuples():
    a = set(anchor2(str(r.norm_reason), set(r.R), set(r.A))) | set(anchor_code(r.norm_reason, set(r.R), set(r.A)))
    rows.append({"session_id": r.session_id, "tool_call_id": r.tool_call_id, "user_id": r.user_id, "repo_id": r.repo_id, "ts": r.ts,
                 "norm_reason": r.norm_reason, "C": list(r.C), "R": list(r.R), "A": list(r.A),
                 "anchor_old": sorted(x[1:] for x in a if x.startswith("旧")), "anchor_new": sorted(x[1:] for x in a if x.startswith("新")),
                 "lang": "CJK" if CJK.search(str(r.norm_reason)) else "英語ほか"})
f = pd.DataFrame(rows)
f["hit"] = (f.anchor_old.map(len) + f.anchor_new.map(len)) > 0
f.to_parquet("data/derived/triples_anchor_final.parquet", index=False)
print(f"却下のコマンドの対 {len(f)}・人 {f.user_id.nunique()}・突き合わせに当たる {f.hit.sum()}({f.hit.mean():.1%})・人 {f[f.hit].user_id.nunique()}")
print(f"  旧だけ {(f.hit & (f.anchor_new.map(len) == 0)).sum()}・新だけ {(f.hit & (f.anchor_old.map(len) == 0)).sum()}・両方 {((f.anchor_old.map(len) > 0) & (f.anchor_new.map(len) > 0)).sum()}")
for lang, g in f.groupby("lang"):
    print(f"  {lang}: {len(g)}・当たる {g.hit.mean():.1%}")
kinds = pd.Series([v[:2] for L in f.anchor_old.tolist() + f.anchor_new.tolist() for v in L]).value_counts()
print("  当たった要素の種類:", kinds.to_dict())

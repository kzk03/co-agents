"""語の境目を CJK の文で直すと、突き合わせの当たりはどれだけ増えるか(2026-12-14 夜、B)。

なぜ
  中断の編集の取りこぼしを読んで、「tick_size不是0.1c吗」の tick_size が当たらないのを見つけた(主張 199)。
  語の境目の規則 (?<![\\w.-]) … (?![\\w-]) は、漢字・かな・ハングルも \\w と見るので、CJK の文の中に空白なしで書かれた
  英語の名前が語として当たらない。A の規則(prompt_corrections_lib.anchor)と B の規則(edit_anchor.match)の両方が同じ。
定義
  規則は変えず、理由文・発話の側で、ASCII の英数字と ASCII 以外の文字の間に空白を入れてから同じ規則を当てる。
  増えた当たり(直す前は当たらず、直した後に当たる対)を数え、全部読む。
  対象: 却下のコマンドの対 485(triples_judgment_sort、A の anchor = 段 1・2)、却下の編集の対 190、中断の編集(同じファイル・差あり)515。
出力
  data/derived/audit_samples/cjk_boundary_new.tsv
再現手順
  docker compose run --rm -T app python analyses/triples_edit/cjk_boundary.py
"""
import re
import sys

import pandas as pd

sys.path.insert(0, "analyses/triples")
sys.path.insert(0, "analyses/triples_edit")
from edit_anchor import match  # noqa: E402
from prompt_corrections_lib import anchor  # noqa: E402

SEP = re.compile(r"(?<=[^\x00-\x7f])(?=[A-Za-z0-9_`])|(?<=[A-Za-z0-9_`])(?=[^\x00-\x7f])")


def spaced(t):
    return SEP.sub(" ", str(t or ""))


assert spaced("tick_size不是0.1c吗") == "tick_size 不是 0.1c 吗"
rows = []
s = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
for r in s.itertuples():
    a0, a1 = anchor(str(r.norm_reason), set(r.R), set(r.A)), anchor(spaced(r.norm_reason), set(r.R), set(r.A))
    rows.append({"data": "却下・コマンド", "user_id": r.user_id, "before": bool(a0), "after": bool(a1), "reason": r.norm_reason,
                 "new": " ".join(sorted(set(a1) - set(a0)))})
e = pd.read_parquet("data/derived/triples_edit_anchor.parquet")
it = pd.read_parquet("data/derived/interrupt_edits.parquet")
it = it[it.same_file & it.has_diff]
for lab, df in [("却下・編集", e), ("中断・編集", it)]:
    for r in df.itertuples():
        h0 = {v for k, L in match(r.reason, list(r.removed), list(r.added)).items() if k <= 2 for v in L}
        h1 = {v for k, L in match(spaced(r.reason), list(r.removed), list(r.added)).items() if k <= 2 for v in L}
        rows.append({"data": lab, "user_id": r.user_id, "before": bool(h0), "after": bool(h1), "reason": r.reason,
                     "new": " ".join(sorted(s_ + v for s_, v in h1 - h0))})
x = pd.DataFrame(rows)
x["cjk"] = x.reason.fillna("").str.contains(r"[぀-ヿ㐀-鿿가-힯]")
g = x.groupby("data").agg(対=("before", "size"), CJK_を含む=("cjk", "sum"), 直す前=("before", "sum"), 直した後=("after", "sum"),
                          消えた=("before", lambda b: (b & ~x.loc[b.index, "after"]).sum()))
print(g.to_string())
n = x[x.after & ~x.before]
n.assign(reason=n.reason.map(lambda t: " ".join(str(t).split())[:200]))[["data", "reason", "new"]].assign(判定="").to_csv(
    "data/derived/audit_samples/cjk_boundary_new.tsv", sep="\t", index=False)
print(f"\n増えた当たり {len(n)}")
print(n.assign(reason=n.reason.map(lambda t: " ".join(str(t).split())[:110]))[["data", "reason", "new"]].to_string())

"""主張 193 の弱いところ(3): 止めた場面全体のうち、突き合わせで判断の対象が取れるのはどこまでか(漏斗、2026-12-14、A)。
コマンドの却下(triples.parquet → triples_judgment_sort.parquet)と中断(interrupt_corrections.parquet)の各段の件数・人数と、
全件に突き合わせ(段 1〜3)を当てた件数。取れた要素のうち正しいものの見込みは確かめ用 340 対の精度、取りこぼしは指す割合と再現率から。
再現: docker compose run --rm -T app python analyses/triples_spec/funnel.py"""
import sys

import pandas as pd

sys.path.insert(0, "analyses/triples_spec")
from heldout import an_of  # noqa: E402

t = pd.read_parquet("data/derived/triples.parquet")
j = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
x = pd.read_parquet("data/derived/interrupt_corrections.parquet")


def n(d):
    return f"{len(d)}(人 {d.user_id.nunique()})"


print("[却下]")
print("  確認画面で No(重複を含む)", n(t), "・重複除く", n(t[~t.dup]), "・内訳", t[~t.dup].act.value_counts().to_dict())
c = t[~t.dup & (t.act != "file_edit")]
print("  コマンド", n(c), "・理由文あり", n(c[c.has_reason]), "・通った案あり", n(c[c.has_reason & c.has_acc]))
print("  要素の差のある対(突き合わせの母数)", n(j))
j["an"] = [an_of(r.norm_reason, r.R, r.A) for r in j.itertuples()]
print("  突き合わせが出した対", n(j[j.an.map(bool)]), "・要素", int(j.an.map(len).sum()))
print("[中断]")
print("  中断の後に発話と次の Bash", n(x), "・条件 C あり", n(x[x.has_C]))
xx = x[x.has_C & ((x.R.map(len) + x.A.map(len)) > 0)].copy()
print("  条件 C あり・差あり(母数)", n(xx))
xx["an"] = [an_of(r.norm_reason, r.R, r.A) for r in xx.itertuples()]
print("  突き合わせが出した対", n(xx[xx.an.map(bool)]), "・要素", int(xx.an.map(len).sum()))
print("  条件 C なしで差あり(今は使っていない)", n(x[~x.has_C & ((x.R.map(len) + x.A.map(len)) > 0)]))
for nm, d, P in [("却下", j, 0.89), ("中断", xx, 0.63)]:
    k = int(d.an.map(len).sum())
    print(f"  {nm}: 正しい要素の見込み 約 {k * P:.0f}(出力 {k} × 精度 {P:.0%})")
nc = x[~x.has_C & ((x.R.map(len) + x.A.map(len)) > 0)].copy()
nc["an"] = [an_of(r.norm_reason, r.R, r.A) for r in nc.itertuples()]
print(f"  C なし・差あり: 突き合わせが出した対 {n(nc[nc.an.map(bool)])}・要素 {int(nc.an.map(len).sum())}")
al = pd.concat([j[["user_id", "an"]], xx[["user_id", "an"]], nc[["user_id", "an"]]])
print(f"  3 つ合わせて出した対 {n(al[al.an.map(bool)])}")

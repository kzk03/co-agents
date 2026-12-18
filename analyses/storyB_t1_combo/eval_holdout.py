"""T1-2 名前の一致 + 名前の形のゆれ + ローカル LLM の組み合わせを、新しい標本で確かめる(2026-12-15、トラック 1)。

背景: 名前の一致(突き合わせ)は精度 74%・再現率 49%、ローカル LLM は 38%・74%(確かめ用 340 対、主張 225)。
  取りこぼしの型(主張 231)から、① 名前の形のゆれ ② 意味・他の言語は LLM、の 2 段で組み合わせる。確かめ用 340 対は使いすぎたので新しい標本で評価する。
何をしたか:
  標本: これまでの開発用 60・確かめ用 340 と重ならない却下 55・中断 60(sample.py、seed 101・102、1 人 2 対まで)。
  参照: Claude が方法の出力を見る前に書いた(ref.py)。主張 193 より狭い(案全体への問い・貼り付けは空)。
  方法(dev_tune.py で開発用 60 対だけを見て凍結):
    突き合わせ = an_of(段 1・3)/ C1 = 突き合わせ ∪ 段 F(語尾・1 文字違い・前方一致)/
    C2 = C1、C1 が何も出さない対だけ LLM / C3 = 突き合わせ、何も出さない対だけ LLM / LLM 単独 / 差だけ
  指標は主張 193 と同じ(要素単位の精度・対単位の再現率・言葉が差を指さない対での空振り)、人単位 bootstrap 2,000・seed 0、突き合わせとの差。
データ: storyB_t1_holdout.parquet・storyB_t1_holdout_llm.parquet、元の R/A は triples_judgment_sort・interrupt_corrections
出力: data/derived/storyB_t1_combo_eval.tsv
再現: sample.py → dev_tune.py → llm_holdout.py(GPU)→ docker compose run --rm -T app python analyses/storyB_t1_combo/eval_holdout.py
"""
import sys
import pandas as pd
sys.path.insert(0, "analyses/triples_spec"); sys.path.insert(0, "analyses/storyB_t1_combo")
from heldout import an_of, frames  # noqa: E402
from rivals_lib import boot  # noqa: E402
from combo_lib import fuzzy  # noqa: E402
from ref import REF  # noqa: E402

OPT = ("stem", "ed1", "prefix")  # dev_tune.py で凍結
d = pd.read_parquet("data/derived/storyB_t1_holdout.parquet")
L = pd.read_parquet("data/derived/storyB_t1_holdout_llm.parquet")
assert (L.kind.values == d.kind.values).all() and (L.pos.values == d.pos.values).all()
_, s, x = frames()
src = {"却下": s, "中断": x}
an, ref = [], []
for r in d.itertuples():
    o = src[r.kind].loc[r.src_index]
    assert o.session_id == r.session_id
    a = an_of(r.norm_reason, set(o.R), set(o.A)) & set(r.df)
    an.append(a); ref.append({r.df[k - 1] for k in REF.get((r.kind, r.pos), [])})
d["ref"] = ref; d["an"] = an; d["df"] = d.df.map(set)
llm = [set(p) for p in L.pick]
c1 = [a | fuzzy(r.norm_reason, r.df, a, OPT) for a, r in zip(an, d.itertuples())]
outs = {"an": an, "C1 突き合わせ+形のゆれ": c1, "C2 C1→空なら LLM": [c if c else l for c, l in zip(c1, llm)],
        "C3 突き合わせ→空なら LLM": [a if a else l for a, l in zip(an, llm)], "LLM 単独": llm, "差だけ": list(d.df)}
print(f"新しい標本 {len(d)} 対(却下 {sum(d.kind=='却下')}・中断 {sum(d.kind=='中断')})・人 {d.user_id.nunique()}・指す対 {int(d.ref.map(bool).sum())}")
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 20)
res = []
for nm, g in [("全体", d)] + list(d.groupby("kind")):
    ix = list(g.index)
    B = boot(g.reset_index(drop=True), {k: [v[i] for i in ix] for k, v in outs.items()})
    B.insert(0, "群", nm); res.append(B)
R = pd.concat(res); print(R.to_string(index=False))
R.to_csv("data/derived/storyB_t1_combo_eval.tsv", sep="\t", index=False)
eng = ~d.norm_reason.str.contains(r"[぀-ヿ㐀-鿿가-힯Ѐ-ӿ]").values
for k, o in outs.items():
    h = [bool(set(v) & r) for v, r, e in zip(o, d.ref, eng) if r]
    he = [bool(set(v) & r) for v, r, e in zip(o, d.ref, eng) if r and e]; hn = [bool(set(v) & r) for v, r, e in zip(o, d.ref, eng) if r and not e]
    print(f"  {k}: 再現率 英語など {sum(he)}/{len(he)}・日中韓露 {sum(hn)}/{len(hn)}")

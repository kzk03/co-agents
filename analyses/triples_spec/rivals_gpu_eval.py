"""対抗馬 3・4(埋め込み・ローカル LLM)を、突き合わせ・VSM 1 位と同じ指標で比べる(2026-12-14、A)。
埋め込みの τ は開発用 60 対で F が最大になる値(1 位だけ / τ 以上を全部)。LLM は調整なし。評価は確かめ用 340 対、人単位 bootstrap 2,000・seed 0。
再現: rivals_export.py → gpu/rivals_embed.py・gpu/rivals_llm.py(GPU)→ docker compose run --rm -T app python analyses/triples_spec/rivals_gpu_eval.py"""
import glob
import json
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples_spec")
import rivals_ir as R  # noqa: E402
from rivals_lib import boot, metrics  # noqa: E402

inp = pd.read_parquet("data/derived/triples_rivals_input.parquet")
t = R.t
dv = R.dv
emb = pd.read_parquet("data/derived/triples_rivals_embed.parquet")
ES = [json.loads(s) for s in emb.scores]
Ed = [s for s, sp in zip(ES, emb.split) if sp == "dev"]; Et = [s for s, sp in zip(ES, emb.split) if sp == "test"]
assert len(Et) == len(t) and (emb[emb.split == "test"].pos.values == t.pos.values).all()
grid = np.round(np.arange(0.20, 0.90, 0.01), 2)
outs = {"an": list(t.an), "VSM 1 位": R.sel_top(R.St, 0.02)}
for nm, f in (("all", R.sel_all), ("top", R.sel_top)):
    F = [metrics(dv, f(Ed, g))["F"] for g in grid]
    g = grid[int(np.argmax(F))]
    print(f"埋め込み-{nm}: 開発 60 で τ = {g}(F {max(F):.2f})")
    outs[f"埋め込み {'1 位' if nm == 'top' else '全部'}(≥ {g})"] = f(Et, g)
for fn in sorted(glob.glob("data/derived/triples_rivals_llm_*.parquet")):
    L = pd.read_parquet(fn); Lt = L[L.split == "test"]
    assert (Lt.pos.values == t.pos.values).all()
    nm = fn.split("llm_")[1].replace(".parquet", "")
    Ld = L[L.split == "dev"]
    print(f"LLM {nm}: 開発 60 で {metrics(dv, [set(p) for p in Ld.pick])}")
    outs[f"LLM {nm}"] = [set(p) for p in Lt.pick]
    outs[f"LLM {nm} ∩ 突き合わせの対だけ"] = [set(p) if a else set() for p, a in zip(Lt.pick, t.an)]
print(f"確かめ用 340 対(人 {t.user_id.nunique()}・指す対 {int(t.ref.map(bool).sum())})")
B = boot(t, outs)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 20)
print(B.to_string(index=False))
B.to_csv("data/derived/triples_rivals_gpu.tsv", sep="\t", index=False)
# 日中韓の対(主張 205)
cjk = t.norm_reason.str.contains(r"[぀-ヿ㐀-鿿가-힯]").values
for k, o in outs.items():
    h = [bool(set(x) & r) for x, r, c in zip(o, t.ref, cjk) if c and r]
    print(f"  日中韓 {k}: 再現率 {sum(h)}/{len(h)}")

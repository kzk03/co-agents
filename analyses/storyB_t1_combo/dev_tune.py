"""T1-2 段 F の選び方を開発用 60 対(却下、主張 193 の開発用)だけで決める。F(精度と再現率の調和平均)が最大の組を凍結。
再現: docker compose run --rm -T app python analyses/storyB_t1_combo/dev_tune.py"""
import sys
import pandas as pd
sys.path.insert(0, "analyses/triples_spec"); sys.path.insert(0, "analyses/storyB_t1_combo")
from rivals_lib import dev_table, metrics  # noqa: E402
from combo_lib import fuzzy  # noqa: E402
dv = dev_table()
L = pd.read_parquet("data/derived/triples_rivals_llm_Qwen2.5-7B-Instruct.parquet"); Ld = L[L.split == "dev"]
assert (Ld.pos.values == dv.pos.values).all()
llm = [set(p) for p in Ld.pick]
an = [set(a) for a in dv.an]
rows = []
for opt in [(), ("stem",), ("stem", "ed1"), ("stem", "prefix"), ("stem", "ed1", "prefix")]:
    c1 = [a | fuzzy(r.norm_reason, r.df, a, opt) for a, r in zip(an, dv.itertuples())]
    c2 = [c if c else l for c, l in zip(c1, llm)]
    rows.append(dict(opt="+".join(opt) or "突き合わせのみ", **{f"C1_{k}": round(v, 3) for k, v in metrics(dv, c1).items()},
                     **{f"C2_{k}": round(v, 3) for k, v in metrics(dv, c2).items()}))
c3 = [a if a else l for a, l in zip(an, llm)]
print(pd.DataFrame(rows).to_string(index=False)); print("C3", {k: round(v, 3) for k, v in metrics(dv, c3).items()}, "LLM", {k: round(v, 3) for k, v in metrics(dv, llm).items()})

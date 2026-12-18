"""T1-1 の下ごしらえ: 確かめ用 340 対で、参照(人が指した要素)があるのに突き合わせが参照に当たらなかった対を書き出す。
各対に、ほかの方法(VSM 1 位・埋め込み 1 位・ローカル LLM)が参照に当たったかを付ける。
出力: data/derived/audit_samples/storyB_t1_misses.tsv(型の列 kind は手で付ける)
再現: docker compose run --rm -T app python analyses/storyB_t1_misses/dump_misses.py"""
import contextlib, glob, io, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, "analyses/triples_spec")
with contextlib.redirect_stdout(io.StringIO()):
    import rivals_ir as R  # noqa: E402  (評価表を作るために流す。出力は捨てる)
t = R.t.reset_index(drop=True)
emb = pd.read_parquet("data/derived/triples_rivals_embed.parquet")
ES = [json.loads(s) for s in emb.scores]
Ed = [s for s, sp in zip(ES, emb.split) if sp == "dev"]; Et = [s for s, sp in zip(ES, emb.split) if sp == "test"]
from rivals_lib import metrics
grid = np.round(np.arange(0.20, 0.90, 0.01), 2)
g = grid[int(np.argmax([metrics(R.dv, R.sel_top(Ed, x))["F"] for x in grid]))]
outs = {"VSM1": R.sel_top(R.St, 0.02), "EMB1": R.sel_top(Et, g)}
for fn in sorted(glob.glob("data/derived/triples_rivals_llm_*.parquet")):
    L = pd.read_parquet(fn); outs["LLM"] = [set(p) for p in L[L.split == "test"].pick]
rows = []
for i, r in t.iterrows():
    if not r.ref: continue
    if set(r.an) & r.ref: continue
    d = dict(pos=i, kind_pair=r.kind, sample=r["sample"], user_id=r.user_id, reason=str(r.norm_reason)[:400].replace("\n", " ").replace("\t", " "),
             ref=" | ".join(sorted(r.ref)), an=" | ".join(sorted(r.an)), n_diff=len(r.df))
    for k, o in outs.items(): d[k] = int(bool(o[i] & r.ref))
    d["型"] = ""
    rows.append(d)
o = pd.DataFrame(rows)
o.to_csv("data/derived/audit_samples/storyB_t1_misses.tsv", sep="\t", index=False)
print(f"参照あり {int(t.ref.map(bool).sum())} 対、突き合わせが当たらない {len(o)} 対(人 {o.user_id.nunique()})。出力なし {int((o.an=='').sum())}")
print(o.groupby("kind_pair").size()); print(o[list(outs)].mean().round(3))

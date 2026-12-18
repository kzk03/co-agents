"""T1-5 の下ごしらえ: 確かめ用 340 対の中断 160 対で、突き合わせが出したが参照に無かった要素を全部書き出す。
出力: data/derived/audit_samples/storyB_t1_intfp.tsv
再現: docker compose run --rm -T app python analyses/storyB_t1_intfp/dump.py"""
import contextlib, io, sys
import pandas as pd
sys.path.insert(0, "analyses/triples_spec")
with contextlib.redirect_stdout(io.StringIO()):
    from heldout import table  # noqa: E402
t, _, _ = table()
rows = []
for kind in ("中断", "却下"):
    g = t[t.kind == kind]
    n_out = sum(len(a) for a in g.an); n_fp = sum(len(set(a) - r) for a, r in zip(g.an, g.ref))
    print(kind, "出力", n_out, "参照に無い", n_fp)
for i, r in t[t.kind == "中断"].iterrows():
    for v in sorted(set(r.an) - r.ref):
        rows.append(dict(i=i, user_id=r.user_id, reason=str(r.norm_reason)[:300].replace("\n", " ").replace("\t", " "), el=v,
                         ref=" | ".join(sorted(r.ref)), n_an=len(r.an)))
o = pd.DataFrame(rows); o.to_csv("data/derived/audit_samples/storyB_t1_intfp.tsv", sep="\t", index=False)
for r in o.itertuples():
    print(f"[{r.Index}] {r.el} | 参照: {r.ref} | 言: {r.reason[:200]}")

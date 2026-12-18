"""T1-3 の下ごしらえ: 確かめ用 340 対のうち、参照が空で突き合わせも何も出さなかった対から 40 対(seed 103)を書き出す。
言葉と差の要素(旧/新)だけを出し、読んで「本当は差の要素を指していたか」を付ける(read.py)。
出力: data/derived/audit_samples/storyB_t1_negatives.txt・storyB_t1_negatives.parquet
再現: docker compose run --rm -T app python analyses/storyB_t1_negatives/dump.py"""
import contextlib, io, sys
import pandas as pd
sys.path.insert(0, "analyses/triples_spec")
with contextlib.redirect_stdout(io.StringIO()):
    from heldout import table  # noqa: E402
t, _, _ = table()
neg = t[(~t.ref.map(bool)) & (~t.an.map(bool))]
z = neg.sample(40, random_state=103).reset_index()
z["dfl"] = z.df.map(sorted)
z[["index", "kind", "sample", "pos", "user_id", "norm_reason", "dfl"]].to_parquet("data/derived/storyB_t1_negatives.parquet", index=False)
with open("data/derived/audit_samples/storyB_t1_negatives.txt", "w") as f:
    for i, r in z.iterrows():
        f.write(f"[{i}] {r.kind} {r.norm_reason[:400]}\n")
        for k, v in enumerate(r.dfl, 1):
            f.write(f"    {k}. {'旧' if v in set(r.R) else '新'} {v}\n")
print("参照空・出力空", len(neg), "/", len(t), "人", neg.user_id.nunique(), "→ 40 対")

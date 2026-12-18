"""T1-2 の新しい標本(2026-12-15、トラック 1)。これまでの確かめ用 340 対・開発用 60 対(heldout.frames)と重ならない対から、
却下 60(triples_judgment_sort の残り、seed 101)・中断 60(interrupt_corrections の has_C かつ差ありの残り、seed 102)を抜く。
1 人 2 対まで(並べ替えてから人ごとに先頭 2 つ)。参照を書くための一覧(言葉と差の要素、旧/新)を出す。方法の出力は出さない。
出力: data/derived/storyB_t1_holdout_pairs.csv(トラック 2 はここに入る対を読む標本から除く)、data/derived/audit_samples/storyB_t1_holdout_ref.txt
再現: docker compose run --rm -T app python analyses/storyB_t1_combo/sample.py"""
import sys
import pandas as pd
sys.path.insert(0, "analyses/triples_spec")
from heldout import frames  # noqa: E402
from prompt_corrections_lib import GENERIC  # noqa: E402

F, s, x = frames()
used_s = set(s.sample(60, random_state=0).index)
for kind, nm, z, _ in F:
    (used_s if kind == "却下" else set()).update(z.index) if kind == "却下" else None
used_x = set().union(*[set(z.index) for kind, nm, z, _ in F if kind == "中断"])
xx = x
rs = s.drop(index=list(used_s)); rx = xx.drop(index=list(used_x))

def pick(d, n, seed):
    d = d.sample(frac=1, random_state=seed)
    d = d[d.user_id.notna()].groupby("user_id", sort=False).head(2)
    return d.head(n)

a = pick(rs, 60, 101).assign(kind="却下"); b = pick(rx, 60, 102).assign(kind="中断")
rows = []
for kind, z in (("却下", a), ("中断", b)):
    for i, (ix, r) in enumerate(z.iterrows()):
        R, A = set(r.R), set(r.A)
        df = sorted(v for v in R | A if not (v.startswith("P:") and v[2:] in GENERIC))
        rows.append(dict(kind=kind, pos=i, src_index=ix, user_id=r.user_id, session_id=r.session_id, norm_reason=str(r.norm_reason),
                         old=[v for v in df if v in R], new=[v for v in df if v not in R], df=df))
d = pd.DataFrame(rows)
d = d[d.df.map(len) > 0].reset_index(drop=True)
d.to_parquet("data/derived/storyB_t1_holdout.parquet", index=False)
d[["kind", "pos", "src_index", "user_id", "session_id"]].to_csv("data/derived/storyB_t1_holdout_pairs.csv", index=False)
with open("data/derived/audit_samples/storyB_t1_holdout_ref.txt", "w") as f:
    for r in d.itertuples():
        f.write(f"[{r.kind}{r.pos}] {r.norm_reason[:500]}\n")
        for k, v in enumerate(r.df, 1):
            f.write(f"    {k}. {'旧' if v in set(r.old) else '新'} {v}\n")
print(d.groupby("kind").size().to_dict(), "人", d.user_id.nunique(), "残り 却下", len(rs), "中断", len(rx))

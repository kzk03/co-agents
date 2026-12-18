"""取れた判断は、同じセッションの後の止めでまた名前で言われるか(言い直し、2026-12-14 深夜、B)。

なぜ
  主張 201 はセッションをまたいだ言い直し(8 名前・6 人)を見た。同じセッションの中で、一度止めて与えた判断を
  後の止めでまた言うなら、判断は会話の中でも保たれていない。
定義
  判断: judgment_to_writes.py と同じ 469(ありふれた名前を除いて名前が残るもの、止めの位置つき)。
  後の止め: record_request.parquet の同じセッションの止めの発話で、turn がその判断の止めより後のもの。
  言い直し: 後の止めの言葉に、判断の名前(どれか)が語として出る。
  偽の対照: 名前を別の人の判断の名前と入れ替え、同じ後の止めで数える(100 回)。後の止めの数はそろう。
  区間は人を単位の bootstrap 2,000 回・seed 0。
出力  data/derived/audit_samples/repeat_within.tsv(言い直しの対、判定 列)
再現手順
  judgment_to_writes.py の後に docker compose run --rm -T app python analyses/triples_edit/repeat_within.py
"""
import re

import numpy as np
import pandas as pd

OUT = "data/derived"
a = pd.read_parquet(f"{OUT}/triples_judgment_map.parquet").assign(src="却下", say=lambda z: z.norm_reason)
b = pd.read_parquet(f"{OUT}/interrupt_judgment_map.parquet").assign(src="中断", say=lambda z: z.reason)
cols = ["src", "session_id", "user_id", "names", "say"]
d = pd.concat([a[cols], b[cols]], ignore_index=True)
rr = pd.read_parquet(f"{OUT}/record_request.parquet")[["session_id", "say", "turn"]].drop_duplicates(["session_id", "say"])
d = d.merge(rr, on=["session_id", "say"], how="left", validate="many_to_one").dropna(subset=["turn"])
x = d.assign(name=d.names.str.lower().str.split()).explode("name").dropna(subset=["name"])
common = set(x.groupby("name").user_id.nunique().loc[lambda s: s >= 3].index)
d["nm"] = d.names.str.lower().str.split().map(lambda L: sorted({n for n in (L or []) if n not in common and len(n.strip("-")) >= 3}))
d = d[d.nm.map(len) > 0].reset_index(drop=True)
S = {s: g for s, g in rr.groupby("session_id")}


def later(i):
    g = S[d.session_id[i]]
    return g[g.turn > d.turn[i]].say.fillna("").str.lower().tolist()


L = [later(i) for i in range(len(d))]


def hit(nm, texts):
    pats = [re.compile(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])") for n in nm]
    return [t for t in texts if any(p.search(t) for p in pats)]


d["n_later"] = [len(x) for x in L]
d["rep"] = [bool(hit(d.nm[i], L[i])) for i in range(len(d))]
d["rep_txt"] = [(hit(d.nm[i], L[i]) or [""])[0][:200] for i in range(len(d))]
h = d[d.n_later > 0].reset_index(drop=True)
Lh = [L[i] for i in d.index[d.n_later > 0]]
print(f"判断 {len(d)}・後の止めがある {len(h)}(人 {h.user_id.nunique()}、後の止めの数 中央 {h.n_later.median():.0f})")
rng = np.random.default_rng(0)
us = h.user_id.unique()
G = {u: h.rep[h.user_id == u].values.astype(float) for u in us}
bs = [np.concatenate([G[u] for u in rng.choice(us, len(us))]).mean() for _ in range(2000)]
print(f"  言い直し {h.rep.sum()} = {h.rep.mean()*100:.1f}% [{np.percentile(bs, 2.5)*100:.1f}, {np.percentile(bs, 97.5)*100:.1f}]")
fake = []
U = h.user_id.values
for it in range(100):
    r2 = np.random.default_rng(it)
    c = 0
    for i in range(len(h)):
        j = r2.integers(len(h))
        while U[j] == U[i]:
            j = r2.integers(len(h))
        c += bool(hit(h.nm[j], Lh[i]))
    fake.append(c / len(h))
print(f"  偽の対照(別の人の名前、100 回): 平均 {np.mean(fake)*100:.1f}%(範囲 {min(fake)*100:.1f}〜{max(fake)*100:.1f})")
for k, g in h.groupby("src"):
    print(f"  {k}: {g.rep.sum()}/{len(g)} = {g.rep.mean()*100:.1f}%")
q = h[h.rep]
q.assign(say=q.say.fillna("").map(lambda s: " ".join(s.split())[:200]), 名前=q.nm.map(" ".join),
         後の止め=q.rep_txt.map(lambda s: " ".join(s.split())), 判定="")[["src", "session_id", "user_id", "say", "名前", "後の止め", "判定"]].to_csv(
    f"{OUT}/audit_samples/repeat_within.tsv", sep="\t", index=False)

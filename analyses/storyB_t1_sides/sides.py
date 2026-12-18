"""T1-0 言葉が指した差の要素は、止められた案(旧)と通った案(新)のどちらにあるか。

背景: ストーリー案 B-1 のキーアイデアは「止めの言葉を、止めた前後の案の差と突き合わせる」。
  「止められた案と言葉だけで十分では」という問いに答えるため、言葉が指した要素がどちらの案に
  あったかを数える。新の側にしか無いなら、通った案を見ないとその判断は取れない。
何をしたか: triples_judgments_all(突き合わせで言葉が差の要素を指した 729 対・183 人)の an 列
  (指した要素。先頭が「旧」「新」)から、対ごとに 旧だけ / 新だけ / 両方 を付ける。
  主は「通った案がある対」(却下・通った案なし 84 対は旧しかありえないので除く)。
  区間は人単位の bootstrap 2,000 回・seed 0。user_id が空・補った値かは区別しない(この表は補った後の user_id)。
データ: data/derived/triples_judgments_all.parquet
出力: data/derived/storyB_t1_sides.csv(source ごと・全体の件数と割合、区間)
再現: docker compose run --rm -T app python analyses/storyB_t1_sides/sides.py
"""
import numpy as np, pandas as pd

d = pd.read_parquet("data/derived/triples_judgments_all.parquet")
def side(a):
    s = {x[:1] for x in a}
    if s == {"旧"}: return "旧だけ"
    if s == {"新"}: return "新だけ"
    if {"旧", "新"} <= s: return "両方"
    raise ValueError(a)
d["side"] = d.an.apply(lambda a: side(list(a)))
# 別の書き方で突き合わせ
alt = d.an.apply(lambda a: ("旧" if any(str(x).startswith("旧") for x in a) else "") + ("新" if any(str(x).startswith("新") for x in a) else ""))
assert ((alt == "旧") == (d.side == "旧だけ")).all() and ((alt == "新") == (d.side == "新だけ")).all()

rng = np.random.default_rng(0)
def boot(g, B=2000):
    users = g.user_id.unique()
    by = {u: x for u, x in g.groupby("user_id")}
    out = {k: [] for k in ["新だけ", "両方", "旧だけ", "新を含む"]}
    for _ in range(B):
        s = pd.concat([by[u] for u in rng.choice(users, len(users))])
        vc = s.side.value_counts(normalize=True)
        for k in ["新だけ", "両方", "旧だけ"]: out[k].append(vc.get(k, 0))
        out["新を含む"].append(vc.get("新だけ", 0) + vc.get("両方", 0))
    return {k: np.percentile(v, [2.5, 97.5]) for k, v in out.items()}

rows = []
acc = d[d.source != "却下・通った案なし"]
for name, g in [("通った案あり 全体", acc)] + list(acc.groupby("source")) + [("全 729", d)]:
    vc = g.side.value_counts()
    ci = boot(g)
    r = {"群": name, "対": len(g), "人": g.user_id.nunique()}
    for k in ["新だけ", "両方", "旧だけ"]:
        r[k] = int(vc.get(k, 0)); r[k + "%"] = round(100 * vc.get(k, 0) / len(g), 1)
        r[k + "_CI"] = f"[{100*ci[k][0]:.1f}, {100*ci[k][1]:.1f}]"
    r["新を含む%"] = round(100 * (vc.get("新だけ", 0) + vc.get("両方", 0)) / len(g), 1)
    r["新を含む_CI"] = f"[{100*ci['新を含む'][0]:.1f}, {100*ci['新を含む'][1]:.1f}]"
    rows.append(r)
out = pd.DataFrame(rows)
out.to_csv("data/derived/storyB_t1_sides.csv", index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
print(out.to_string(index=False))

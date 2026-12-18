"""止めた後に、人が指した名前がそのリポジトリの md に足されるか(2026-12-15、トラック 2)。

背景: 判断の大半は止めた時点の md に無い(主張 241・246)。人が止めて言った判断を、後で md に書き足しているなら「拾っている」、
  足していないなら「その場で言って終わり」。主張 180 は規則の形の止めと md の全履歴を比べたもので、止めた時刻より後・比べる相手つきでは見ていない。
何をしたか:
  判断 = storyB_t2_elsewhere の 699 対。名前は指した名前・指さなかった名前とも、止めた時点の md(storyB_t2_tree_files・blobs の md)に無いものだけ残す。
    指した名前が 1 つも残らない対は除く。
  足された = def_additions(定義ファイルに足された行、entireio 除く)で、同じリポジトリ・止めた時刻より後(30 日以内 / 期間すべて)に足された行に、
    名前が語として出る(count.py と同じ正規表現、小文字)。
  比べる相手 = 同じ対の指さなかった名前(others)で、止めた時点の md に無いもの。主張 220 と同じ、名前 1 つあたりの割合の 指した − 指さなかった。
  対の値 = 指した名前のどれかが足されたか / 指さなかった名前のどれかが足されたか(指さなかった名前がある対だけ)。
  打ち切り: 止めた後にそのリポジトリで md の行が 1 行でも足された対(md が動いた対)に絞った版も出す。
  切り口: storyB_t2_kinds の W(書けそう)/L。
  区間は人単位 bootstrap 2,000・seed 0。MDE = 2.8 × 標準誤差。足された例は 20 件まで書き出して読む。
データ: data/derived/storyB_t2_elsewhere.parquet・def_additions.parquet・storyB_t2_kinds.csv、pairs.py
出力: data/derived/storyB_t2_later.parquet・audit_samples/storyB_t2_later_hits.tsv
再現: docker compose run --rm -T app python analyses/storyB_t2_later/later.py
"""
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/storyB_t2_md_at_start")
from pairs import load_pairs  # noqa: E402

E = pd.read_parquet("data/derived/storyB_t2_elsewhere.parquet")
P = load_pairs()[["pid", "ts"]]
n0 = len(E)
E = E.merge(P, on="pid", how="left")
assert len(E) == n0
E["ts"] = pd.to_datetime(E.ts, utc=True)
D = pd.read_parquet("data/derived/def_additions.parquet", columns=["repo_id", "date", "file", "text"])
D = D[(D.repo_id != "entireio/cli") & D.repo_id.isin(E.repo_id)]
D["date"] = pd.to_datetime(D.date, utc=True)
D["low"] = D.text.fillna("").str.lower()
DB = {k: g for k, g in D.groupby("repo_id")}


def lst(x):
    return [] if x is None else str(x).split()


TF = pd.read_parquet("data/derived/storyB_t2_tree_files.parquet")
BL = pd.read_parquet("data/derived/storyB_t2_blobs.parquet")
MD = TF[TF.cat == "md"].merge(BL[BL.state == "ok"][["repo_id", "sha", "text"]], on=["repo_id", "sha"])
MDT = MD.groupby(["repo_id", "commit"]).text.apply(lambda s: "\n".join(s).lower()).to_dict()


def hit(name, text):
    return re.search(r"(?<![\w-])" + re.escape(name.lower()) + r"(?![\w-])", text) is not None


rows, ex = [], []
for r in E.itertuples():
    g = DB.get(r.repo_id)
    mdt = MDT.get((r.repo_id, r.commit), "")
    names = [n for n in lst(r.names) if not hit(n, mdt)]
    others = [n for n in lst(r.others) if not hit(n, mdt)]
    if not names:
        continue
    rec = dict(pid=r.pid, user_id=r.user_id, repo_id=r.repo_id, n_names=len(names), n_others=len(others))
    for lab, days in [("30d", 30), ("all", None)]:
        if g is None:
            txt, moved = "", False
        else:
            h = g[(g.date > r.ts) & ((g.date <= r.ts + pd.Timedelta(days=days)) if days else True)]
            txt, moved = "\n".join(h.low), len(h) > 0
        pn = [n for n in names if hit(n, txt)]
        po = [n for n in others if hit(n, txt)]
        rec |= {f"moved_{lab}": moved, f"p_{lab}": len(pn) > 0, f"o_{lab}": len(po) > 0, f"pn_{lab}": len(pn), f"po_{lab}": len(po)}
        if lab == "all" and pn:
            ln = next((t for t in h.text if hit(pn[0], t.lower())), "")
            dd = h[h.text == ln].date.min()
            ex.append(dict(pid=r.pid, repo_id=r.repo_id, name=pn[0], days=(dd - r.ts).days, line=ln[:250]))
    rows.append(rec)
X = pd.DataFrame(rows)
k = pd.read_csv("data/derived/storyB_t2_kinds.csv")[["pid", "W", "ok"]]
X = X.merge(k[k.ok == 1][["pid", "W"]], on="pid", how="left")
X.to_parquet("data/derived/storyB_t2_later.parquet", index=False)
pd.DataFrame(ex).to_csv("data/derived/audit_samples/storyB_t2_later_hits.tsv", sep="\t", index=False)
rng = np.random.default_rng(0)
X = X[X.user_id.notna() & (X.user_id != "")]


def boot(d, f):
    us = d.user_id.unique()
    G = {u: x for u, x in d.groupby("user_id")}
    v = [f(pd.concat([G[u] for u in rng.choice(us, len(us))])) for _ in range(2000)]
    return f(d), np.nanpercentile(v, 2.5), np.nanpercentile(v, 97.5), 2.8 * np.nanstd(v)


print(f"md に名前が無かった判断 {len(X)}(人 {X.user_id.nunique()})")
for lab in ["30d", "all"]:
    for sub, d in [("すべて", X), ("止めた後に md が動いた対", X[X[f"moved_{lab}"]])]:
        dd = d[d.n_others > 0]
        a = boot(d, lambda x: x[f"p_{lab}"].mean())
        b = boot(dd, lambda x: (x[f"pn_{lab}"].sum() / x.n_names.sum()) - (x[f"po_{lab}"].sum() / x.n_others.sum()))
        print(f"[{lab}・{sub}] 対 {len(d)}(人 {d.user_id.nunique()}): 指した名前が足された {a[0]*100:.1f}% [{a[1]*100:.1f}, {a[2]*100:.1f}]"
              f" / 名前 1 つあたり 指した {dd[f'pn_{lab}'].sum()/dd.n_names.sum()*100:.1f}% − 指さなかった {dd[f'po_{lab}'].sum()/dd.n_others.sum()*100:.1f}%"
              f" = {b[0]*100:+.1f}pt [{b[1]*100:+.1f}, {b[2]*100:+.1f}]・MDE {b[3]*100:.1f}pt(対 {len(dd)})")
w = X[X.W.notna()]
for lab, d in w.groupby("W"):
    print(f"W={lab}: 対 {len(d)}・指した名前が後で足された {d.p_all.mean()*100:.1f}%({d.p_all.sum()})・指さなかった {d[d.n_others>0].o_all.mean()*100:.1f}%")
print(f"足された例 {len(ex)}(audit_samples/storyB_t2_later_hits.tsv)")
for x in ex[:25]:
    print(f"  {x['repo_id'][:25]:25s} {x['name'][:25]:25s} +{x['days']}日 | {x['line'][:120]}")

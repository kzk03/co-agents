"""取れた判断は「普及している md」(多くのリポジトリで使い回されている行)に書かれているか。判断はプロジェクト特有か(2026-12-14 午後、A)。

背景: ユーザー「普及している md には判断は書かれていないか。またプロジェクト特有か」。主張 220 は「止めたリポジトリ自身の md」を見た。
     ここでは md の全体(444 リポジトリ、fork を除く)の行を、何本のリポジトリに出るか(md_template_lines の n_repo)で分けて見る。
何をしたか:
  - 判断 = triples_judgments_all の 729 対。人が指した要素(an)の名前(prompt_corrections_lib.name、3 字以上)を取る。
    比べる相手 = 同じ対の差の要素のうち人が指さなかったもの(旧 = rej_cmd にだけ、新 = acc_cmd にだけある要素。els でありふれた道具を除く)。
  - md の行(正規化済み、227,882 行)を語に分け(英数字と . - の並び、小文字、末尾の . を落とす)、名前がどの n_repo の行に出るかを引く。
    「普及した行」 = 5 リポジトリ以上に出る行、「固有の行」 = 1 リポジトリだけ。
  - 判断の形の行: 人が旧と新の両方を指した対で、旧の名前と新の名前が同じ行に出るか(「npm ではなく pnpm」のような書き方)。
  - 普及した行に名前が出た判断から 30 件(seed 0)を data/derived/audit_samples/judgment_common_md.tsv に書き出し、判断そのものが書かれているかを読む。
  - プロジェクト特有か: 指した名前ごとに、その名前を指した判断が何本のリポジトリから出たかを数える。要素の種類(道具 P・サブコマンド S・フラグ F・対象 T)別。
使ったデータ: data/derived/triples_judgments_all.parquet・md_template_lines.parquet・tool_calls_cond.parquet
出力: data/derived/judgment_common_md.csv、audit_samples/judgment_common_md.tsv(judge 列は Claude が読んで書いた。再実行すると空に戻るので注意)
再現: docker compose run --rm -T app python analyses/repo_groups/judgment_common_md.py
"""
import re
import sys
from collections import defaultdict

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
from prompt_corrections_lib import els, name  # noqa: E402

a = pd.read_parquet("data/derived/triples_judgments_all.parquet")
s2r = duckdb.sql("select session_id, any_value(repo_id) repo_id from 'data/derived/tool_calls_cond.parquet' group by 1").df()
n0 = len(a)
a = a.merge(s2r, on="session_id", how="left")
assert len(a) == n0
a["jid"] = range(len(a))

# md の語の索引: 語 → その語を含む行の n_repo の最大値と、行の番号
m = pd.read_parquet("data/derived/md_template_lines.parquet")
idx = defaultdict(list)
for i, ln in enumerate(m.line.str.lower()):
    for t in set(re.findall(r"[\w.-]+", ln)):
        t = t.rstrip(".")
        if len(t) >= 3:
            idx[t].append(i)
nrepo = m.n_repo.to_numpy()


def where(nm):
    ii = idx.get(nm, [])
    if not ii:
        return 0
    return int(nrepo[ii].max())


rows = []
for r in a.itertuples():
    pointed = set(r.an)
    R = {"旧" + v for v in els(r.rej_cmd)} if r.rej_cmd not in (None, "None", "nan") else set()
    A = {"新" + v for v in els(r.acc_cmd)} if r.acc_cmd not in (None, "None", "nan", "") else set()
    diff = {x for x in R if "新" + x[1:] not in A} | {x for x in A if "旧" + x[1:] not in R}
    for x in diff | pointed:
        nm = name(x[1:])
        if len(nm) < 3:
            continue
        rows.append(dict(jid=r.jid, user_id=r.user_id, repo_id=r.repo_id, el=x, side=x[0], typ=x[1], nm=nm,
                         指した=x in pointed, md最大repo=where(nm)))
e = pd.DataFrame(rows).drop_duplicates(["jid", "nm", "指した"])
e["md無し"] = e.md最大repo == 0
e["固有の行だけ"] = e.md最大repo == 1
e["2-4"] = e.md最大repo.between(2, 4)
e["普及5+"] = e.md最大repo >= 5


def per_judgment(x):
    g = x.groupby("jid").agg(user_id=("user_id", "first"), 普及=("普及5+", "any"), どこか=("md無し", lambda s: (~s).any()))
    return g


def boot(g, col, B=2000, seed=0):
    pu = g.groupby("user_id")[col].agg(["sum", "size"])
    rng = np.random.default_rng(seed)
    v = pu.to_numpy()
    bs = [v[i, 0].sum() / v[i, 1].sum() for i in (rng.integers(0, len(v), len(v)) for _ in range(B))]
    return 100 * g[col].mean(), *np.percentile(100 * np.array(bs), [2.5, 97.5])


print("■ 判断ごと(指した名前のどれかが md の行に出るか)。比べる相手 = 同じ判断の、指さなかった差の要素")
out = []
for lab, x in [("指した", e[e.指した]), ("指さなかった", e[~e.指した])]:
    g = per_judgment(x)
    for col, nm_ in [("どこか", "md のどこかの行"), ("普及", "5 リポジトリ以上の行")]:
        p, lo, hi = boot(g, col)
        print(f"  {lab:6s} {nm_:12s}: {p:5.1f}% [{lo:.1f}, {hi:.1f}]({len(g)} 判断・{g.user_id.nunique()} 人)")
        out.append(dict(区分=lab, 指標=nm_, 割合=p, lo=lo, hi=hi, 判断=len(g)))

print("\n■ 名前ごと(指した名前)の内訳: md のどの行まで出るか、要素の種類別")
pt = e[e.指した]
t = pt.groupby("typ")[["md無し", "固有の行だけ", "2-4", "普及5+"]].mean().mul(100).round(1)
t["名前"] = pt.groupby("typ").size()
print(t.rename(index={"P": "道具", "S": "サブコマンド", "F": "フラグ", "T": "対象"}).to_string())

# 判断の形の行: 旧と新の両方を指した対で、旧の名前と新の名前が同じ行に出るか
print("\n■ 判断の形の行(旧と新の両方を指した対で、旧の名前と新の名前が同じ md の行に出る)")
both = pt.groupby("jid").filter(lambda x: set(x.side) == {"旧", "新"})
hits = []
for jid, x in both.groupby("jid"):
    olds, news = x[x.side == "旧"].nm.unique(), x[x.side == "新"].nm.unique()
    found = None
    for o in olds:
        for n in news:
            if o == n:
                continue
            common = set(idx.get(o, [])) & set(idx.get(n, []))
            if common:
                i = max(common, key=lambda k: nrepo[k])
                found = (o, n, int(nrepo[i]), m.line.iloc[i][:200])
                break
        if found:
            break
    hits.append(dict(jid=jid, hit=found is not None, n_repo=found[2] if found else 0, pair=f"{found[0]}→{found[1]}" if found else "",
                     line=found[3] if found else ""))
h = pd.DataFrame(hits)
print(f"  対 {len(h)} のうち同じ行に両方 {int(h.hit.sum())}(うち 5 リポジトリ以上の行 {int((h.n_repo >= 5).sum())})")
for r in h[h.hit].merge(a[["jid", "norm_reason"]], on="jid").head(12).itertuples():
    print(f"   - [{r.n_repo} 本] {r.pair} | 言葉: {str(r.norm_reason)[:70]!r} | 行: {r.line[:110]!r}")

# 読む用: 普及した行に名前が出た判断から 30
cand = pt[pt["普及5+"]].drop_duplicates("jid")
smp = cand.sample(min(30, len(cand)), random_state=0)
rr = []
for r in smp.itertuples():
    ii = sorted(idx[r.nm], key=lambda k: -nrepo[k])[:3]
    rr.append(dict(jid=r.jid, el=r.el, name=r.nm, words=a.norm_reason.iloc[r.jid][:200],
                   lines=" || ".join(f"[{nrepo[k]}] {m.line.iloc[k][:150]}" for k in ii), judge=""))
pd.DataFrame(rr).to_csv("data/derived/audit_samples/judgment_common_md.tsv", sep="\t", index=False)

# プロジェクト特有か
print("\n■ プロジェクト特有か: 指した名前を、何本のリポジトリの判断が指したか")
rp = pt.dropna(subset=["repo_id"])
nr = rp.groupby("nm").repo_id.nunique()
rp = rp.assign(名前のrepo数=rp.nm.map(nr))
t2 = rp.groupby("typ").名前のrepo数.agg(判断の名前="size", 一本だけ=lambda s: round(100 * (s == 1).mean(), 1),
                                    五本以上=lambda s: round(100 * (s >= 5).mean(), 1))
print(t2.rename(index={"P": "道具", "S": "サブコマンド", "F": "フラグ", "T": "対象"}).to_string())
gj = rp.groupby("jid").名前のrepo数.max()
print(f"  判断の単位: 指した名前がすべて 1 本のリポジトリだけ = {100*(gj == 1).mean():.1f}%({len(gj)} 判断)")
print("  多くのリポジトリで指された名前(上位 15):", nr.sort_values(ascending=False).head(15).to_dict())
pd.DataFrame(out).to_csv("data/derived/judgment_common_md.csv", index=False)

"""2026-12-10: 「誰が決めるか」を md に書くのは、人の習慣か、プロジェクトの性質か。

なぜ
  主張 104 で「誰が決めるかは 77.1% のリポジトリで 1 つも書かれていない」、
  主張 106 で「人数が増えても相対的には書かない」と分かった。では何が決めているのか。
  **同じ人が複数のリポジトリで一貫して書く(または書かない)なら、人の習慣**。
  リポジトリごとにばらつくなら、プロジェクトの性質。
  これは本研究の主旨に直結する: 人の習慣なら「書く人を増やす」打ち手が立つが、
  プロジェクトの性質なら md の書き方の指導では動かない。

やったこと
  単位は (著者, リポジトリ) の組。著者は def_additions の author(md の行を書いた人の commit author)。
  その組で **E の行(誰が決めるか)を 1 つ以上書いたか**を 0/1 にする。
  2 つ以上のリポジトリに md を書いた著者だけを使う。
  指標:
    (a) **級内相関に相当する一致度**: 同じ著者の中で 2 つのリポジトリを無作為に選んだとき、
        E の有無が一致する割合。著者をまたいで選んだときの一致率(偶然の水準)と比べる。
        同じ著者の方が高ければ、人の習慣の成分がある。
    (b) 著者ごとの「E を書いたリポジトリの割合」の分布。
        人の習慣なら 0 か 1 に寄る(U 字)。プロジェクト次第なら真ん中に山ができる。
  区間は**著者を単位**の bootstrap 2,000 回・seed 0。MDE も出す。
  正の対照: E でなく「md を 50 行以上書いたか」(書く量)で同じ計算をする。
    書く量は人の習慣のはずなので、ここで一致度が高く出れば指標の作り方は妥当。

出力
  data/derived/who_writes_e.csv

再現手順
  docker compose run --rm -T app python analyses/mdgeneral/who_writes_e.py(約 2 分)
"""
import re

import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)

MARK = re.compile(r"^\s*(?:#{1,6}\s*|[-*+]\s+|\d+[.)]\s+|>\s*)+")
WS = re.compile(r"\s+")
E = re.compile(
    r"(?i)\bask (?:the )?(?:user|human|me|operator|owner|maintainer)\b"
    r"|\bask (?:first|before|for permission)\b"
    r"|\bexplicit(?:ly)?\s+(?:user\s+)?(?:approval|permission|request(?:ed)?|consent|instruction|sign[- ]?off|asked|told|approved|requested)\b"
    r"|\b(?:without|unless|until)\b[^.]{0,50}\b(?:explicit|user|human|operator|owner|maintainer)\b[^.]{0,30}"
    r"\b(?:approval|permission|consent|sign[- ]?off|asks?|asked|request|requests?|requested|approves?|approved|says?|instruct)\b"
    r"|\b(?:user|human|operator|owner|maintainer)(?:'s)?\s+(?:approval|permission|consent|sign[- ]?off|review|decision|confirmation)\b"
    r"|\b(?:the )?(?:user|human|operator|owner)\s+(?:will|does|must|should|is responsible|decides|reviews)\b"
    r"|\bhuman (?:in the loop|review|approval)\b|\bconfirm with (?:the )?(?:user|human|me)\b"
    r"|\bnever decide unilaterally\b|\bdefer to (?:the )?(?:user|human)\b"
    r"|ユーザーに(?:確認|承認|聞)|許可を(?:求め|得|取)|勝手に|確認してから|承認を")
NEG = re.compile(r"(?i)\b(?:never|don'?t|do not|avoid|no need to|without)\s+(?:\w+\s+){0,2}ask\b|聞かない|聞かず|確認せず")


def norm(t):
    s = str(t).strip()
    if s.startswith("```"):
        return ""
    s = WS.sub(" ", MARK.sub("", s)).strip()
    return s if len(s) >= 15 and re.search(r"[\w぀-ヿ一-鿿]", s) else ""


print("== (著者, リポジトリ) の組 ==")
ent = con.sql("select distinct repo_id from 'data/derived/tool_calls_cond.parquet' where is_entireio").df().repo_id.tolist()
d = con.sql("select repo_id, author, text from 'data/derived/def_additions.parquet'").df()
d = d[~d.repo_id.isin(ent) & d.author.notna()]
d["line"] = d.text.map(norm)
d = d[d.line != ""].drop_duplicates(subset=["repo_id", "author", "line"])
d["isE"] = d.line.str.contains(E, regex=True) & ~d.line.str.contains(NEG, regex=True)
ar = d.groupby(["author", "repo_id"]).agg(行=("line", "size"), E=("isE", "max")).reset_index()
ar["E"] = ar.E.astype(int)
ar["多く書いた"] = (ar.行 >= 50).astype(int)
print(f"  組 {len(ar):,}・著者 {ar.author.nunique():,}・リポジトリ {ar.repo_id.nunique():,}")

multi = ar.groupby("author").repo_id.nunique()
multi = multi[multi >= 2].index
m = ar[ar.author.isin(multi)].copy()
print(f"  2 つ以上のリポジトリに書いた著者 {len(multi):,}・組 {len(m):,}")
print(f"  E を含む組は全体の {ar.E.mean()*100:.1f}%、複数リポジトリの著者では {m.E.mean()*100:.1f}%")


def agree_within(df, col):
    """同じ著者の中で 2 つを選んだときに一致する割合(すべての組み合わせの平均)。"""
    num = den = 0
    for _, g in df.groupby("author"):
        v = g[col].values
        n = len(v)
        if n < 2:
            continue
        k = v.sum()
        # 一致する組 = kC2 + (n-k)C2、全体 = nC2
        num += k * (k - 1) / 2 + (n - k) * (n - k - 1) / 2
        den += n * (n - 1) / 2
    return num / den * 100 if den else np.nan


def agree_chance(df, col):
    """著者を無視して 2 つ選んだときの一致率(偶然の水準)。"""
    p = df[col].mean()
    return (p ** 2 + (1 - p) ** 2) * 100


def boot(df, f, B=2000):
    au = df.author.unique()
    idx = {u: g.index.values for u, g in df.groupby("author")}
    out = []
    for _ in range(B):
        pick = RNG.choice(au, len(au), replace=True)
        # 著者を重複して引くので、引くたびに別の著者 id を振る
        parts = []
        for j, u in enumerate(pick):
            g = df.loc[idx[u]].copy()
            g["author"] = f"{u}#{j}"
            parts.append(g)
        out.append(f(pd.concat(parts, ignore_index=True)))
    out = np.array(out, dtype=float)
    return np.nanpercentile(out, 2.5), np.nanpercentile(out, 97.5), np.nanstd(out)


rows = []
for col, nm in [("E", "誰が決めるかを書いたか"), ("多く書いた", "[正の対照] md を 50 行以上書いたか")]:
    f = lambda x, c=col: agree_within(x, c) - agree_chance(x, c)
    lo, hi, se = boot(m, f)
    rows.append({"指標": nm, "著者": len(multi), "組": len(m),
                 "同じ著者の中の一致(%)": round(agree_within(m, col), 2),
                 "偶然の水準(%)": round(agree_chance(m, col), 2),
                 "差(pt)": round(f(m), 2), "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})
t = pd.DataFrame(rows)
t.to_csv("data/derived/who_writes_e.csv", index=False)
print("\n== 同じ著者の中で一貫するか ==")
print(t.to_string(index=False))

print("\n== 著者ごとの『E を書いたリポジトリの割合』の分布 ==")
sh = m.groupby("author").E.mean()
b = pd.cut(sh, [-0.001, 0.0001, 0.3, 0.7, 0.9999, 1.001],
           labels=["0(1 つも書かない)", "0 より上〜0.3", "0.3-0.7", "0.7 未満〜1 未満", "1(全部で書く)"])
print(b.value_counts().reindex(b.cat.categories).to_frame("著者").assign(
    割合=lambda x: (x.著者 / len(sh) * 100).round(1)).to_string())

"""2026-12-10: プロジェクトの人数が増えると、md に書かれる判断の種類は変わるか。

なぜ
  主張 99 の次の問い。主張 97 で、人がエージェントに残せと言うのは
  E(誰が・どう進めるか)48%・P(規則)36%・X(在る/在らない)16% と分かった。
  **「誰が決めるか」は決める人が複数いて初めて要る**はずなので、
  人数の多いプロジェクトほど E の割合が高いと予想できる。
  これが出れば「人に残す判断」は個人の癖ではなく**協働の構造**から来ると言える。
  出なければ、E が稀なのは人数の問題ではない(書く習慣が無いだけ)。

  落とし穴: md が長いほど、どの印も当たりやすい。**割合(E / (E+P))**を主たる指標にして大きさの影響を抜く。
  さらに md の行数の 4 分位で層をそろえた版も出す。

やったこと
  単位はリポジトリ(entireio を除く)。
  人数は repo_context.parquet の n_authors_all(そのリポジトリの作者数)。
  段: 1 人 / 2-4 / 5-19 / 20+(用量反応)。star も同じように段で見る。
  印は policy_topics.py と同じ E(精度 16/20、向きを直した版)と P。
  指標:
    (a) E の行を 1 つ以上持つか(%)
    (b) **E の行 / (E + P の行)**(割合。md の長さの影響を抜く)
  区間はリポジトリを単位の bootstrap 2,000 回・seed 0(人の id はリポジトリ単位では取れないため)。MDE も出す。
  負の対照: md の行数そのものが段で動くかを並べる(動くなら (a) は長さの効果かもしれない)。

出力
  data/derived/judgment_mix_by_size.csv

再現手順
  docker compose run --rm -T app python analyses/mdgeneral/judgment_mix_by_size.py(約 2 分)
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
P = re.compile(
    r"(?i)\b(?:always|never|must|must not|should|should not|do not|don'?t|avoid|ensure|require[sd]?)\b"
    r"|\b(?:rule|policy|convention|standard|guideline|invariant|constraint)s?\b"
    r"|必ず|してはいけない|しないこと|原則|方針|規約")


def norm(t):
    s = str(t).strip()
    if s.startswith("```"):
        return ""
    s = WS.sub(" ", MARK.sub("", s)).strip()
    return s if len(s) >= 15 and re.search(r"[\w぀-ヿ一-鿿]", s) else ""


print("== md の行 ==")
ent = con.sql("select distinct repo_id from 'data/derived/tool_calls_cond.parquet' where is_entireio").df().repo_id.tolist()
d = con.sql("select repo_id, text from 'data/derived/def_additions.parquet'").df()
d = d[~d.repo_id.isin(ent)]
d["line"] = d.text.map(norm)
d = d[d.line != ""].drop_duplicates(subset=["repo_id", "line"])
d["isE"] = d.line.str.contains(E, regex=True) & ~d.line.str.contains(NEG, regex=True)
d["isP"] = d.line.str.contains(P, regex=True) & ~d.isE
r = d.groupby("repo_id").agg(md行=("line", "size"), E行=("isE", "sum"), P行=("isP", "sum")).reset_index()
print(f"  {len(r):,} リポジトリ・E の行 {int(r.E行.sum()):,}・P の行 {int(r.P行.sum()):,}")

ctx = con.sql("select repo_id, n_authors_all, n_commits from 'data/derived/repo_context.parquet'").df()
r = r.merge(ctx, on="repo_id", how="left")
star = con.sql("""
  select repo_id, max(stars) stars from (
    select repo_id, try_cast(null as bigint) stars from 'data/derived/repo_compare_repos.csv' limit 0
  ) group by 1
""").df() if False else None
r["人数段"] = pd.cut(r.n_authors_all, [0, 1, 4, 19, 10**9], labels=["1 人", "2-4", "5-19", "20+"])
r["md段"] = pd.qcut(r.md行, 4, labels=["短い", "やや短", "やや長", "長い"], duplicates="drop")
print(r.人数段.value_counts().sort_index().to_string())


def boot(df, f, B=2000):
    idx = df.index.values
    out = []
    for _ in range(B):
        out.append(f(df.loc[RNG.choice(idx, len(idx), replace=True)]))
    out = np.array(out, dtype=float)
    return np.nanpercentile(out, 2.5), np.nanpercentile(out, 97.5), np.nanstd(out)


MET = {
    "E を 1 つ以上持つ(%)": lambda x: (x.E行 > 0).mean() * 100,
    "E / (E+P) の割合(%)": lambda x: x.E行.sum() / max(x.E行.sum() + x.P行.sum(), 1) * 100,
    "[参考] md の行(中央値)": lambda x: float(x.md行.median()),
}
rows = []
for seg, g in r[r.人数段.notna()].groupby("人数段", observed=True):
    for nm, f in MET.items():
        lo, hi, se = boot(g, f)
        rows.append({"切り口": "作者数", "段": seg, "リポジトリ": len(g), "指標": nm,
                     "値": round(f(g), 2), "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})
# md の長さで層をそろえた版(割合だけ)
for mseg, gm in r[r.人数段.notna() & r.md段.notna()].groupby("md段", observed=True):
    for seg, g in gm.groupby("人数段", observed=True):
        if len(g) < 10:
            continue
        f = MET["E / (E+P) の割合(%)"]
        lo, hi, se = boot(g, f)
        rows.append({"切り口": f"作者数(md {mseg})", "段": seg, "リポジトリ": len(g), "指標": "E / (E+P) の割合(%)",
                     "値": round(f(g), 2), "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})
t = pd.DataFrame(rows)
t.to_csv("data/derived/judgment_mix_by_size.csv", index=False)
for nm in MET:
    print(f"\n== {nm}(作者数の段)==")
    print(t[(t.切り口 == "作者数") & (t.指標 == nm)][["段", "リポジトリ", "値", "95%下", "95%上", "MDE"]].to_string(index=False))
print("\n== md の長さで層をそろえた E / (E+P) の割合 ==")
print(t[t.切り口.str.startswith("作者数(md")][["切り口", "段", "リポジトリ", "値", "95%下", "95%上", "MDE"]].to_string(index=False))

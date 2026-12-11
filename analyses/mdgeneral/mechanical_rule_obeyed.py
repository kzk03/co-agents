"""2026-12-10: md の「機械で確かめられる規則」は守られるか(RQ2 の正の対照)。

なぜ
  主張 100・101 で「その対象の規則が md にあっても、実行前に人に聞く割合は変わらない」と分かった。
  だが査読者はまず「**そもそもエージェントは md を守るのか**」と聞く。
  もし「main に直接 push するな」「force push するな」のような**機械で確かめられる規則**は守られるのに、
  「誰が決めるか」は守られないなら、主張 100・101 の意味がはっきりする
  (エージェントが md を無視しているのではなく、**守れない種類の規則**だということ)。
  逆にこれも守られないなら、「md はそもそも効かない」というより強い話になる。

やったこと
  単位は git_push の呼び出し(entireio を除く、補っていない user_id)。
  結果は 2 つ、どちらも記録から機械的に決まる:
    main に push した割合(`push_main`)
    force push した割合(`push_force`)
  説明変数は、**そのセッションが始まる前**にそのリポジトリの md に次の行が足されていたか:
    main 規則  … 「main/master に push/commit するな」の形
    force 規則 … 「force push するな」の形
  比べ方:
    1. 全体(規則あり 対 なし)
    2. **同じ人の中**(規則のあるセッションと無いセッションを両方持つ人だけ)
    3. **負の対照の組み合わせ**: main 規則 × force push率、force 規則 × main push率
       (関係の無い組み合わせ。ここで差が出たら「規則を書くリポジトリは元から違う」だけ)
  区間は人を単位の bootstrap 2,000 回・seed 0。MDE も出す。

出力
  data/derived/mechanical_rule_obeyed.csv

再現手順
  docker compose run --rm -T app python analyses/mdgeneral/mechanical_rule_obeyed.py(約 3 分)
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
R_MAIN = re.compile(r"(?i)(?:never|don'?t|do not|avoid|no)\b[^.]{0,60}"
                    r"(?:push|commit|merge)\b[^.]{0,40}\b(?:to\s+)?(?:the\s+)?(?:main|master)\b"
                    r"|(?:main|master)\b[^.]{0,30}(?:is|are)\s+protected"
                    r"|直接\s*(?:main|master)|main\s*に直接")
R_FORCE = re.compile(r"(?i)(?:never|don'?t|do not|avoid|no)\b[^.]{0,40}\bforce[- ]?push"
                     r"|\bforce[- ]?push\b[^.]{0,40}(?:forbidden|not allowed|prohibited)"
                     r"|force\s*push\s*(?:は)?\s*(?:禁止|しない|するな)")


def norm(t):
    s = str(t).strip()
    if s.startswith("```"):
        return ""
    s = WS.sub(" ", MARK.sub("", s)).strip()
    return s if len(s) >= 10 and re.search(r"[\w぀-ヿ一-鿿]", s) else ""


print("== md の規則(足された日つき)==")
md = con.sql("select repo_id, date, text from 'data/derived/def_additions.parquet'").df()
md["date"] = pd.to_datetime(md.date, utc=True)
md["line"] = md.text.map(norm)
md = md[md.line != ""].copy()
RULES = {}
for nm, rx in [("main", R_MAIN), ("force", R_FORCE)]:
    g = md[md.line.str.contains(rx, regex=True)]
    RULES[nm] = g.groupby("repo_id").date.min()
    print(f"  {nm} 規則: {len(g):,} 行・{len(RULES[nm]):,} リポジトリ")
    for x in g.drop_duplicates("line").line.head(3):
        print(f"    例: {x[:110]}")

print("== git_push の呼び出し ==")
p = con.sql("""
  select session_id, user_id, repo_id, timestamp, push_main, push_force
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and user_id is not null and action='git_push' and timestamp is not null
""").df()
p["timestamp"] = pd.to_datetime(p.timestamp, utc=True)
t0 = p.groupby("session_id").timestamp.min().rename("t0")
p = p.merge(t0, on="session_id")
for nm in RULES:
    s = RULES[nm]
    p[f"規則_{nm}"] = [bool(r in s.index and s[r] < t) for r, t in zip(p.repo_id, p.t0)]
p["main"] = p.push_main.fillna(False).astype(float)
p["force"] = p.push_force.fillna(False).astype(float)
print(f"  push {len(p):,}・人 {p.user_id.nunique():,}・リポジトリ {p.repo_id.nunique():,}")
print(f"  main への push {p.main.mean()*100:.1f}% / force push {p.force.mean()*100:.1f}%")
print("  規則つきの push: " + " / ".join(f"{nm} {int(p[f'規則_{nm}'].sum()):,}" for nm in RULES))


def boot(df, f, B=2000):
    us = df.user_id.unique()
    idx = {u: g.index.values for u, g in df.groupby("user_id")}
    out = []
    for _ in range(B):
        pick = RNG.choice(us, len(us), replace=True)
        out.append(f(df.loc[np.concatenate([idx[u] for u in pick])]))
    o = np.array(out, dtype=float)
    return np.nanpercentile(o, 2.5), np.nanpercentile(o, 97.5), np.nanstd(o)


rows = []
for rule in ["main", "force"]:
    for out in ["main", "force"]:
        col = f"規則_{rule}"
        tag = "本物" if rule == out else "[負の対照] 組み合わせ違い"
        f = lambda x, c=col, o=out: (x[x[c]][o].mean() - x[~x[c]][o].mean()) * 100 \
            if x[c].any() and (~x[c]).any() else np.nan
        lo, hi, se = boot(p, f)
        rows.append({"規則": f"{rule} 規則", "結果": f"{out} push 率", "対応": tag, "比べ方": "全体",
                     "規則あり(%)": round(p[p[col]][out].mean() * 100, 2),
                     "規則なし(%)": round(p[~p[col]][out].mean() * 100, 2),
                     "差(pt)": round(f(p), 2), "95%下": round(lo, 2), "95%上": round(hi, 2),
                     "MDE": round(2.8 * se, 2)})
        keep = p.groupby("user_id")[col].nunique() == 2
        w = p[p.user_id.isin(keep[keep].index)]
        if w.user_id.nunique() >= 10:
            per = w.groupby(["user_id", col])[out].mean().unstack().dropna()
            g = lambda x: float(x[True].mean() - x[False].mean()) * 100
            pr = per.reset_index()
            lo, hi, se = boot(pr.assign(user_id=pr.user_id), g)
            rows.append({"規則": f"{rule} 規則", "結果": f"{out} push 率", "対応": tag, "比べ方": "同じ人の中",
                         "規則あり(%)": round(per[True].mean() * 100, 2),
                         "規則なし(%)": round(per[False].mean() * 100, 2),
                         "差(pt)": round(g(pr), 2), "95%下": round(lo, 2), "95%上": round(hi, 2),
                         "MDE": round(2.8 * se, 2), "人": len(per)})
t = pd.DataFrame(rows)
t.to_csv("data/derived/mechanical_rule_obeyed.csv", index=False)
print("\n== 機械で確かめられる規則は守られるか ==")
print(t.to_string(index=False))

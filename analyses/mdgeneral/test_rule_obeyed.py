"""2026-12-10: 「commit 前にテストを通せ」は守られるか(主張 122 の件数を増やした版)。

なぜ
  主張 122(main / force push の規則)は、同じ人の中で比べられる人が **13 人**しかおらず決められなかった。
  もっと多い行為で同じことを確かめたい。**commit** は 20,589 件あり、
  `tested`(その commit の前にテストが流れていたか。既存の列)が記録から機械的に決まる。
  「commit 前にテストを通せ」は md によくある規則なので、件数が立つ見込みがある。

やったこと
  単位は git_commit の呼び出し(entireio を除く、補っていない user_id)。全体の `tested` は 27.6%。
  規則は**セッション開始前**に md に足された行:
    テスト規則 … 「commit する前にテストを通せ / すべてのテストが通ること」の形
  比べ方:
    1. 全体(規則あり 対 なし)
    2. **同じ人の中**(規則のあるセッションと無いセッションを両方持つ人だけ)
    3. **負の対照**: 主張 122 の main 規則(テストとは関係が無い)で同じ比べをする
  区間は人を単位の bootstrap 2,000 回・seed 0。MDE も出す。
  印の精度は seed 0 で 20 行読んで worklog に書く(スキルの決まり)。

出力
  data/derived/test_rule_obeyed.csv
  data/derived/audit_samples/test_rule_lines.tsv(読む用 20 行)

再現手順
  docker compose run --rm -T app python analyses/mdgeneral/test_rule_obeyed.py(約 3 分)
"""
import os
import re

import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)
os.makedirs("data/derived/audit_samples", exist_ok=True)

MARK = re.compile(r"^\s*(?:#{1,6}\s*|[-*+]\s+|\d+[.)]\s+|>\s*)+")
WS = re.compile(r"\s+")
R_TEST = re.compile(
    r"(?i)\b(?:run|pass|passing|green)\b[^.]{0,40}\btests?\b[^.]{0,40}\bbefore\b[^.]{0,20}\bcommit"
    r"|\bbefore\b[^.]{0,20}\bcommit[^.]{0,40}\b(?:run|pass)\b[^.]{0,20}\btests?\b"
    r"|\ball\b[^.]{0,20}\btests?\b[^.]{0,20}\bmust\b[^.]{0,20}\bpass\b"
    r"|\bno\b[^.]{0,20}\bfailing\b[^.]{0,20}\btests?\b"
    r"|\b(?:never|don'?t|do not)\b[^.]{0,30}\bcommit\b[^.]{0,40}\b(?:failing|broken)\b"
    r"|commit\s*(?:する)?前に[^。]{0,20}テスト|テスト[^。]{0,20}通(?:して|してから)[^。]{0,10}commit")
R_MAIN = re.compile(r"(?i)(?:never|don'?t|do not|avoid|no)\b[^.]{0,60}"
                    r"(?:push|commit|merge)\b[^.]{0,40}\b(?:to\s+)?(?:the\s+)?(?:main|master)\b"
                    r"|(?:main|master)\b[^.]{0,30}(?:is|are)\s+protected")


def norm(t):
    s = str(t).strip()
    if s.startswith("```"):
        return ""
    s = WS.sub(" ", MARK.sub("", s)).strip()
    return s if len(s) >= 10 and re.search(r"[\w぀-ヿ一-鿿]", s) else ""


md = con.sql("select repo_id, date, text from 'data/derived/def_additions.parquet'").df()
md["date"] = pd.to_datetime(md.date, utc=True)
md["line"] = md.text.map(norm)
md = md[md.line != ""].copy()
RULES = {}
for nm, rx in [("テスト", R_TEST), ("main", R_MAIN)]:
    g = md[md.line.str.contains(rx, regex=True)]
    RULES[nm] = g.groupby("repo_id").date.min()
    print(f"{nm} 規則: {len(g):,} 行・{g.line.nunique():,} 通り・{len(RULES[nm]):,} リポジトリ")
    if nm == "テスト":
        a = g.drop_duplicates("line").sample(min(20, g.line.nunique()), random_state=0)[["repo_id", "line"]]
        a["判定"] = ""
        a.to_csv("data/derived/audit_samples/test_rule_lines.tsv", sep="\t", index=False)

c = con.sql("""
  select session_id, user_id, repo_id, timestamp, tested
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and user_id is not null and action='git_commit' and timestamp is not null
""").df()
c["timestamp"] = pd.to_datetime(c.timestamp, utc=True)
c = c.merge(c.groupby("session_id").timestamp.min().rename("t0"), on="session_id")
for nm in RULES:
    s = RULES[nm]
    c[f"規則_{nm}"] = [bool(r in s.index and s[r] < t) for r, t in zip(c.repo_id, c.t0)]
c["tested"] = c.tested.fillna(False).astype(float)
print(f"\ncommit {len(c):,}・人 {c.user_id.nunique():,}・リポジトリ {c.repo_id.nunique():,}")
print(f"テストが先に流れていた割合 {c.tested.mean()*100:.1f}%")
print("規則つきの commit: " + " / ".join(f"{nm} {int(c[f'規則_{nm}'].sum()):,}" for nm in RULES))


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
for nm, tag in [("テスト", "本物"), ("main", "[負の対照] テストと関係ない規則")]:
    col = f"規則_{nm}"
    f = lambda x, cc=col: (x[x[cc]].tested.mean() - x[~x[cc]].tested.mean()) * 100 \
        if x[cc].any() and (~x[cc]).any() else np.nan
    lo, hi, se = boot(c, f)
    rows.append({"規則": nm, "対応": tag, "比べ方": "全体", "人": c.user_id.nunique(),
                 "規則あり(%)": round(c[c[col]].tested.mean() * 100, 2),
                 "規則なし(%)": round(c[~c[col]].tested.mean() * 100, 2),
                 "差(pt)": round(f(c), 2), "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})
    keep = c.groupby("user_id")[col].nunique() == 2
    w = c[c.user_id.isin(keep[keep].index)]
    if w.user_id.nunique() >= 10:
        per = w.groupby(["user_id", col]).tested.mean().unstack().dropna().reset_index()
        g = lambda x: float(x[True].mean() - x[False].mean()) * 100
        lo, hi, se = boot(per, g)
        rows.append({"規則": nm, "対応": tag, "比べ方": "同じ人の中", "人": len(per),
                     "規則あり(%)": round(per[True].mean() * 100, 2),
                     "規則なし(%)": round(per[False].mean() * 100, 2),
                     "差(pt)": round(g(per), 2), "95%下": round(lo, 2), "95%上": round(hi, 2),
                     "MDE": round(2.8 * se, 2)})
# 2026-12-10: 負の対照が働かなかったので、**リポジトリの性質をそろえた**版も出す。
# 規則を書くリポジトリは使い込まれていて人数も多い、という交絡を落とすため。
ctx = con.sql("select repo_id, n_authors_all, n_commits from 'data/derived/repo_context.parquet'").df()
rc = con.sql("""select repo_id, count(*) 呼び出し from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio group by repo_id""").df()
c2 = c.merge(ctx, on="repo_id", how="left").merge(rc, on="repo_id", how="left")
c2["使い込み段"] = pd.qcut(c2.呼び出し, 4, labels=["少", "やや少", "やや多", "多"], duplicates="drop")
c2["人数段"] = pd.cut(c2.n_authors_all, [0, 1, 4, 19, 10 ** 9], labels=["1 人", "2-4", "5-19", "20+"])
# 2026-12-10: 主張 106 で「md が長いほどどの印も当たる」と分かっている。
# 「規則を書く」が「md をたくさん書く」の言い換えでないかを確かめるため、**md の長さ**でもそろえる。
mdlen = md.groupby("repo_id").line.nunique().rename("md行").reset_index()
c2 = c2.merge(mdlen, on="repo_id", how="left")
c2["md段"] = pd.qcut(c2.md行, 4, labels=["短い", "やや短", "やや長", "長い"], duplicates="drop")
for nm, tag in [("テスト", "本物"), ("main", "[負の対照] テストと関係ない規則")]:
    col = f"規則_{nm}"
    for seg_col in ["使い込み段", "人数段", "md段"]:
        x = c2[c2[seg_col].notna()].copy()
        # 層ごとの差を、規則ありの件数で重みづけて合わせる
        def f(df, cc=col, sc=seg_col):
            g = df.groupby([sc, cc], observed=True).agg(r=("tested", "mean"), n=("tested", "size")).reset_index()
            pv = g.pivot(index=sc, columns=cc, values=["r", "n"])
            if True not in pv["n"].columns or False not in pv["n"].columns:
                return np.nan
            ok = pv[("n", True)].fillna(0) > 0
            ok &= pv[("n", False)].fillna(0) > 0
            if not ok.any():
                return np.nan
            w = pv[("n", True)][ok]
            return float(((pv[("r", True)][ok] - pv[("r", False)][ok]) * w).sum() / w.sum() * 100)
        lo, hi, se = boot(x, f)
        rows.append({"規則": nm, "対応": tag, "比べ方": f"{seg_col}をそろえる", "人": x.user_id.nunique(),
                     "規則あり(%)": np.nan, "規則なし(%)": np.nan,
                     "差(pt)": round(f(x), 2), "95%下": round(lo, 2), "95%上": round(hi, 2),
                     "MDE": round(2.8 * se, 2)})

t = pd.DataFrame(rows)
t.to_csv("data/derived/test_rule_obeyed.csv", index=False)
print("\n== 「commit 前にテストを通せ」は守られるか ==")
print(t.to_string(index=False))

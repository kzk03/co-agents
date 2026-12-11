"""2026-12-10: 「誰が決めるか」を md に書いた人は、自分でやらなくなるのか(代替)、
それとも書く人はもともと自分でやる人なのか(相補)。

なぜ
  主張 104 で「規則は書くが、誰が決めるかは 77.1% のリポジトリで 1 つも書かれていない」と分かった。
  主張 20 の読みは「人が持つ判断は**書かれず、自分でやる形**に出る」。これが正しいなら、
  **書いてあるリポジトリでは、人が自分でやる割合が低い**はず(書くことが自分でやることの代替になっている)。
  逆に相補(書く人はもともと慎重で自分でもやる)なら、書いてある側で自分でやる割合が**高い**。
  主張 100・101 は「書いてもエージェントの振る舞いは変わらない」だったが、
  ここで見るのは**人の側の振る舞い**で、別の問い。

やったこと
  単位はセッション。結果は **人が自分で commit したか**(self_commit_from_log の log_human。
  git log にエージェント以外の commit が立っているセッション。evaluable なものだけ)。
  説明変数は **そのセッションが始まる前**に、そのリポジトリの md に
  **commit について誰が決めるか**の行(E の印 ∧ commit の語)が足されていたか。
  E の印は policy_topics.py と同じだが、**向きを直した**:
    主張 104 で `NEVER ask the user for API keys`(= 聞くな)が混ざっていたので、
    「聞くな・勝手にやれ」向きの行を落とす(下の NEG)。
  比べ方:
    1. 全体(リポジトリをまたぐ)。
    2. **同じ人の中**: 書いてある場面と書いていない場面を両方持つ人だけで比べる(人の流儀が落ちる)。
    3. **負の対照**: commit と関係のない論点(秘密情報)の E 規則で同じ計算をする。
       ここで差が出たら、見ているのは「commit の規則」ではなく「md をよく書くリポジトリ」。
  区間は人を単位の bootstrap 2,000 回・seed 0。MDE も出す。

出力
  data/derived/write_vs_selfdo.csv

再現手順
  docker compose run --rm -T app python analyses/mdgeneral/write_vs_selfdo.py(約 2 分)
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
# 2026-12-10: 主張 104 で `NEVER ask the user for API keys`(= 聞くな)が混ざっていた。向きが逆の行を落とす。
NEG = re.compile(r"(?i)\b(?:never|don'?t|do not|avoid|no need to|without)\s+(?:\w+\s+){0,2}ask\b"
                 r"|\bask(?:ing)?\s+(?:is|are)\s+(?:not|un)"
                 r"|聞かない|聞かず|確認せず|確認しない")
TOPIC = {"commit": re.compile(r"(?i)\bcommit(?:s|ting|ted)?\b|コミット"),
         "秘密情報": re.compile(r"(?i)\bsecret[s]?\b|\bcredential[s]?\b|\bAPI key[s]?\b|\b\.env\b|秘密|鍵")}


def norm(t):
    s = str(t).strip()
    if s.startswith("```"):
        return ""
    s = WS.sub(" ", MARK.sub("", s)).strip()
    return s if len(s) >= 15 and re.search(r"[\w぀-ヿ一-鿿]", s) else ""


print("== md の E 規則(向きを直した)==")
md = con.sql("select repo_id, date, text from 'data/derived/def_additions.parquet'").df()
md["date"] = pd.to_datetime(md.date, utc=True)
md["line"] = md.text.map(norm)
md = md[(md.line != "") & md.line.str.contains(E, regex=True)].copy()
before = len(md)
md = md[~md.line.str.contains(NEG, regex=True)].copy()
print(f"  E の行 {before:,} → 向きが逆の行を落として {len(md):,}")
RULES = {}
for tp, rx in TOPIC.items():
    g = md[md.line.str.contains(rx, regex=True)]
    RULES[tp] = g.groupby("repo_id").date.min()
    print(f"  {tp}: {len(g):,} 行・{len(RULES[tp]):,} リポジトリ")

print("== セッション(人が自分で commit したか)==")
sc = con.sql("select session_id, evaluable, log_human from 'data/derived/self_commit_from_log.parquet'").df()
sc = sc[sc.evaluable.astype(bool)].copy()
sess = con.sql("""
  select session_id, any_value(user_id) user_id, any_value(repo_id) repo_id, min(timestamp) t0
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and repo_id is not null and timestamp is not null and user_id is not null
  group by session_id
""").df()
sess["t0"] = pd.to_datetime(sess.t0, utc=True)
d = sc.merge(sess, on="session_id", how="inner")
d["自分で"] = d.log_human.astype(bool)
print(f"  セッション {len(d):,}・人 {d.user_id.nunique():,}・リポジトリ {d.repo_id.nunique():,}"
      f"・自分で commit した割合 {d.自分で.mean()*100:.1f}%")

for tp in TOPIC:
    s = RULES[tp]
    d[f"規則_{tp}"] = [bool(r in s.index and s[r] < t) for r, t in zip(d.repo_id, d.t0)]
print("  書いてあるセッション: " + " / ".join(f"{tp} {int(d[f'規則_{tp}'].sum()):,}" for tp in TOPIC))


def boot(df, f, B=2000):
    us = df.user_id.dropna().unique()
    idx = {u: g.index.values for u, g in df.groupby("user_id")}
    out = []
    for _ in range(B):
        pick = RNG.choice(us, len(us), replace=True)
        out.append(f(df.loc[np.concatenate([idx[u] for u in pick])]))
    out = np.array(out, dtype=float)
    return np.nanpercentile(out, 2.5), np.nanpercentile(out, 97.5), np.nanstd(out)


rows = []
for tp in TOPIC:
    col = f"規則_{tp}"
    nm = "本物(commit の規則)" if tp == "commit" else "[負の対照] 秘密情報の規則"
    # 1. 全体
    f = lambda x, c=col: (x[x[c]].自分で.mean() - x[~x[c]].自分で.mean()) * 100 if x[c].any() and (~x[c]).any() else np.nan
    lo, hi, se = boot(d, f)
    rows.append({"印": nm, "比べ方": "全体", "セッション": len(d), "人": d.user_id.nunique(),
                 "書いてある(%)": round(d[d[col]].自分で.mean() * 100, 2),
                 "書いていない(%)": round(d[~d[col]].自分で.mean() * 100, 2),
                 "差(pt)": round(f(d), 2), "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})
    # 2. 同じ人の中
    keep = d.groupby("user_id")[col].nunique() == 2
    w = d[d.user_id.isin(keep[keep].index)].copy()
    if len(w):
        per = w.groupby(["user_id", col]).自分で.mean().unstack().dropna()
        g = lambda x: float(x[True].mean() - x[False].mean()) * 100
        pr = per.reset_index()
        lo, hi, se = boot(pr, g)
        rows.append({"印": nm, "比べ方": "同じ人の中", "セッション": len(w), "人": len(per),
                     "書いてある(%)": round(per[True].mean() * 100, 2),
                     "書いていない(%)": round(per[False].mean() * 100, 2),
                     "差(pt)": round(g(pr), 2), "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})
t = pd.DataFrame(rows)
t.to_csv("data/derived/write_vs_selfdo.csv", index=False)
print("\n== 書いてあると、人は自分で commit しなくなるか ==")
print(t.to_string(index=False))

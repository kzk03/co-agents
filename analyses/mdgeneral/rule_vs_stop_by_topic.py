"""2026-12-10: 「誰が決めるか」を md に書いてある対象は、その行為で止められにくいか。

なぜ
  主張 99 で「論点は共通・答えは固有」まで来た。次はその出口(論点一覧)が本当に使えるかを確かめる。
  主張 93 は「md を持っているかどうかでは止める率は変わらない」だったが、これは md 全体の有無という粗い見方で、
  「**その行為について誰が決めるかが書いてあるか**」までは見ていない。
  予測が当たれば(書いてある対象は止めが少ない)「論点一覧を埋めれば効く」と言える。
  外れれば「書いても人の役割は残る」という本研究の主旨の直接の証拠になる。どちらに転んでも意味がある。

やったこと
  単位は **(セッション, 対象) の組**。対象は止めの件数が足りる 3 つに絞る:
      commit(git_commit)・push(git_push)・テスト(test_build)。
  説明変数: **そのセッションが始まる前**に、そのリポジトリの md に
            「その対象について誰が決めるか」の行(E の印 ∧ 対象の語)が足されていたか。
            E の印は policy_topics.py と同じ(人を指す語か explicit を要る版、精度 16/20)。
  結果変数: その対象の行為の **止め率**(その行為の呼び出しのうち、veto_labels で止められた割合、permil)。
  比べ方(弱い順に 3 つ):
    1. 記述: 対象 × 規則あり/なし の止め率。
    2. **同じセッションの中で対象をまたぐ**: 規則のある対象と無い対象を両方持つセッションだけを使い、
       (規則あり − 規則なし)の差を取る。セッション・人・そのときの作業がまるごと落ちる。
    3. **偽の対応づけ(負の対照)**: 対象と規則の対応をずらす(commit の規則 → push の止め率)。
       ここで差が出たら、見ているのは規則ではなくリポジトリの性質。
  区間は人を単位の bootstrap 2,000 回・seed 0。MDE も出す。

出力
  data/derived/rule_vs_stop_topic.csv        記述(対象 × 規則の有無)
  data/derived/rule_vs_stop_within.csv       同じセッションの中での差 + 偽の対応づけ

再現手順
  docker compose run --rm -T app python analyses/mdgeneral/rule_vs_stop_by_topic.py(約 3 分)
"""
import os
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
    r"|\bhuman (?:in the loop|review|approval)\b"
    r"|\bconfirm with (?:the )?(?:user|human|me)\b"
    r"|\bnever decide unilaterally\b|\bdefer to (?:the )?(?:user|human)\b"
    r"|ユーザーに(?:確認|承認|聞)|許可を(?:求め|得|取)|勝手に|確認してから|承認を")
TOPIC = {
    "commit": (re.compile(r"(?i)\bcommit(?:s|ting|ted)?\b|コミット"), "git_commit"),
    "push": (re.compile(r"(?i)\bpush(?:es|ing|ed)?\b|プッシュ"), "git_push"),
    "テスト": (re.compile(r"(?i)\btest(?:s|ing)?\b|\bcoverage\b|テスト"), "test_build"),
}


def norm(t):
    s = str(t).strip()
    if s.startswith("```"):
        return ""
    s = WS.sub(" ", MARK.sub("", s)).strip()
    return s if len(s) >= 15 and re.search(r"[\w぀-ヿ一-鿿]", s) else ""


print("== md の E 規則(対象つき)を、足された日つきで作る ==")
md = con.sql("select repo_id, date, text from 'data/derived/def_additions.parquet'").df()
md["date"] = pd.to_datetime(md.date, utc=True)
md["line"] = md.text.map(norm)
md = md[(md.line != "") & md.line.str.contains(E, regex=True)].copy()
print(f"  E の行 {len(md):,}")
rules = {}
for tp, (rx, _) in TOPIC.items():
    g = md[md.line.str.contains(rx, regex=True)]
    rules[tp] = g.groupby("repo_id").date.min()
    print(f"  {tp}: {len(g):,} 行・{g.repo_id.nunique():,} リポジトリ")

print("== セッション × 対象 ==")
calls = con.sql("""
  select session_id, any_value(user_id) user_id, any_value(repo_id) repo_id,
         min(timestamp) t0, action, count(*) n
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and repo_id is not null and timestamp is not null
    and action in ('git_commit','git_push','test_build')
  group by session_id, action
""").df()
calls["t0"] = pd.to_datetime(calls.t0, utc=True)
v = con.sql("""
  select session_id, act action, count(*) 止め
  from 'data/derived/veto_labels.parquet'
  where not is_entireio and label_k3 is not null and act in ('git_commit','git_push','test_build')
  group by session_id, act
""").df()
d = calls.merge(v, on=["session_id", "action"], how="left")
d["止め"] = d.止め.fillna(0)
A2T = {a: t for t, (_, a) in TOPIC.items()}
d["対象"] = d.action.map(A2T)


def has_rule(tp, repo, t0):
    s = rules[tp]
    return bool(repo in s.index and s[repo] < t0)


for tp in TOPIC:
    d[f"規則_{tp}"] = [has_rule(tp, r, t) for r, t in zip(d.repo_id, d.t0)]
d["規則"] = [row[f"規則_{row.対象}"] for _, row in d.iterrows()]
print(f"  組 {len(d):,}・セッション {d.session_id.nunique():,}・リポジトリ {d.repo_id.nunique():,}")


def boot(df, f, B=2000):
    us = df.user_id.dropna().unique()
    idx = {u: g.index.values for u, g in df.groupby("user_id")}
    out = []
    for _ in range(B):
        pick = RNG.choice(us, len(us), replace=True)
        out.append(f(df.loc[np.concatenate([idx[u] for u in pick])]))
    out = np.array(out, dtype=float)
    return np.nanpercentile(out, 2.5), np.nanpercentile(out, 97.5), np.nanstd(out)


print("\n== 1. 記述: 対象 × 規則の有無(止め率 permil)==")
rows = []
for (tp, r), g in d.groupby(["対象", "規則"]):
    f = lambda x: x.止め.sum() / x.n.sum() * 1000
    lo, hi, se = boot(g, f)
    rows.append({"対象": tp, "規則": "あり" if r else "なし", "組": len(g), "人": g.user_id.nunique(),
                 "呼び出し": int(g.n.sum()), "止め": int(g.止め.sum()),
                 "止め率(permil)": round(f(g), 2), "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})
t1 = pd.DataFrame(rows)
t1.to_csv("data/derived/rule_vs_stop_topic.csv", index=False)
print(t1.to_string(index=False))

print("\n== 2. 同じセッションの中で対象をまたぐ ==")
rows = []
for name, mapper in [("本物の対応づけ", lambda row: row[f"規則_{row.対象}"]),
                     ("[負の対照] ずらした対応づけ", lambda row: row["規則_push"] if row.対象 == "commit" else (row["規則_テスト"] if row.対象 == "push" else row["規則_commit"]))]:
    x = d.copy()
    x["flag"] = [mapper(r) for _, r in x.iterrows()]
    keep = x.groupby("session_id").flag.nunique() == 2
    x = x[x.session_id.isin(keep[keep].index)].copy()
    if not len(x):
        continue
    per = x.groupby(["session_id", "flag"]).apply(
        lambda g: g.止め.sum() / g.n.sum() * 1000, include_groups=False).unstack()
    per = per.dropna()
    per = per.join(x.groupby("session_id").user_id.first())
    f = lambda s: float(s[True].mean() - s[False].mean())
    lo, hi, se = boot(per.reset_index(), f)
    rows.append({"対応づけ": name, "セッション": len(per), "人": per.user_id.nunique(),
                 "規則あり(permil)": round(per[True].mean(), 2), "規則なし(permil)": round(per[False].mean(), 2),
                 "差(あり−なし)": round(f(per), 2), "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})
t2 = pd.DataFrame(rows)
t2.to_csv("data/derived/rule_vs_stop_within.csv", index=False)
print(t2.to_string(index=False))

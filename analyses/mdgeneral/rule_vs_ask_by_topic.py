"""2026-12-10: 「その対象について md に規則が書いてある」と、エージェントは実行前に人に聞くようになるか。

なぜ
  rule_vs_stop_by_topic.py で「誰が決めるか」の規則と**止め率**を比べたが、E の規則が稀すぎて
  (commit 59・push 20・テスト 45 リポジトリ)MDE 16.5permil に対し率が 4〜9permil で**決められなかった**。
  2 つ直す:
    (a) 結果変数を **聞いてから実行したか**(ask_units の asked)にする。
        「誰が決めるか」の規則が効くなら、まず**聞く**ようになるはずで、止めより直接の結果。
        止めは「聞かずにやった上で人が気づいたとき」しか立たないので、規則の効果が二重に薄まる。
    (b) 対象を ask_units にある 6 つに広げる(commit・push・依存・削除・merge/PR・デプロイ/リリース)。
  あわせて規則の印を 2 通り出す:
    E 誰が決めるか(人の許可・人がやる。policy_topics.py と同じ、精度 16/20)
    P 規則一般   (always/never/must/should/ensure など。commit は 56.7% のリポジトリが持つ)
  主張 93(md を持っているかどうかでは止める率は変わらない)を、**対象の粒度**でやり直すことになる。

やったこと
  単位は **(セッション, 対象) の組**。
  説明変数: **そのセッションが始まる前**に、そのリポジトリの md にその対象の規則(E または P)が足されていたか。
  結果変数: その対象の場面のうち、**実行前に人に聞いた割合**(ask_units の asked)。
  比べ方:
    1. 記述: 対象 × 規則の有無。
    2. **同じセッションの中で対象をまたぐ**: 規則のある対象と無い対象を両方持つセッションだけを使う。
       セッション・人・そのときの作業がまるごと落ちる。
    3. **偽の対応づけ(負の対照)**: 対象と規則の対応を 1 つずらす。差が出たらリポジトリの性質を見ている。
  区間は人を単位の bootstrap 2,000 回・seed 0。MDE も出す。

出力
  data/derived/rule_vs_ask_topic.csv    記述(対象 × 規則の有無 × 印の種類)
  data/derived/rule_vs_ask_within.csv   同じセッションの中での差 + 偽の対応づけ

再現手順
  docker compose run --rm -T app python analyses/mdgeneral/rule_vs_ask_by_topic.py(約 4 分)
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
P = re.compile(
    r"(?i)\b(?:always|never|must|must not|should|should not|do not|don'?t|avoid|ensure|require[sd]?)\b"
    r"|\b(?:rule|policy|convention|standard|guideline|invariant|constraint)s?\b"
    r"|必ず|してはいけない|しないこと|原則|方針|規約")
TOPIC = {
    "commit": (re.compile(r"(?i)\bcommit(?:s|ting|ted)?\b|コミット"), ["git_commit"]),
    "push": (re.compile(r"(?i)\bpush(?:es|ing|ed)?\b|プッシュ"), ["git_push"]),
    "依存": (re.compile(r"(?i)\bdependenc(?:y|ies)\b|\b(?:npm|pip|cargo|yarn|pnpm)\s+(?:install|add)\b|依存"), ["pkg_install"]),
    "削除": (re.compile(r"(?i)\bdelete[sd]?\b|\bremov(?:e|es|ing|ed)\b|\brm -rf\b|削除"), ["delete"]),
    "merge/PR": (re.compile(r"(?i)\bmerg(?:e|es|ing|ed)\b|\bpull request\b|\bPR\b|マージ"), ["gh_pr_create", "gh_pr_merge", "git_merge"]),
    "デプロイ/リリース": (re.compile(r"(?i)\bdeploy(?:s|ing|ment)?\b|\brelease[sd]?\b|\bpublish(?:es|ing|ed)?\b|デプロイ|リリース|本番"), ["deploy", "publish"]),
}
A2T = {a: t for t, (_, acts) in TOPIC.items() for a in acts}


def norm(t):
    s = str(t).strip()
    if s.startswith("```"):
        return ""
    s = WS.sub(" ", MARK.sub("", s)).strip()
    return s if len(s) >= 15 and re.search(r"[\w぀-ヿ一-鿿]", s) else ""


print("== md の規則(対象つき・足された日つき)==")
md = con.sql("select repo_id, date, text from 'data/derived/def_additions.parquet'").df()
md["date"] = pd.to_datetime(md.date, utc=True)
md["line"] = md.text.map(norm)
md = md[md.line != ""].copy()
RULES = {}
# 2026-12-10: P の印は**行の精度が 5/20(25%)**しかない(説明文が always/never/must を含むだけで当たる)。
# リポジトリ単位なら「1 行でも当たれば持っている」より精度が上がるはずなので、
# **3 行以上**当たったリポジトリだけを規則ありとする版(P3)を感度として並べる。
for nm, rx_rule, minline in [("E", E, 1), ("P", P, 1), ("P3", P, 3)]:
    sub = md[md.line.str.contains(rx_rule, regex=True)]
    for tp, (rx, _) in TOPIC.items():
        g = sub[sub.line.str.contains(rx, regex=True)]
        cnt = g.groupby("repo_id").line.nunique()
        ok = cnt[cnt >= minline].index
        RULES[(nm, tp)] = g[g.repo_id.isin(ok)].groupby("repo_id").date.min()
    print(f"  {nm}: " + " / ".join(f"{tp} {len(RULES[(nm,tp)]):,}" for tp in TOPIC) + " リポジトリ")

print("== セッション × 対象(ask_units)==")
a = con.sql(f"""
  select a.session_id, a.user_id, a.act, a.asked, a.ts
  from 'data/derived/ask_units.parquet' a
  where a.act in ({",".join(repr(x) for x in A2T)}) and a.cell != '除外'
""").df()
sess = con.sql("""
  select session_id, any_value(repo_id) repo_id, min(timestamp) t0
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and repo_id is not null and timestamp is not null
  group by session_id
""").df()
sess["t0"] = pd.to_datetime(sess.t0, utc=True)
a = a.merge(sess, on="session_id", how="inner")
a["対象"] = a.act.map(A2T)
d = a.groupby(["session_id", "user_id", "repo_id", "t0", "対象"]).agg(
    場面=("asked", "size"), 聞いた=("asked", "sum")).reset_index()
print(f"  組 {len(d):,}・セッション {d.session_id.nunique():,}・リポジトリ {d.repo_id.nunique():,}・場面 {int(d.場面.sum()):,}")

for nm in ["E", "P", "P3"]:
    for tp in TOPIC:
        s = RULES[(nm, tp)]
        d[f"{nm}_{tp}"] = [bool(r in s.index and s[r] < t) for r, t in zip(d.repo_id, d.t0)]


def boot(df, f, B=2000):
    us = df.user_id.dropna().unique()
    idx = {u: g.index.values for u, g in df.groupby("user_id")}
    out = []
    for _ in range(B):
        pick = RNG.choice(us, len(us), replace=True)
        out.append(f(df.loc[np.concatenate([idx[u] for u in pick])]))
    out = np.array(out, dtype=float)
    return np.nanpercentile(out, 2.5), np.nanpercentile(out, 97.5), np.nanstd(out)


rate = lambda x: x.聞いた.sum() / x.場面.sum() * 100
rows = []
for nm in ["E", "P", "P3"]:
    d["規則"] = [r[f"{nm}_{r.対象}"] for _, r in d.iterrows()]
    for (tp, r), g in d.groupby(["対象", "規則"]):
        lo, hi, se = boot(g, rate)
        rows.append({"印": nm, "対象": tp, "規則": "あり" if r else "なし", "組": len(g), "人": g.user_id.nunique(),
                     "場面": int(g.場面.sum()), "聞いた": int(g.聞いた.sum()), "聞いた割合(%)": round(rate(g), 2),
                     "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})
t1 = pd.DataFrame(rows)
t1.to_csv("data/derived/rule_vs_ask_topic.csv", index=False)
for nm in ["E", "P", "P3"]:
    print(f"\n== 1. 記述({nm} の規則): 対象 × 規則の有無 ==")
    print(t1[t1.印 == nm][["対象", "規則", "組", "人", "場面", "聞いた割合(%)", "95%下", "95%上", "MDE"]].to_string(index=False))

print("\n== 2. 同じセッションの中で対象をまたぐ(対象で中心化)==")
# 2026-12-10: はじめ中心化せずに比べたら、**負の対照のほうが本物より大きく動いた**
# (ずらし +4.36pt [1.72, 7.24] 対 本物 +0.91pt)。対象ごとに聞く割合の土台がまるで違う
# (デプロイ 57% 対 push 7%)ので、「規則あり/なし」が**対象の構成**を拾っていた。
# そこで各組の値から**その対象の全体平均**を引いてから比べる(対象の土台を落とす)。
tmean = d.groupby("対象").apply(lambda g: g.聞いた.sum() / g.場面.sum() * 100, include_groups=False)
print("  対象ごとの聞いた割合(土台): " + " / ".join(f"{k} {v:.1f}%" for k, v in tmean.items()))
TL = list(TOPIC)
SHIFT = {t: TL[(i + 1) % len(TL)] for i, t in enumerate(TL)}
rows = []
for nm in ["E", "P", "P3"]:
    for label, mp in [("本物", lambda r, nm=nm: r[f"{nm}_{r.対象}"]),
                      ("[負の対照] ずらし", lambda r, nm=nm: r[f"{nm}_{SHIFT[r.対象]}"])]:
        x = d.copy()
        x["flag"] = [mp(r) for _, r in x.iterrows()]
        keep = x.groupby("session_id").flag.nunique() == 2
        x = x[x.session_id.isin(keep[keep].index)]
        if not len(x):
            continue
        x = x.assign(y=x.聞いた / x.場面 * 100)
        x["y"] = x.y - x.対象.map(tmean)          # 対象で中心化
        x["w"] = x.場面
        per = x.groupby(["session_id", "flag"]).apply(
            lambda g: float((g.y * g.w).sum() / g.w.sum()), include_groups=False).unstack().dropna()
        per = per.join(x.groupby("session_id").user_id.first())
        f = lambda s: float(s[True].mean() - s[False].mean())
        lo, hi, se = boot(per.reset_index(), f)
        rows.append({"印": nm, "対応づけ": label, "セッション": len(per), "人": per.user_id.nunique(),
                     "規則あり(%)": round(per[True].mean(), 2), "規則なし(%)": round(per[False].mean(), 2),
                     "差(あり−なし,pt)": round(f(per), 2), "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})
t2 = pd.DataFrame(rows)
t2.to_csv("data/derived/rule_vs_ask_within.csv", index=False)
print(t2.to_string(index=False))

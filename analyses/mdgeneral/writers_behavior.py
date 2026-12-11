"""2026-12-10: 「誰が決めるか」を書く人は、行動も違うのか。

なぜ
  主張 107 で「誰が決めるかを書くかどうかは人の習慣」(70.1% は 1 つも書かず、15.3% はどこでも書く)と分かった。
  では**書く人は行動も違うのか**。
    書く人がよく止める   → 書くのは慎重な人の印で、書くこと自体が効いているわけではない(代替ではなく併存)
    書く人は止めない     → 書くことが止めの代わりになっている(代替)
    変わらない           → 書くことは行動と無関係
  主張 100・101 は「規則があるリポジトリかどうか」で見たが、ここは**人**で見る。
  主張 107 の著者(commit author)はログの user_id と繋がらないので、
  **ログの中で md に書いた人**(md_writes のセッションの user_id)で person 単位にする。

やったこと
  人を 3 群に分ける(補っていない user_id だけ、entireio を除く):
    E を書いた人   … 自分のセッションで md に「誰が決めるか」の行(E の印・向きを直した版)を書いた
    md は書くが E は書かない人
    md を書かない人
  結果(すべてその人のすべてのセッションから。**書いたセッション自体は除く**。
        書いた直後の行動が混ざると機械的に結びつくため):
    止める率(permil)    … veto_labels の止め / 呼び出し
    聞いた割合(%)        … ask_units の asked
    自分で commit した割合(%) … self_commit_from_log の log_human(evaluable なセッション)
  区間は人を単位の bootstrap 2,000 回・seed 0。MDE も出す。

出力
  data/derived/writers_behavior.csv

再現手順
  docker compose run --rm -T app python analyses/mdgeneral/writers_behavior.py(約 3 分)
"""
import re

import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)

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

print("== セッションと人 ==")
s = con.sql("""
  select session_id, any_value(user_id) user_id, count(*) calls,
         sum(case when perm_mode in ('bypassPermissions','auto','acceptEdits','dontAsk') then 1 else 0 end) 自動系,
         sum(case when perm_mode is not null then 1 else 0 end) モード既知
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and user_id is not null
  group by session_id
""").df()
print(f"  セッション {len(s):,}・人 {s.user_id.nunique():,}")

w = con.sql("select session_id, text from 'data/derived/md_writes.parquet'").df()
w["isE"] = w.text.fillna("").str.contains(E, regex=True) & ~w.text.fillna("").str.contains(NEG, regex=True)
ws = w.groupby("session_id").agg(書いた=("text", "size"), E=("isE", "max")).reset_index()
s = s.merge(ws, on="session_id", how="left")
s["書いた"] = s.書いた.fillna(0)
s["E"] = s.E.fillna(False).astype(bool)
grp = s.groupby("user_id").agg(E書いた=("E", "max"), md書いた=("書いた", "max")).reset_index()
grp["群"] = np.where(grp.E書いた, "E を書いた人",
                    np.where(grp.md書いた > 0, "md は書くが E は書かない", "md を書かない"))
print(grp.群.value_counts().to_string())

# 書いたセッションは落とす
keep = s[s.書いた == 0][["session_id", "user_id", "calls", "自動系", "モード既知"]].copy()
keep = keep.merge(grp[["user_id", "群"]], on="user_id", how="left")
print(f"  書いたセッションを除いた後 {len(keep):,} セッション・人 {keep.user_id.nunique():,}")

v = con.sql("""select session_id, count(*) 止め from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null group by 1""").df()
a = con.sql("""select session_id, count(*) 場面, sum(case when asked then 1 else 0 end) 聞いた
               from 'data/derived/ask_units.parquet' where cell != '除外' group by 1""").df()
sc = con.sql("""select session_id, log_human from 'data/derived/self_commit_from_log.parquet'
                where evaluable""").df()
sc["自分で"] = sc.log_human.astype(bool)
k = keep.merge(v, on="session_id", how="left").merge(a, on="session_id", how="left").merge(
    sc[["session_id", "自分で"]], on="session_id", how="left")
for c in ["止め", "場面", "聞いた"]:
    k[c] = k[c].fillna(0)


def boot(df, f, B=2000):
    us = df.user_id.unique()
    idx = {u: g.index.values for u, g in df.groupby("user_id")}
    out = []
    for _ in range(B):
        pick = RNG.choice(us, len(us), replace=True)
        out.append(f(df.loc[np.concatenate([idx[u] for u in pick])]))
    out = np.array(out, dtype=float)
    return np.nanpercentile(out, 2.5), np.nanpercentile(out, 97.5), np.nanstd(out)


MET = {
    "止める率(permil)": lambda x: x.止め.sum() / max(x.calls.sum(), 1) * 1000,
    "聞いた割合(%)": lambda x: x.聞いた.sum() / x.場面.sum() * 100 if x.場面.sum() else np.nan,
    "自分で commit(%)": lambda x: x.自分で.dropna().mean() * 100 if x.自分で.notna().any() else np.nan,
}
# 2026-12-10: 群で 1 人あたりのセッション数がまるで違う(E を書いた人 39 / md を書かない 4.4)。
# 使い込みは止める率を下げることが分かっている(主張 38・86)ので、**セッション数の帯で層をそろえた版**も出す。
cnt = k.groupby("user_id").session_id.size()
k["使い込み"] = k.user_id.map(pd.cut(cnt, [0, 2, 9, 10**9], labels=["1-2", "3-9", "10+"]))
print("\n  1 人あたりのセッション数(中央値): " +
      " / ".join(f"{g} {cnt[k[k.群==g].user_id.unique()].median():.0f}" for g in k.群.unique()))
print(pd.crosstab(k.群, k.使い込み).to_string())

rows = []
for seg, g in k.groupby("群"):
    for nm, f in MET.items():
        lo, hi, se = boot(g, f)
        rows.append({"群": seg, "人": g.user_id.nunique(), "セッション": len(g), "指標": nm,
                     "値": round(f(g), 2), "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})
for (use, seg), g in k[k.使い込み.notna()].groupby(["使い込み", "群"], observed=True):
    if g.user_id.nunique() < 10:
        continue
    for nm, f in MET.items():
        lo, hi, se = boot(g, f)
        rows.append({"群": f"[{use}] {seg}", "人": g.user_id.nunique(), "セッション": len(g), "指標": nm,
                     "値": round(f(g), 2), "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})
# 2026-12-10: perm_mode をそろえた版。自動系モードは確認画面の出方を変えるので、
# 止める率の勾配がモードの構成で説明できないかを確かめる。モードが分かる呼び出しのあるセッションだけ。
kk = k[(k.使い込み == "10+") & (k.モード既知 > 0)].copy()
kk["モード"] = np.where(kk.自動系 / kk.モード既知 >= 0.5, "自動系が主", "確認系が主")
print("\n== perm_mode をそろえる(帯 10+、モードが分かるセッションだけ)==")
print(pd.crosstab(kk.群, kk.モード).to_string())
for mode, gm in kk.groupby("モード"):
    for seg, g in gm.groupby("群"):
        if g.user_id.nunique() < 10:
            continue
        for nm, f in MET.items():
            lo, hi, se = boot(g, f)
            rows.append({"群": f"[10+/{mode}] {seg}", "人": g.user_id.nunique(), "セッション": len(g), "指標": nm,
                         "値": round(f(g), 2), "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})

t = pd.DataFrame(rows)
t.to_csv("data/derived/writers_behavior.csv", index=False)
for nm in MET:
    print(f"\n== {nm} ==")
    print(t[t.指標 == nm][["群", "人", "セッション", "値", "95%下", "95%上", "MDE"]].to_string(index=False))

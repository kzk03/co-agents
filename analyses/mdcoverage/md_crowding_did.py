"""2026-12-10: md が厚くなったことで、判断の発話は減るか(差の差)。

なぜ
  md_crowding.py で「同じリポジトリの中で薄いとき/厚いとき」を比べたが、
  **負の対照(bash 率)まで動いてしまった**(+0.70pt [0.05, 1.37])。
  薄い/厚いの分け方が、そのリポジトリの前半/後半とほぼ同じになっているため、
  md の効果と「使い慣れ・時期」の流れが混ざる。そこで**差の差**にする。

やったこと
  単位はセッション(人が打った発話だけ。貼り付け・別エージェントの差し込みは除く)。
  各リポジトリのセッションを時刻順に並べ、**md が大きく増えた境目**を探す:
    処理群 = セッション k と k+1 の間で md の行が **+10 行以上**増えたリポジトリ。その境目が事件。
    対照群 = 同じリポジトリ内の並び位置をそろえるため、事件を持たないリポジトリに
            **偽の事件**(セッションの中央)を置く。
  前後 2 セッションずつの窓で、
    差の差 = (処理群の後 − 処理群の前) − (対照群の後 − 対照群の前)
  を取る。区間は**人を単位**の bootstrap 2,000 回・seed 0。MDE も出す。
  負の対照として bash 率にも同じ差の差を当てる(ここで差が出たら設計が疑わしい)。

  注意: md が増えるのは人が「書いといて」と頼んだ結果でもあるので、**事件は内生**。
  だから「md を厚くすれば判断の発話が減る」という因果は主張しない。
  ここで見るのは「厚くなった後、判断の発話が実際に減ったか」という事実関係だけ。

出力
  data/derived/md_crowding_did.csv

再現手順
  docker compose run --rm -T app python analyses/mdcoverage/md_crowding_did.py(約 3 分)
"""
import os
import re

import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)
G, W = 10, 2  # md の増え方のしきい、前後の窓(セッション数)

ASKW = re.compile(
    r"(?i)\b(?:remember|memoriz)\w*\b"
    r"|\bcommit\b[^.!?]{0,40}?\bto\b[^.!?]{0,20}?\bmemory\b"
    r"|\b(?:add|append|put|write|save|store|record|note)\b[^.!?]{0,60}?"
    r"\b(?:to|in|into)\b[^.!?]{0,20}?\b(?:claude\.md|agents\.md|gemini\.md|memory|instructions?)\b"
    r"|\bupdate\b[^.!?]{0,30}?\b(?:claude\.md|agents\.md|memory)\b"
    r"|書いといて|書いておいて|覚えておいて|追記して")
JUDGE = re.compile(
    r"(?i)\b(?:always|never|must|should|don'?t|do not|only (?:when|if|after))\b"
    r"|\bask (?:me|first|before)\b|\bwe (?:use|don'?t use|will not|won'?t)\b"
    r"|\blet'?s (?:go with|use|not)\b|\bfrom now on\b|\bgoing forward\b"
    r"|\brule\b|\bpolicy\b|\bconvention\b"
    r"|しないで|してから|使う|やめ|必ず|今後は")
PASTE = re.compile(r"teammate-message|tool exec_command result|^\s*(?:#|```|/\w+\b)", re.M)

s = con.sql("""
  select session_id, any_value(user_id) user_id, any_value(repo_id) repo_id,
         min(timestamp) t0, count(*) calls,
         sum(case when action='bash_other' then 1 else 0 end) bash
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and repo_id is not null and timestamp is not null
  group by session_id
""").df()
s["t0"] = pd.to_datetime(s.t0, utc=True)

md = con.sql("select repo_id, date from 'data/derived/def_additions.parquet'").df()
md["date"] = pd.to_datetime(md.date, utc=True)
acc = []
for rid, g in s.groupby("repo_id"):
    d = np.sort(md.loc[md.repo_id == rid, "date"].values) if (md.repo_id == rid).any() else np.array([], dtype="datetime64[ns]")
    acc.append(pd.Series(np.searchsorted(d, g.t0.values, side="left"), index=g.index))
s["md行"] = pd.concat(acc).reindex(s.index).fillna(0).astype(int)

p = con.sql("""
  select session_id, content from 'data/swe-chat/conversations.parquet'
  where turn_type='user_prompt' and content is not null and content not like '<%'
""").df()
p = p[(p.content.str.len() < 600) & (~p.content.str.match(r"\s*[#`]")) & (~p.content.str.contains(PASTE, regex=True))].copy()
p["ask"] = p.content.map(lambda t: bool(ASKW.search(str(t))))
p["jud"] = p.content.map(lambda t: bool(JUDGE.search(str(t))))
a = p.groupby("session_id").agg(発話=("content", "size"), 頼み=("ask", "sum"), 判断=("jud", "sum")).reset_index()
s = s.merge(a, on="session_id", how="left")
s[["発話", "頼み", "判断"]] = s[["発話", "頼み", "判断"]].fillna(0)
s = s[s.発話 > 0].sort_values(["repo_id", "t0"]).copy()
print(f"セッション {len(s):,}・リポジトリ {s.repo_id.nunique():,}")

# ---- 事件を探す ----
rows = []
for rid, g in s.groupby("repo_id"):
    g = g.reset_index(drop=True)
    if len(g) < 2 * W:
        continue
    d = g.md行.diff().fillna(0).values
    cand = [i for i in range(W, len(g) - W + 1) if d[i] >= G]
    if cand:
        k, grp = cand[0], "処理"           # 最初の大きな増え
    else:
        k, grp = len(g) // 2, "対照"       # 偽の事件
        if g.md行.iloc[-1] - g.md行.iloc[0] >= G:
            continue                       # 少しずつ増えたリポジトリは対照にしない
    pre, post = g.iloc[k - W:k], g.iloc[k:k + W]
    if not len(pre) or not len(post):
        continue
    rows.append({
        "repo_id": rid, "user_id": g.user_id.iloc[0], "群": grp, "md増": float(d[k]) if cand else 0.0,
        "前_判断": pre.判断.sum() / pre.発話.sum(), "後_判断": post.判断.sum() / post.発話.sum(),
        "前_頼み": pre.頼み.sum() / pre.発話.sum(), "後_頼み": post.頼み.sum() / post.発話.sum(),
        "前_bash": pre.bash.sum() / max(pre.calls.sum(), 1), "後_bash": post.bash.sum() / max(post.calls.sum(), 1),
    })
e = pd.DataFrame(rows)
print(e.群.value_counts().to_string())
print(f"処理群の md の増え方(中央値) {e.loc[e.群=='処理','md増'].median():.0f} 行")


def did(d, pre, post):
    t, c = d[d.群 == "処理"], d[d.群 == "対照"]
    if not len(t) or not len(c):
        return np.nan
    return ((t[post].mean() - t[pre].mean()) - (c[post].mean() - c[pre].mean())) * 100


def boot(d, f, B=2000):
    us = d.user_id.dropna().unique()
    idx = {u: g.index.values for u, g in d.groupby("user_id")}
    out = []
    for _ in range(B):
        pick = RNG.choice(us, len(us), replace=True)
        out.append(f(d.loc[np.concatenate([idx[u] for u in pick])]))
    out = np.array(out, dtype=float)
    return np.nanpercentile(out, 2.5), np.nanpercentile(out, 97.5), np.nanstd(out)


res = []
for nm, pre, post in [("判断の発話/人の発話", "前_判断", "後_判断"),
                      ("書けと頼んだ/人の発話", "前_頼み", "後_頼み"),
                      ("[負の対照] bash 率", "前_bash", "後_bash")]:
    f = lambda d, a=pre, b=post: did(d, a, b)
    lo, hi, se = boot(e, f)
    t, c = e[e.群 == "処理"], e[e.群 == "対照"]
    res.append({"指標": nm,
                "処理 前(%)": round(t[pre].mean() * 100, 2), "処理 後(%)": round(t[post].mean() * 100, 2),
                "対照 前(%)": round(c[pre].mean() * 100, 2), "対照 後(%)": round(c[post].mean() * 100, 2),
                "差の差(pt)": round(f(e), 2), "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})
t = pd.DataFrame(res)
t.to_csv("data/derived/md_crowding_did.csv", index=False)
print(f"\n== 差の差(処理 {int((e.群=='処理').sum())} / 対照 {int((e.群=='対照').sum())} リポジトリ、前後 {W} セッション)==")
print(t.to_string(index=False))

"""2026-12-10: 「判断が会話に出てくるのは、md が整備されていなかったからではないか」を確かめる。

なぜ
  ユーザーの指摘: 「会話から判断が抽出できたのは md が整備されていなかったからと言う説もあるよね」。
  これはこれまでの結果の**解釈をひっくり返す**。もし md が厚いリポジトリで判断の発話が減るなら、
  会話に出る判断は「md で代替できる部分」であり、Human.md を作る意味が立つ。
  逆に md が厚くても減らないなら、会話に出る判断は**md では吸収できない種類**で、
  「書けば済む」話ではなくなる(= 人の役割が残る、という本研究の主旨に直結する)。

やったこと
  単位はセッション(SWE-chat、entireio を除く、リポジトリが分かるもの)。
  説明変数: **セッションが始まる前**にそのリポジトリの md(CLAUDE.md/AGENTS.md 等)に足されていた行数
            (def_additions の date < セッション開始)。0 / 1-9 / 10-49 / 50+ の 4 段(用量反応)。
            注: def_additions は「足された行」なので後で消された行も含む(厚さを多めに見る向き)。
  結果変数:
    (a) 書けと頼んだ   … そのセッションの人の発話に ASKW(md に書いといて)が出たか
    (b) 判断の発話     … E/P/X の印(下の JUDGE。Kruchten の 3 分類に寄せた粗い印)が出たか
    (c) 止めた率       … veto_labels の止めが呼び出しあたり何 permil か
  比べ方:
    1. リポジトリをまたぐ比べ(段ごとの率)。
    2. **同じリポジトリの中**での比べ(リポジトリを固定し、薄いとき/厚いときのセッションを対比)。
       リポジトリの性質(言語・規模・人)で説明がつく分を落とす。
    3. 負の対照: md の厚さは bash の呼び出し率を予測しないはず。ここで差が出たら印か設計が疑わしい。
  区間は人を単位にした bootstrap 2,000 回・seed 0。MDE も出す。

出力
  data/derived/md_crowding.csv        段ごとの率(リポジトリまたぎ)
  data/derived/md_crowding_within.csv 同じリポジトリの中での対比

再現手順
  docker compose run --rm -T app python analyses/mdcoverage/md_crowding.py(約 3 分)
"""
import os
import re

import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)

ASKW = re.compile(
    r"(?i)\b(?:remember|memoriz)\w*\b"
    r"|\bcommit\b[^.!?]{0,40}?\bto\b[^.!?]{0,20}?\bmemory\b"
    r"|\b(?:add|append|put|write|save|store|record|note)\b[^.!?]{0,60}?"
    r"\b(?:to|in|into)\b[^.!?]{0,20}?\b(?:claude\.md|agents\.md|gemini\.md|memory|instructions?)\b"
    r"|\bupdate\b[^.!?]{0,30}?\b(?:claude\.md|agents\.md|memory)\b"
    r"|書いといて|書いておいて|覚えておいて|追記して")

# E executive(誰が・どの道具で・どう進めるか)/ P property(規則・制約)/ X existence(在る・在らない)
JUDGE = re.compile(
    r"(?i)\b(?:always|never|must|should|don'?t|do not|only (?:when|if|after))\b"
    r"|\bask (?:me|first|before)\b|\bwe (?:use|don'?t use|will not|won'?t)\b"
    r"|\blet'?s (?:go with|use|not)\b|\bfrom now on\b|\bgoing forward\b"
    r"|\brule\b|\bpolicy\b|\bconvention\b"
    r"|しないで|してから|使う|やめ|必ず|今後は")

print("== セッションを作る ==")
s = con.sql("""
  select session_id, any_value(user_id) user_id, any_value(repo_id) repo_id,
         min(timestamp) t0, count(*) calls,
         sum(case when action='bash_other' then 1 else 0 end) bash
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and repo_id is not null and timestamp is not null
  group by session_id
""").df()
print(f"  セッション {len(s):,}・リポジトリ {s.repo_id.nunique():,}")

print("== セッション開始前の md の行数 ==")
md = con.sql("select repo_id, date from 'data/derived/def_additions.parquet'").df()
md["date"] = pd.to_datetime(md.date, utc=True)
s["t0"] = pd.to_datetime(s.t0, utc=True)
mdn = []
for rid, g in s.groupby("repo_id"):
    d = np.sort(md.loc[md.repo_id == rid, "date"].values) if (md.repo_id == rid).any() else np.array([], dtype="datetime64[ns]")
    mdn.append(pd.Series(np.searchsorted(d, g.t0.values, side="left"), index=g.index))
s["md行"] = pd.concat(mdn).reindex(s.index).fillna(0).astype(int)
s["段"] = pd.cut(s.md行, [-1, 0, 9, 49, 10**9], labels=["0", "1-9", "10-49", "50+"])
print(s.段.value_counts().sort_index().to_string())

print("== 人の発話の印 ==")
p = con.sql("""
  select session_id, content from 'data/swe-chat/conversations.parquet'
  where turn_type='user_prompt' and content is not null and content not like '<%'
""").df()
# 2026-12-10: 印の精度を 20 件読んだら 5/20(25%)しかなく、誤りの大半は**人が書いた発話ではない**
# (計画書やレビュー結果の貼り付け、スラッシュコマンドの定義、別の Claude セッションからの差し込み、ツール出力)。
# 人が自分で打った短い発話だけに絞る。
PASTE = re.compile(r"teammate-message|tool exec_command result|^\s*(?:#|```|/\w+\b)", re.M)
p = p[(p.content.str.len() < 600) & (~p.content.str.match(r"\s*[#`]")) & (~p.content.str.contains(PASTE, regex=True))].copy()
print(f"  人が打ったとみなす発話 {len(p):,}")
p["ask"] = p.content.map(lambda t: bool(ASKW.search(str(t))))
p["jud"] = p.content.map(lambda t: bool(JUDGE.search(str(t))))
a = p.groupby("session_id").agg(発話=("content", "size"), 書けと頼んだ=("ask", "max"), 判断の発話=("jud", "max"),
                                判断の発話数=("jud", "sum")).reset_index()
s = s.merge(a, on="session_id", how="left")
s[["発話", "判断の発話数"]] = s[["発話", "判断の発話数"]].fillna(0)
s[["書けと頼んだ", "判断の発話"]] = s[["書けと頼んだ", "判断の発話"]].fillna(False).astype(bool)

v = con.sql("select session_id, count(*) 止め from 'data/derived/veto_labels.parquet' where label_k3 is not null group by session_id").df()
s = s.merge(v, on="session_id", how="left")
s["止め"] = s.止め.fillna(0)
s = s[s.発話 > 0].copy()
print(f"  発話のあるセッション {len(s):,}")


def boot(d, f, B=2000):
    us = d.user_id.dropna().unique()
    idx = {u: g.index.values for u, g in d.groupby("user_id")}
    out = []
    for _ in range(B):
        pick = RNG.choice(us, len(us), replace=True)
        out.append(f(d.loc[np.concatenate([idx[u] for u in pick])]))
    out = np.array(out, dtype=float)
    return np.nanpercentile(out, 2.5), np.nanpercentile(out, 97.5), np.nanstd(out)


MET = {
    "書けと頼んだ率(%)": lambda d: d.書けと頼んだ.mean() * 100,
    "判断の発話のあるセッション(%)": lambda d: d.判断の発話.mean() * 100,
    "判断の発話/人の発話(%)": lambda d: d.判断の発話数.sum() / d.発話.sum() * 100,
    "止め(permil)": lambda d: d.止め.sum() / d.calls.sum() * 1000,
    "[負の対照] bash(%)": lambda d: d.bash.sum() / d.calls.sum() * 100,
}
rows = []
for seg, g in s.groupby("段", observed=True):
    for name, f in MET.items():
        lo, hi, se = boot(g, f)
        rows.append({"段": seg, "指標": name, "セッション": len(g), "人": g.user_id.nunique(),
                     "値": round(f(g), 2), "95%下": round(lo, 2), "95%上": round(hi, 2),
                     "MDE": round(2.8 * se, 2)})
t = pd.DataFrame(rows)
t.to_csv("data/derived/md_crowding.csv", index=False)
print("\n== 段ごと(リポジトリまたぎ)==")
for name in MET:
    print("\n" + name)
    print(t[t.指標 == name][["段", "セッション", "人", "値", "95%下", "95%上", "MDE"]].to_string(index=False))

print("\n== 同じリポジトリの中(薄いとき vs 厚いとき)==")
# 同じリポジトリで md行 の中央値をまたぐセッションを持つリポジトリだけ
w = []
for rid, g in s.groupby("repo_id"):
    if g.md行.nunique() < 2 or len(g) < 4:
        continue
    m = g.md行.median()
    lo_, hi_ = g[g.md行 <= m], g[g.md行 > m]
    if not len(lo_) or not len(hi_):
        continue
    w.append({"repo_id": rid, "user_id": g.user_id.iloc[0], "n": len(g),
              "薄_頼んだ": lo_.書けと頼んだ.mean(), "厚_頼んだ": hi_.書けと頼んだ.mean(),
              "薄_判断": lo_.判断の発話.mean(), "厚_判断": hi_.判断の発話.mean(),
              "薄_率": lo_.判断の発話数.sum() / max(lo_.発話.sum(), 1), "厚_率": hi_.判断の発話数.sum() / max(hi_.発話.sum(), 1),
              "薄_bash": lo_.bash.sum() / max(lo_.calls.sum(), 1), "厚_bash": hi_.bash.sum() / max(hi_.calls.sum(), 1),
              "薄_止め": lo_.止め.sum() / max(lo_.calls.sum(), 1), "厚_止め": hi_.止め.sum() / max(hi_.calls.sum(), 1)})
w = pd.DataFrame(w)
print(f"  対象リポジトリ {len(w):,}")
rows = []
for a_, b_, nm in [("薄_頼んだ", "厚_頼んだ", "書けと頼んだ率"), ("薄_判断", "厚_判断", "判断の発話のあるセッション"), ("薄_率", "厚_率", "判断の発話/人の発話"),
                   ("薄_止め", "厚_止め", "止め率"),
                   ("薄_bash", "厚_bash", "[負の対照] bash 率")]:
    f = lambda d, a_=a_, b_=b_: (d[b_].mean() - d[a_].mean()) * 100
    lo, hi, se = boot(w, f)
    rows.append({"指標": nm, "リポジトリ": len(w), "薄い(%)": round(w[a_].mean() * 100, 2),
                 "厚い(%)": round(w[b_].mean() * 100, 2), "差(厚-薄,pt)": round(f(w), 2),
                 "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})
t2 = pd.DataFrame(rows)
jj = p[p.jud].sample(20, random_state=0)[["session_id", "content"]].copy()
jj["content"] = jj.content.map(lambda t: " ".join(str(t).split())[:300])
jj["判定"] = ""
jj.to_csv("data/derived/audit_samples/md_crowding_judge_marker.tsv", sep="\t", index=False)
print("\n印の精度確認用に 20 件を data/derived/audit_samples/md_crowding_judge_marker.tsv に書いた")
t2.to_csv("data/derived/md_crowding_within.csv", index=False)
print(t2.to_string(index=False))

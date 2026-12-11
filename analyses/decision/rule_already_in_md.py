"""2026-12-12: 会話で言われた規則は、既にその md に書いてあるか。

なぜ
  「人の判断は md にできない」で終わると、**負の結果だけ**になる。
  だが主張 177・178 で「止めの 16.0% は規則の形で言われている」と分かっている。
  問いは **「書けないのか」ではなく「書けるのに拾っていないのか」**。
  言われた規則が**既にその md に書いてあった**なら、書いても守られないという話になる(主張 100・101 と整合)。
  **書いていなければ、拾って足す余地がある** —— 研究は処方に進める。

やったこと
  規則の形の止め(主張 178 の 248 件)について、そのセッションのリポジトリの md と突き合わせる。
  突き合わせは主張 105 の `stop_vs_md.py` と同じ考え方:
    そのリポジトリの md の行から、**規則の言葉と語が重なる行**を候補として出す
    (内容語の重なり。ストップワードを除く)
  3 つに分ける:
    既に書いてある … 候補の中に、同じことを言っている行がある(重なりが強い)
    近いことは書いてある … 重なりはあるが弱い
    書いていない … 候補が出ない
  **目で確かめる**: 「既に書いてある」と判定したものを 20 件読む(重なりだけでは意味の一致は言えない)。

出力
  data/derived/rule_already_in_md.csv
  data/derived/audit_samples/rule_already_in_md.tsv

再現手順
  docker compose run --rm -T app python analyses/decision/rule_already_in_md.py(約 5 分)
"""
import os
import re

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
os.makedirs(f"{OUT}/audit_samples", exist_ok=True)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
PASTE = re.compile(r"teammate-message|tool exec_command result|^\s*(?:#|```|/\w+\b)", re.M)
RULE = re.compile(r"(?i)\b(?:don'?t|do not|never|always|should|must|instead of|rather than)\b"
                  r"|使わ|使って|してから|ではなく|必ず|いつも|やめ")
STOP = set("""the a an and or but if then of to in on at for with by from as is are was were be been
being do does did not no we you i it this that these those should must can could would will shall
just only also very more most some any all each other than instead rather please let lets ok okay
use used using make makes made get gets got go goes going want wants need needs""".split())
WORD = re.compile(r"[A-Za-z][\w.\-/]{2,}")


def content(s):
    return {w.lower() for w in WORD.findall(str(s)) if w.lower() not in STOP}


MARK = re.compile(r"^\s*(?:#{1,6}\s*|[-*+]\s+|\d+[.)]\s+|>\s*)+")
WS = re.compile(r"\s+")
ent = con.sql("select distinct repo_id from 'data/derived/tool_calls_cond.parquet' where is_entireio").df()
md = con.sql("select repo_id, text from 'data/derived/def_additions.parquet'").df()
md = md[~md.repo_id.isin(ent.repo_id)].copy()
md["line"] = md.text.map(lambda t: WS.sub(" ", MARK.sub("", str(t))).strip())
md = md[md.line.str.len() >= 15].drop_duplicates(["repo_id", "line"])
md["w"] = md.line.map(content)
MD = {r: list(zip(g.line, g.w)) for r, g in md.groupby("repo_id")}
print(f"== md の行 {len(md):,}・リポジトリ {len(MD):,} ==")

v = con.sql("""select session_id, user_id, repo_id, act, reason_text
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null
                 and length(coalesce(reason_text,'')) >= 10""").df()
v = v[(v.reason_text.str.len() < 300) & (~v.reason_text.str.match(r"\s*[#`]"))
      & (~v.reason_text.str.contains(PASTE, regex=True))]
r = v[v.reason_text.str.contains(RULE, regex=True)].copy()
r["言葉"] = r.reason_text.map(lambda x: " ".join(str(x).split()))
r = r.drop_duplicates("言葉")
r["md あり"] = r.repo_id.isin(MD)
print(f"  規則の形の止め {len(r):,}・そのうち md のあるリポジトリ {int(r['md あり'].sum()):,}")
r = r[r["md あり"]].reset_index(drop=True)

best = []
for x in r.itertuples():
    w = content(x.言葉)
    if not w:
        best.append(("", 0.0))
        continue
    bl, bs = "", 0.0
    for line, lw in MD.get(x.repo_id, []):
        if not lw:
            continue
        s = len(w & lw) / len(w)
        if s > bs:
            bl, bs = line, s
    best.append((bl, bs))
r["近い md の行"] = [b[0] for b in best]
r["重なり"] = [round(b[1], 3) for b in best]
r["判定"] = np.where(r.重なり >= 0.5, "既に書いてある(候補)",
                      np.where(r.重なり >= 0.25, "近いことは書いてある", "書いていない"))
t = r.判定.value_counts().reindex(["既に書いてある(候補)", "近いことは書いてある", "書いていない"]).fillna(0).astype(int)
print("\n== 言われた規則は、既にその md に書いてあるか(語の重なりで判定)==")
print(pd.DataFrame({"件数": t, "割合(%)": (t / len(r) * 100).round(1)}).to_string())
print(f"  重なりの四分位: {[round(x,2) for x in r.重なり.quantile([.25,.5,.75])]}")

a = pd.concat([r[r.判定 == "既に書いてある(候補)"].head(12),
               r[r.判定 == "近いことは書いてある"].sample(min(8, (r.判定 == "近いことは書いてある").sum()),
                                                        random_state=0)])
a["人の言葉"] = a.言葉.str[:130]
a["md の行"] = a["近い md の行"].str[:130]
a[["act", "判定", "重なり", "人の言葉", "md の行"]].assign(目で見た判定="").to_csv(
    f"{OUT}/audit_samples/rule_already_in_md.tsv", sep="\t", index=False)
pd.DataFrame({"判定": t.index, "件数": t.values, "割合(%)": (t / len(r) * 100).round(1).values}).to_csv(
    f"{OUT}/rule_already_in_md.csv", index=False)
print(f"\n{OUT}/rule_already_in_md.csv と 読む用 {len(a)} 件を書いた")

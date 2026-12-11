"""2026-12-10: 「md に書いといて」の抽出が、どれだけ取りこぼしているか(再現率)を測る。

なぜ
  ユーザー: 「全ログ見たの？？その上で？？マッチングで抽出しただけじゃないの」。
  そのとおりで、主張 92・94 とこれまでの「誰が決めるか は 5 文(2%)」は**正規表現が当たったものだけ**を数えていた。
  当たったものの中身(精度)は読んで確かめたが、**当たらなかったものに何が入っていたか(再現率)は一度も見ていない**。
  さらに 2026-12-10 に当たらなかった側を 40 件読んだところ、取りこぼしよりも
  **分類が狭すぎた**(「誰が決めるか」しか judgment と数えていなかった)ほうが効いていた。

やったこと
  取りこぼし集合を**発話単位・文単位**で正しく作る(前回はセッション単位で除いていて、
  同じセッションの別発話が当たっていれば負例から外れてしまい、負例集合が汚れていた)。

  層 N1  頼まれた=false の書き込み        … 人が頼んだのに ASKW(md_writes.py)が当たらなかったものはどれだけあるか
  層 N2  頼まれた=true・その発話に頼みの文が取れなかったもの … write_requests.py の ASKW の取りこぼし
  層 N3  頼みの文は取れたが「誰が決めるか」でないとしたもの   … DEC の取りこぼし + 分類の狭さ

  各層から seed 0 で無作為に抜き、ユーザー(注釈者 1 人)が読んで、下の分類を付ける。

分類(先行研究に合わせた)
  Kruchten (2004) "An Ontology of Architectural Design Decisions in Software-Intensive Systems" の 3 分類を使う。
    E  executive (pericrisis) … 誰が・どの道具で・どう進めるか。人の許可、人がやる、はここ。
    P  property  (diacrisis)  … 規則(肯定)と制約(否定)。「後方互換は気にしない」「カバレッジ 100%」はここ。
    X  existence (ontocrisis) … 何が在る/在らない。「このライブラリを使う」「作らない」。ban decision を含む。
    -  判断でない … 手順の写し・丸投げ・雑談
  Kruchten の実測では existence 65%・executive 27%・property 8%。この偏りと比べられる。

出力
  data/derived/audit_samples/mdrecall_N{1,2,3}.tsv   読む用(判定は空欄)
  data/derived/mdrecall_summary.csv                  判定を入れたあとの集計(第 2 段)

再現手順
  第 1 段 docker compose run --rm -T app python analyses/mdrecall/recall_audit.py
  第 2 段 判定を tsv の 判定 列に入れて、同じコマンドをもう一度(判定が埋まっていれば集計まで出す)
"""
import os
import re

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived/audit_samples"
os.makedirs(OUT, exist_ok=True)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

w = con.sql("select * from 'data/derived/md_writes.parquet'").df()
req = pd.read_csv("data/derived/write_requests.csv")

# write_requests.py と同じ ASKW(ここで再掲して、同じ式で負例を作る)
ASKW = re.compile(
    r"(?i)\b(?:remember|memoriz)\w*\b"
    r"|\bcommit\b[^.!?]{0,40}?\bto\b[^.!?]{0,20}?\bmemory\b"
    r"|\b(?:add|append|put|write|save|store|record|note)\b[^.!?]{0,60}?"
    r"\b(?:to|in|into)\b[^.!?]{0,20}?\b(?:claude\.md|agents\.md|gemini\.md|memory|instructions?)\b"
    r"|\bupdate\b[^.!?]{0,30}?\b(?:claude\.md|agents\.md|memory)\b"
    r"|\bnote (?:this|that|it) down\b|\btake note\b"
    r"|書いといて|書いておいて|覚えておいて|記録しておいて|メモしておいて|追記して|残しておいて")

SENT = re.compile(r"(?<=[.!?。！？\n])\s+")


def has_ask_sentence(p):
    return any(ASKW.search(s) for s in SENT.split(str(p)))


# ---- 層を作る(発話単位。同じ発話は 1 回だけ) ----
w["prompt"] = w.prompt.fillna("")
uw = w.drop_duplicates(subset=["session_id", "prompt"]).copy()

n1 = uw[~uw.頼まれた].copy()
rest = uw[uw.頼まれた].copy()
rest["頼みの文あり"] = rest.prompt.map(has_ask_sentence)
n2 = rest[~rest.頼みの文あり].copy()
n3 = req[req.分類 != "誰が決めるか"].copy()

print(f"N1 頼まれた=false の発話        : {len(n1):,}")
print(f"N2 頼まれた=true・頼みの文なし  : {len(n2):,} / {len(rest):,}")
print(f"N3 頼みの文あり・誰が決めるか以外: {len(n3):,} / {len(req):,}")

K = 40


def dump(df, col, name, keys):
    s = df.sample(min(K, len(df)), random_state=0).copy()
    s["判定"] = ""
    s["本文"] = s[col].map(lambda t: " ".join(str(t).split()))
    s[keys + ["本文", "判定"]].to_csv(f"{OUT}/mdrecall_{name}.tsv", sep="\t", index=False)
    return s


dump(n1, "prompt", "N1", ["session_id"])
dump(n2, "prompt", "N2", ["session_id"])
dump(n3, "文", "N3", ["session_id", "分類"])
print(f"\n{OUT}/mdrecall_N1..N3.tsv を書いた(各 {K} 件)。判定 列を E/P/X/- で埋めてもう一度流す。")

# ---- 第 2 段: 判定が埋まっていれば集計 ----
rows = []
for name, tot in [("N1", len(n1)), ("N2", len(n2)), ("N3", len(n3))]:
    f = f"{OUT}/mdrecall_{name}_judged.tsv"
    if not os.path.exists(f):
        continue
    j = pd.read_csv(f, sep="\t")
    j["判定"] = j.判定.astype(str).str.strip().str.upper()
    j = j[j.判定.isin(["E", "P", "X", "-"])]
    if not len(j):
        continue
    hit = j.判定.isin(["E", "P", "X"])
    p = hit.mean()
    se = np.sqrt(p * (1 - p) / len(j))
    rows.append({
        "層": name, "母数": tot, "読んだ": len(j),
        "判断だった": int(hit.sum()), "割合": round(p * 100, 1),
        "95%下": round(max(0, p - 1.96 * se) * 100, 1),
        "95%上": round(min(1, p + 1.96 * se) * 100, 1),
        "推定取りこぼし件数": int(round(p * tot)),
        "E": int((j.判定 == "E").sum()), "P": int((j.判定 == "P").sum()),
        "X": int((j.判定 == "X").sum()), "判断でない": int((j.判定 == "-").sum()),
    })
if rows:
    t = pd.DataFrame(rows)
    t.to_csv("data/derived/mdrecall_summary.csv", index=False)
    print("\n== 取りこぼしの集計 ==")
    print(t.to_string(index=False))

"""2026-12-10: 方針(property)の決定はプロジェクト固有か、それとも汎化できるか。

なぜ
  ユーザー: 「プロジェクトごとにこう言う方針も変わってくるのかな？？それとも汎化できるのかな」。
  主張 97 で、人がエージェントの md に残せと言うのは E(誰が・どう進めるか)48%・P(規則)36%・X(在る/在らない)16%
  と分かった。だが「P がどれだけプロジェクト固有か」はまだ見ていない。
  ここが分かれると研究の出口が変わる:
    - E が汎化し P が固有  → 配れるのは役割分担の雛形だけ。方針は各プロジェクトで書くしかない。
    - P も汎化する          → 方針の雛形も配れる(Human.md の中身が増える)。
  主張 60/61(md の行の 80.5% は 1 リポジトリだけ)は md の行**全体**の話で、種類で分けていない。

やったこと
  (1) 行の作り方は md_template.py と同じ: def_additions の行を正規化(前後の空白・見出しの # ・箇条書きの印・
      コードの ``` を落とす。15 文字未満と英数字を含まない行は捨てる)。(repo_id, file, 行)で重複を畳む。
  (2) E / P / X の印を当てる(Kruchten 2004 の 3 分類)。重なった行はより狭い印を優先(E > X > P)。
  (3) 種類ごとに**どれだけよそでも見るか**を出す:
        1 リポジトリだけ / 2-4 / 5 以上、出てくるリポジトリ数の中央値。
  (4) **人の持ち物か、みんなの持ち物か**を切り分ける: 2 リポジトリ以上に出る行について、
      書いた人(def_additions の author)が 1 人だけなら「その人の流儀」、2 人以上なら「みんなで共有」。
      これをしないと、1 人が自分の 10 個のリポジトリに同じ行を貼っただけのものを「汎化した」と読んでしまう。
  (5) 印の確かめ: 種類ごとに 20 行ずつ seed 0 で書き出して読む(data/derived/audit_samples/)。

出力
  data/derived/policy_generality.csv            種類 × 共有の広がり
  data/derived/policy_generality_examples.md    種類ごとに「広く共有される行」「1 リポジトリだけの行」各 15 行
  data/derived/audit_samples/policy_generality_{E,P,X}.tsv  印の確かめ用

再現手順
  docker compose run --rm -T app python analyses/mdgeneral/policy_generality.py(約 2 分)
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

MARK = re.compile(r"^\s*(?:#{1,6}\s*|[-*+]\s+|\d+[.)]\s+|>\s*)+")
WS = re.compile(r"\s+")


def norm(t):
    s = str(t).strip()
    if s.startswith("```"):
        return ""
    s = WS.sub(" ", MARK.sub("", s)).strip()
    if len(s) < 15 or not re.search(r"[\w぀-ヿ一-鿿]", s):
        return ""
    return s


# E executive … 誰が・どの道具で・どう進めるか(人の許可・人がやる・手順の主体)
E = re.compile(
    r"(?i)\bask (?:the (?:user|human)|me|first|before)\b"
    r"|\b(?:explicit|express)(?:ly)?\s+(?:approval|permission|request|consent|told|asked)\b"
    r"|\b(?:approval|permission|sign[- ]?off|authorization)\b"
    r"|\bthe (?:user|human)\s+(?:will|does|must|should|is responsible)\b"
    r"|\b(?:unless|until)\b[^.]{0,40}\b(?:asked|requested|approved|told|instructed)\b"
    r"|\bconfirm with\b|\bcheck with (?:the )?(?:user|human|me)\b|\bdefer to\b|\bescalate\b"
    r"|\bhuman (?:review|approval|in the loop)\b"
    r"|聞いて|許可|承認|勝手に|確認してから")
# X existence … 何が在る/在らない(使う・使わない・作る・消す)
X = re.compile(
    r"(?i)\b(?:use|using|prefer|adopt|switch to|migrate to)\b[^.]{0,40}\b(?:instead of|rather than|not)\b"
    r"|\b(?:do not|don'?t|never)\s+(?:use|add|install|introduce|create|import)\b"
    r"|\b(?:we|this project|the project)\s+(?:use|uses|is built with|relies on)\b"
    r"|\bdeprecat|\bremove(?:d)?\b[^.]{0,30}\b(?:in favor of|instead)\b"
    r"|使わない|使用する|採用|廃止")
# P property … 規則・制約(品質基準・方針)
P = re.compile(
    r"(?i)\b(?:always|never|must|must not|should|should not|do not|don'?t|avoid|ensure|require[sd]?)\b"
    r"|\b(?:rule|policy|convention|standard|guideline|invariant|constraint)s?\b"
    r"|必ず|してはいけない|しないこと|原則|方針|規約")

print("== md の行 ==")
d = con.sql("select repo_id, file, text, author from 'data/derived/def_additions.parquet'").df()
d["line"] = d.text.map(norm)
d = d[d.line != ""].drop_duplicates(subset=["repo_id", "file", "line"])
print(f"  {len(d):,} 行・{d.repo_id.nunique():,} リポジトリ")


def kind(s):
    if E.search(s):
        return "E 誰が・どう進めるか"
    if X.search(s):
        return "X 在る・在らない"
    if P.search(s):
        return "P 規則・方針"
    return None


d["種類"] = d.line.map(kind)
k = d[d.種類.notna()].copy()
print(k.種類.value_counts().to_string())
print(f"  印の付いた行 {len(k):,} / {len(d):,}({len(k)/len(d)*100:.1f}%)")

g = k.groupby("line").agg(リポジトリ数=("repo_id", "nunique"), 著者数=("author", "nunique"),
                          種類=("種類", "first")).reset_index()
g["共有"] = pd.cut(g.リポジトリ数, [0, 1, 4, 10**9], labels=["1 リポジトリだけ", "2-4", "5 以上"])

rows = []
for kd, gg in g.groupby("種類"):
    sh = gg.共有.value_counts(normalize=True).reindex(["1 リポジトリだけ", "2-4", "5 以上"]).fillna(0) * 100
    m = gg[gg.リポジトリ数 >= 2]
    rows.append({"種類": kd, "異なる行": len(gg),
                 "1 リポジトリだけ(%)": round(sh.iloc[0], 1), "2-4(%)": round(sh.iloc[1], 1), "5 以上(%)": round(sh.iloc[2], 1),
                 "2+ リポジトリの行": len(m),
                 "うち著者 1 人(その人の流儀)(%)": round((m.著者数 == 1).mean() * 100, 1) if len(m) else np.nan,
                 "うち著者 2+(みんなで共有)(%)": round((m.著者数 >= 2).mean() * 100, 1) if len(m) else np.nan})
t = pd.DataFrame(rows).sort_values("種類")
t.to_csv(f"{OUT}/policy_generality.csv", index=False)
print("\n== 種類ごとの広がり ==")
print(t.to_string(index=False))

with open(f"{OUT}/policy_generality_examples.md", "w", encoding="utf-8") as f:
    f.write("# 種類ごとの「広く共有される行」と「1 リポジトリだけの行」\n\n")
    f.write("作り方: `analyses/mdgeneral/policy_generality.py`。行は原文のまま(研究の内部用)。\n\n")
    for kd, gg in g.groupby("種類"):
        f.write(f"## {kd}\n\n### 広く共有される(リポジトリ数の多い順)\n\n")
        for _, r in gg.nlargest(15, "リポジトリ数").iterrows():
            f.write(f"- **{int(r.リポジトリ数)} リポジトリ・著者 {int(r.著者数)} 人** {r.line[:180]}\n")
        f.write("\n### 1 リポジトリだけ(seed 0 で 15 行)\n\n")
        for _, r in gg[gg.リポジトリ数 == 1].sample(min(15, (gg.リポジトリ数 == 1).sum()), random_state=0).iterrows():
            f.write(f"- {r.line[:180]}\n")
        f.write("\n")
print(f"\n{OUT}/policy_generality_examples.md を書いた")

for kd, gg in g.groupby("種類"):
    s = gg.sample(min(20, len(gg)), random_state=0)[["line", "リポジトリ数", "種類"]].copy()
    s["判定"] = ""
    s.to_csv(f"{OUT}/audit_samples/policy_generality_{kd[0]}.tsv", sep="\t", index=False)
print("印の確かめ用に 種類ごと 20 行を書いた")

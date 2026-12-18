"""人の言葉と差の要素の突き合わせ(2026-12-14): 差の要素のうち、人の言葉に名前がそのまま出てくるものだけを判断の対象とする。

なぜ
  差の要素だけで判断を追うと、汎用の要素や付随の違いを拾う(主張 190・191・192、repeat_judgment.py は偽の対照より当たりが少なかった)。
  言葉だけ(正規表現)だと、何についての判断かが決まらない(S3)。
  言葉は「何が問題か」を、差は「どの要素がどう変わったか」を持つ。両方にまたがる要素(言葉に名前が出た差の要素)は、
  人が明示的に指した判断の対象になる(例 「use bun」→ 新 P:bun、「debug build not the release」→ 旧 F:cargo --release)。

定義
  対: judgment_sort.py のコマンドの対(セッションのコピーを除く)。
  要素の名前 = 要素の最後の語から先頭の - と、パスの最後の部分を取り小文字にしたもの(3 文字以上)。
  言葉に出た旧/新 = 名前が理由文に単語として出る旧 R / 新 A の要素。
  繰り返し = 同じ人 × リポジトリで、先の止めの「言葉に出た旧」を、後の止めがまた却下した組。

再現手順
  docker compose run --rm -T app python analyses/triples/judgment_sort.py   (前提)
  docker compose run --rm -T app python analyses/triples/word_diff_anchor.py
"""
import re

import pandas as pd

s = pd.read_parquet("data/derived/triples_judgment_sort.parquet")


def name(v):
    p = v[2:].split()
    return p[-1].lstrip("-").rstrip("/").split("/")[-1].lower() if p else ""


def anchored(r, col):
    txt = str(r.norm_reason).lower()
    return {v for v in getattr(r, col) if len(name(v)) >= 3 and re.search(r"(?<![\w.-])" + re.escape(name(v)) + r"(?![\w-])", txt)}


s["Ra"] = [anchored(r, "R") for r in s.itertuples()]
s["Aa"] = [anchored(r, "A") for r in s.itertuples()]
k = s[(s.Ra.map(len) > 0) | (s.Aa.map(len) > 0)]
print(f"対 {len(s)}・言葉に要素が出る {len(k)}({len(k)/len(s):.1%})・旧が出る {(s.Ra.map(len)>0).sum()}・新が出る {(s.Aa.map(len)>0).sum()}・人 {k.user_id.nunique()}")
for r in k.sample(20, random_state=0).itertuples():
    print("-", " ".join(str(r.norm_reason).split())[:110], "| 旧:", sorted(r.Ra), "| 新:", sorted(r.Aa))
s = s.sort_values("ts").reset_index(drop=True)
rep = []
for _, g in s.groupby(["user_id", "repo_id"]):
    rows = list(g.itertuples())
    for a in range(len(rows)):
        for b in range(a + 1, len(rows)):
            if rows[a].Ra & set(rows[b].R):
                rep.append((rows[a].norm_reason, rows[b].norm_reason, rows[a].session_id == rows[b].session_id))
print(f"\n言葉に出た旧を、後でまた却下した組 {len(rep)}")
for x in rep:
    print(" *", " ".join(str(x[0]).split())[:80], "→", " ".join(str(x[1]).split())[:80], "| 同じセッション", x[2])
s[["session_id", "tool_call_id", "Ra", "Aa"]].assign(Ra=s.Ra.map(sorted), Aa=s.Aa.map(sorted)).to_parquet(
    "data/derived/triples_word_anchor.parquet", index=False)

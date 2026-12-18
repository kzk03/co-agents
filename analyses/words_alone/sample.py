"""2026-12-17: 止めの言葉だけで、何を何に変えさせたかが分かるか(読む用の標本を作る)。

なぜ
  スライドの理由③「前後の案が中身を示す」に、ユーザーから「言葉が B まで言っていれば前の A は要らない。
  『A ではなく B』の方が暴走を防げるは確かめてもない」と指摘された。A を「言葉が何を指すかを読み解く文脈」
  として使う筋に替えるなら、言葉だけでは中身が分からない止めがどれだけあるかを先に数える必要がある。

定義(読む前に決めた)
  対象: data/derived/triples.parquet のうち triple(却下案・通った案・理由文がそろう)かつ has_reason かつ not dup。
        command 697・file_edit 238 = 935。ここから seed 0 で 100 件(種類の比で層化: command 75・file_edit 25)。
  読み方: 1 回目は言葉だけを読んで「何を何に変えさせたいか」を書く(words_only.tsv)。
          2 回目に却下案と通った案を並べて(with_proposals.tsv)、言葉を次の 4 つに分ける。
    全部:   言葉だけで、変えさせた中身(何をどうするか)が言える。案は要らない
    一部:   言葉は差を指しているが、具体的な中身(どのコマンド・どの引数・どの箇所、または代わりに何を)は案を見ないと分からない
    出ない: 言葉は差を指していない(「no」「wait」だけ・質問だけ)が、前後の案には差がある
    別のこと: 言葉が前後の差と関係ない(次の作業の指示・別の話)。前後の差も人が変えさせたものではない
  読んだのは Claude 1 人。

出力
  data/derived/audit_samples/words_alone_words_only.tsv・words_alone_with_proposals.tsv

再現手順
  docker compose run --rm -T app python analyses/words_alone/sample.py
"""
import pandas as pd

OUT = "data/derived"
t = pd.read_parquet(f"{OUT}/triples.parquet")
t = t[t.triple & t.has_reason & ~t.dup].copy()
print(t.kind.value_counts().to_dict(), len(t))
s = pd.concat([t[t.kind == "command"].sample(75, random_state=0), t[t.kind == "file_edit"].sample(25, random_state=0)])
s = s.sample(frac=1, random_state=0).reset_index(drop=True)
s["id"] = range(1, len(s) + 1)


def cut(x, n):
    x = "" if pd.isna(x) else str(x)
    x = x.replace("\t", " ").replace("\n", "⏎")
    return x if len(x) <= n else x[:n] + "…"


s["words"] = s.reason_text.map(lambda x: cut(str(x).strip(), 400))
s[["id", "kind", "words"]].to_csv(f"{OUT}/audit_samples/words_alone_words_only.tsv", sep="\t", index=False)


def prop(r, side):
    if r.kind == "command":
        return cut(r[f"{side}_cmd"], 260)
    return f"[{cut(r[f'{side}_path'], 80)}] OLD: {cut(r[f'{side}_old'], 160)} NEW: {cut(r[f'{side}_new'], 160)}"


s["A_stopped"] = s.apply(lambda r: prop(r, "rej"), axis=1)
s["B_after"] = s.apply(lambda r: prop(r, "acc"), axis=1)
s[["id", "kind", "words", "A_stopped", "B_after", "session_id", "ts"]].to_csv(
    f"{OUT}/audit_samples/words_alone_with_proposals.tsv", sep="\t", index=False)
print("ok")

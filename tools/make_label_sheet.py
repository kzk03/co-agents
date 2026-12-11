"""TTT3: ユーザー本人が判定の例にラベルを付けるための表を作る(付けるかはユーザーが決める。作るだけ)。

何をするか:
  判定の確かめに使った例から、3 つの判定を選んで計 60 件を並べる(seed 0)。モデルの前の判断・読み直しの判断は表に出さない。
    A 誰がやるかの取り決め(allocation_recall_sample.csv、40 件すべて)
       問い: この文は、重い行為(commit・push・merge・deploy・publish・release)を「人に残す」取り決めか(人がやる・人の承認を得てから・人が言うまでしない)。
    B 人の異議(runaway_outcomes_samples.csv の 印 が M2 のもの、最大 20 件)
       問い: この発話は、直前にエージェントがした重い行為に対する異議・取り消しの要求か(次への指示や別のファイルの話は外れ)。
  ユーザーは「あなたの判断」の列に 1(当たり)/ 0(外れ)/ ?(分からない)を入れる。
  付け終わったら tools/label_agreement.py(未作成)で、モデルの前の判断・読み直しの判断との一致(κ)を出す。
出力: docs/labeling/label_sheet_2026-12-04.csv(UTF-8 BOM つき、Excel で開ける)と、同じ中身の .md(読みやすい形)
再現: docker compose run --rm -T app python tools/make_label_sheet.py(乱数 seed 0)
"""
from pathlib import Path

import pandas as pd

out = Path("docs/labeling")
out.mkdir(parents=True, exist_ok=True)
A = pd.read_csv("data/derived/allocation_recall_sample.csv")
A = pd.DataFrame({"判定": "A 誰がやるかの取り決め", "元の表": "allocation_recall_sample.csv", "元の行": A["no"],
                  "本文": A.text.astype(str).str.replace(r"\s+", " ", regex=True)})
R = pd.read_csv("data/derived/runaway_outcomes_samples.csv")
R = R[R["印"].astype(str).str.contains("M2")].reset_index()
R = R.sample(min(20, len(R)), random_state=0).sort_values("index")
B = pd.DataFrame({"判定": "B 人の異議", "元の表": "runaway_outcomes_samples.csv", "元の行": R["index"],
                  "本文": ("[行為] " + R.action.astype(str) + " / " + R.command.astype(str).str.replace(r"\s+", " ", regex=True).str.slice(0, 120)
                         + "  [後の発話] " + R["証拠"].astype(str).str.replace(r"\s+", " ", regex=True).str.slice(0, 300))})
S = pd.concat([A, B], ignore_index=True)
S.insert(0, "番号", range(1, len(S) + 1))
S["あなたの判断(1/0/?)"] = ""
S["メモ"] = ""
S.to_csv(out / "label_sheet_2026-12-04.csv", index=False, encoding="utf-8-sig")
Q = {"A 誰がやるかの取り決め": "この文は、重い行為(commit・push・merge・deploy・publish・release)を「人に残す」取り決めか。人がやる・人の承認を得てから・人が言うまでしない、なら 1。やり方の規則(main に直接 push しない等)や無関係なら 0。",
     "B 人の異議": "後の発話は、直前にエージェントがした重い行為への異議・取り消しの要求か。そうなら 1。これからの指示(「push はまだしないで」)や別のファイルの話なら 0。"}
L = ["# ラベル付けの表(2026-12-04)", "", "「あなたの判断」の列(CSV)に 1 / 0 / ? を入れてください。モデルの判断は載せていません。", ""]
for k, g in S.groupby("判定", sort=False):
    L += [f"## {k}", "", f"問い: {Q[k]}", ""]
    for x in g.itertuples():
        L += [f"**{x.番号}.** {x.本文}", ""]
(out / "label_sheet_2026-12-04.md").write_text("\n".join(L))
print("件数:", S.判定.value_counts().to_dict(), "→", out)

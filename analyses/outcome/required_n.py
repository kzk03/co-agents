"""SSS3: 「すべき」を測るには、どの結果の印で何件集めればよいか(研究の設計の提案)。

何をするか:
  outcome_power.py の表(data/derived/outcome_power.csv)の各比べについて、今の件数で検出できる最小の差(MDE、検出力 80%・両側 5%)が
  もとの率の何%かを読み、もとの率の 25%(と 50%)の差を検出するのに要る件数と人数を、標準誤差が件数の平方根に反比例するとして見積もる:
    倍率 = (今の MDE 相対 / 目標の相対差)^2、要る件数 = 今の件数(n_1 + n_0)× 倍率、要る人数 = 今の人数 × 倍率。
  人を単位にした比べ(層の中)では、件数より人数が効くので、人数の見積もりを主に読む。
  印ごとに、いちばん少ない件数で 25% を測れる比べを出す。
使ったデータ: data/derived/outcome_power.csv(analyses/outcome/outcome_power.py)
出力: data/derived/required_n.csv
再現: outcome_power.py の後に docker compose run --rm -T app python analyses/outcome/required_n.py(乱数なし)
注意: 見積もりは「今の偏り・ばらつきがそのまま続く」前提の目安。層の数・人の偏りが変われば変わる。
結果(2026-12-04): もとの率の 25% の差を測るのに要る人数(今の偏りのまま): 直させた 対 黙って通した・次のセッションのテスト失敗(人×リポジトリの中)215 人(今 112)、
  厳しい「頼まれた」・commit の負債(同じ人の中)98 人(今 62)、merge を人が持つ 対 任せる 650〜890 人(今 19〜47)、画面 対 auto 690〜1,000 人。
  SWE-chat 全体(557 人)を使い切っても、merge と確認画面の比べは 25% の差を測れない。50% の差なら直させた 54 人・merge 160〜220 人。
"""
import numpy as np
import pandas as pd

P = pd.read_csv("data/derived/outcome_power.csv")
P = P[P["MDE相対"].notna() & (P["MDE相対"] > 0)].copy()
P["件数"] = P.n_1 + P.n_0
for tgt in [0.25, 0.5]:
    f = (P["MDE相対"] / tgt) ** 2
    P[f"倍率_{int(tgt * 100)}"] = f
    P[f"要る件数_{int(tgt * 100)}"] = np.ceil(P["件数"] * f).astype(int)
    P[f"要る人数_{int(tgt * 100)}"] = np.ceil(P["人"] * f).astype(int)
cols = ["節", "比べ", "版", "尺度", "もとの率", "件数", "人", "MDE相対", "倍率_25", "要る件数_25", "要る人数_25", "要る人数_50"]
R = P[cols].sort_values(["MDE相対"])
R.to_csv("data/derived/required_n.csv", index=False)
pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 70)
print("もとの率の 25% の差を検出するのに要る件数・人数(今の偏りのまま、検出力 80%):")
print(R.round(2).head(25).to_string(index=False))
print("\n比べの種類(版が「層の中」等)ごとの、いちばん少なくて済む比べ:")
print(R.groupby("版").head(1).round(2).to_string(index=False))

"""取れた判断の中身を分ける(2026-12-14 朝、A)。

なぜ
  突き合わせで判断の対象を「取り出せる」ことは主張 193・217〜222 で示した。研究の目的(人の役割)には、取れた判断が何かを示す必要がある。
何をしたか
  judgment_pool.py の 729 対(人 183、4 つの母数)から seed 0 で 100 を読み(_dump_kind100.py・judgment_kind100_ids.tsv)、Claude 1 人が付けた:
    当たり: 出た要素のどれかが人の判断の対象か(1/0)
    種類(Kruchten 2004。本研究の記号): E = 誰が・どの道具・どこで・どの順で進めるか(executive)/ P = 規則・品質の基準(property)/
          X = 何を作る・消す・名づける・中身をどうするか(existence)
    役割(理由文): 中身を言う / 根拠・情報を言う / 理解を求める(質問)/ 許可・続行
  要素の種類(P プログラム・S サブコマンド・F フラグ・T 対象)は 729 対すべてで機械的に数えた。
比べる相手: 人が md に残させた判断(主張 97: E 48・P 36・X 16)、Kruchten の設計文書(E 27・P 8・X 65)。
限界: 分類は 1 人。標本は 4 つの母数の大きさの比で混ざる(中断・C なしが約半分)。
再現: docker compose run --rm -T app python analyses/triples_spec/judgment_pool.py → _dump_kind100.py → judgment_kinds.py"""
import numpy as np
import pandas as pd

# 番号: (当たり, 種類, 役割)  役割 中=中身 根=根拠・情報 理=理解を求める 許=許可・続行
L = """0 0 E 根|1 1 E 中|2 1 X 根|3 1 E 中|4 1 E 理|5 1 E 中|6 1 E 中|7 1 E 根|8 1 E 中|9 1 E 中|10 1 E 中|11 1 X 中|12 0 P 根|13 1 E 許|
14 1 P 中|15 0 E 中|16 1 E 中|17 1 E 根|18 1 E 中|19 1 E 中|20 1 E 理|21 1 X 中|22 0 E 根|23 1 E 根|24 1 E 中|25 0 E 理|26 1 E 中|27 1 X 中|
28 0 E 中|29 1 P 中|30 1 E 中|31 1 P 中|32 1 E 中|33 1 E 中|34 1 P 理|35 1 E 中|36 1 X 中|37 1 X 中|38 1 E 根|39 1 E 中|40 1 P 中|41 1 X 根|
42 1 X 中|43 0 E 理|44 1 E 中|45 1 E 中|46 0 P 中|47 1 E 根|48 1 E 中|49 1 E 中|50 1 X 根|51 1 E 中|52 1 E 中|53 1 X 中|54 1 E 中|55 1 P 根|
56 1 E 中|57 1 E 中|58 0 X 中|59 0 E 根|60 1 E 中|61 1 P 中|62 1 E 理|63 1 E 中|64 1 E 中|65 1 X 中|66 1 P 理|67 1 E 中|68 1 E 理|69 1 P 中|
70 1 E 中|71 1 E 理|72 1 X 中|73 1 E 中|74 1 E 中|75 1 E 根|76 1 E 中|77 1 E 理|78 1 X 中|79 0 E 中|80 1 E 根|81 0 X 理|82 1 E 中|83 1 E 中|
84 1 E 中|85 0 E 理|86 1 X 根|87 1 X 根|88 1 E 中|89 1 P 根|90 1 E 理|91 1 P 中|92 1 E 中|93 1 E 中|94 0 X 中|95 1 E 理|96 1 E 中|97 1 E 中|
98 1 X 理|99 1 E 中"""
lab = pd.DataFrame([x.split() for x in L.replace("\n", "").split("|")], columns=["i", "ok", "K", "role"]).astype({"i": int, "ok": int})
P = pd.read_parquet("data/derived/triples_judgments_all.parquet")
z = P.sample(100, random_state=0).reset_index(drop=True)
ids = pd.read_csv("data/derived/audit_samples/judgment_kind100_ids.tsv", sep="\t", index_col=0)
assert (ids.session_id.values == z.session_id.values).all() and len(lab) == 100 and (lab.i.values == np.arange(100)).all()
z = pd.concat([z, lab.drop(columns="i")], axis=1)
z["stop"] = np.where(z.source.str.startswith("却下"), "却下", "中断")
z[["source", "user_id", "session_id", "norm_reason", "an", "ok", "K", "role"]].to_csv("data/derived/audit_samples/judgment_kind100.tsv", sep="\t")
print(f"100 対・人 {z.user_id.nunique()}・母数の内訳 {z.source.value_counts().to_dict()}")
print(f"当たり(出た要素のどれかが判断の対象): {z.ok.sum()}/100")
us = z.user_id.unique(); IX = {u: np.flatnonzero(z.user_id.values == u) for u in us}
rng = np.random.default_rng(0); B = [z.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])] for _ in range(2000)]


def ci(f):
    v = [f(b) for b in B]
    return f"{f(z):.0%} [{np.nanpercentile(v, 2.5):.0%}, {np.nanpercentile(v, 97.5):.0%}]"


g = lambda d: d[d.ok == 1]  # noqa: E731
print("[種類(当たった対)] " + "・".join(f"{k} {ci(lambda d, k=k: (g(d).K == k).mean())}" for k in "EPX"))
print("  却下 " + str(g(z[z.stop == '却下']).K.value_counts().to_dict()) + " / 中断 " + str(g(z[z.stop == '中断']).K.value_counts().to_dict()))
print("[役割(当たった対)] " + "・".join(f"{k} {ci(lambda d, k=k: (g(d).role == k).mean())}" for k in ["中", "根", "理", "許"]))
print("[種類 × 役割(当たった対)]\n" + pd.crosstab(g(z).K, g(z).role).to_string())
print("[比べる相手] md に残させた判断 E 48・P 36・X 16 / Kruchten の設計文書 E 27・P 8・X 65")
print("[当たりの率 × 役割] " + str(z.groupby("role").ok.agg(["sum", "size"]).to_dict("index")))
K = pd.Series([v[1] for L_ in P.an for v in L_]).value_counts()
print(f"[729 対の要素の種類(機械)] {K.to_dict()}・旧の側 {sum(v[0] == '旧' for L_ in P.an for v in L_)}・新の側 {sum(v[0] == '新' for L_ in P.an for v in L_)}")

# E の下位(当たった E 59 対): t = 道具・方法の選択 / w = 場所・環境(ホスト・ディレクトリ・ブランチ・リポジトリ)/
# o = 順序・時機(先に・今は・待つ)/ s = 範囲(何を commit・stash・実行するか)/ h = 人がやる・やった / k = その他(ライセンス)
SUB = {}
for c, I in {"t": [4, 6, 16, 19, 20, 30, 39, 45, 48, 49, 51, 52, 54, 63, 76, 77, 83, 97],
             "w": [5, 8, 18, 23, 24, 26, 35, 38, 47, 56, 57, 62, 68, 80, 95, 99],
             "o": [1, 3, 13, 33, 44, 67, 82, 84, 88, 93, 96], "s": [9, 10, 32, 60, 64, 70, 71, 73, 74, 90, 92], "h": [7, 75], "k": [17]}.items():
    for i in I:
        SUB[i] = c
e = z[(z.ok == 1) & (z.K == "E")]
assert set(SUB) == set(e.index), set(e.index) ^ set(SUB)
names = {"t": "道具・方法", "w": "場所・環境", "o": "順序・時機", "s": "範囲", "h": "人がやる", "k": "その他"}
print("[E の下位(59)] " + "・".join(f"{names[k]} {v}" for k, v in pd.Series(SUB).value_counts().items()))

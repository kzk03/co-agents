"""T2-2・T2-2b 読んだ判定を書き込み、置き場所ごとに「判断が書かれていた」割合を母数に戻す(2026-12-15、トラック 2)。

判定(Claude が 1 人で読んだ。止めの言葉・要素・名前が出た行を見て):
  書かれている = 人がその場で言った判断(やり方・対象の選び方)と同じ中身がファイルにある(設定ファイルにその選択が表れているものを含む)
  逆 = ファイルにはエージェントがしたほうが書かれていて、人がそれを止めた
  関係 = 同じ話題・手順の説明はあるが、人の判断そのものではない
  名前だけ = 名前が別の文脈で出るだけ
母数への戻し: 段(count.py の level)ごとに、読んだ割合 × 段の件数。md の段は主張 195・200 で読んだ割合(名前あり 119 のうち書かれていた 11)を使う。
  読んだ件数が少ないので、段ごとに二項の 95% 区間(Wilson)も添える。
データ: data/derived/audit_samples/storyB_t2_elsewhere_skill.tsv・storyB_t2_elsewhere_doc.tsv(判定列をここで書く)・storyB_t2_elsewhere.parquet
再現: docker compose run --rm -T app python analyses/storyB_t2_elsewhere/read.py
"""
import numpy as np
import pandas as pd

OUT = "data/derived"
W, R, K, N = "書かれている", "逆", "関係", "名前だけ"
SKILL = {18: W, 24: W, 20: R, 26: R, 1: K, 2: K, 15: K, 19: K, 21: K, 22: K, 23: K, 25: K, 31: K, 37: K}  # 行番号 → 判定、他は名前だけ
DOC = {11: W, 21: W, 31: W, 1: K, 5: K, 12: K, 18: K, 20: K, 22: K, 30: K, 33: K, 35: K, 37: K, 38: K, 39: K}
NOTE = {("skill", 18): "gsd-code-fixer「作業の前に専用の worktree を作る」(人:plan エージェントは自分の worktree で動いているか)",
        ("skill", 24): "agent-retro「entire CLI が要る」(人:なぜ entire を使わない)",
        ("skill", 20): "recall・replay スキル「entire search を使う」(人:entire search は使うな、.entire を rg で)",
        ("skill", 26): "同上",
        ("skill", 29): "人は「スキルに書いてある」と言うが、名前が当たったのは別の行(git)。書かれている場所は名前の照合では見つからない",
        ("doc", 11): "計画の文書に「tests/Fixtures/configFileReplacement の固定のフィクスチャ」(人:その場で作らず既存のフィクスチャを使え)",
        ("doc", 21): "mise.toml の bun = latest・package.json の bun x(人:use bun)",
        ("doc", 31): "CI が cpu の whl を使う(人:cuda で困ったら CI のやり方を見て cpu のみに)",
        ("doc", 30): "CONTRIBUTING に commit メッセージの規則はあるが、schema の tag の規則は無い(ファイル全体を検索)"}


def wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


E = pd.read_parquet(f"{OUT}/storyB_t2_elsewhere.parquet")
lv = E.level.value_counts()
res = {}
for key, fn, lab in [("skill", "storyB_t2_elsewhere_skill.tsv", SKILL), ("doc", "storyB_t2_elsewhere_doc.tsv", DOC)]:
    d = pd.read_csv(f"{OUT}/audit_samples/{fn}", sep="\t")
    d["判定"] = [lab.get(i, N) for i in range(len(d))]
    d["メモ"] = [NOTE.get((key, i), "") for i in range(len(d))]
    d.to_csv(f"{OUT}/audit_samples/{fn}", sep="\t", index=False)
    vc = d["判定"].value_counts()
    print(f"{key}: 読んだ {len(d)}(人 {d.user_id.nunique()}・repo {d.repo_id.nunique()}) " + "・".join(f"{k} {vc.get(k, 0)}" for k in [W, R, K, N]))
    w = d[d["判定"] == W]
    print(f"   書かれている の人 {w.user_id.nunique()}・repo {w.repo_id.nunique()}")
    res[key] = (int(vc.get(W, 0)), len(d), int(vc.get(R, 0)))

n_all = len(E)
rows = [("md に出る", lv.get("md に出る", 0), 11, 119), ("skill にだけ", lv.get("skill にだけ", 0), *res["skill"][:2]),
        ("README・文書・設定にだけ", lv.get("README・文書にだけ", 0) + lv.get("設定にだけ", 0), *res["doc"][:2])]
print(f"\n母数に戻す(判断 {n_all}):")
tot, lo_t, hi_t = 0, 0, 0
for name, n, k, m in rows:
    lo, hi = wilson(k, m)
    est = n * k / m
    tot += est
    lo_t += n * lo
    hi_t += n * hi
    print(f"  {name}: 段の件数 {n}・読んで書かれていた {k}/{m} → 約 {est:.0f}(幅 {n*lo:.0f}〜{n*hi:.0f})")
print(f"  どこにも出ない: {lv.get('どこにも出ない', 0)}")
print(f"  書かれていた判断の合計 約 {tot:.0f}/{n_all} = {tot/n_all*100:.1f}%(段ごとの幅を足すと {lo_t/n_all*100:.1f}〜{hi_t/n_all*100:.1f}%)")
md_only = rows[0][1] * 11 / 119
print(f"  md だけで数えると 約 {md_only:.0f}/{n_all} = {md_only/n_all*100:.1f}%")
print(f"  skill の逆(エージェントがスキル通りにして人が止めた): {res['skill'][2]}/{res['skill'][1]}")

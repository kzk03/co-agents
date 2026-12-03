"""F1: 人が止めたときの理由の文(拒否に添えた文、無ければ止めた直後の人の発話)を、決まった語で中身ごとに分ける。

1 つの文が複数の型に当たってよい(重なりあり)。語の一覧は 2026-12-02 に固定。英語と日本語。
  先に別の作業 : 先にテスト・lint・ビルド・確認をしてから
  対象の指定   : どのファイル・範囲か(only / also / include / このファイル / だけ / も)
  場所の指定   : ブランチ・リポジトリ・宛先(branch / main / origin / worktree / ブランチ)
  文面の指定   : メッセージ・タイトル・説明(message / title / description / co-author / メッセージ)
  やり方の指定 : 別の道具・方法を使え(use / instead / rather / via / 代わり / ではなく / 使って)
  不要         : いらない・もう済んでいる(already / no need / unnecessary / skip / 不要 / いらない)
  待って・自分で: まだ・後で・自分でやる(wait / later / not yet / myself / let me / 待って / 後で / 自分で)
  誤りの指摘   : 間違い・動かない(wrong / broken / doesn't work / bug / incorrect / 違う / おかしい / 間違)
  質問         : 問いで返す(? / why / what / how / なぜ / どうして)
  続けて       : 了承・続行だけ(continue / proceed / go ahead / ok / 続けて)
  中身なし     : 空、またはどれにも当たらない
出力: data/derived/reason_types.parquet、reason_types_by_label.csv、reason_types_by_action.csv
実行: docker compose run --rm -T app python analyses/reasons/reason_types.py
"""
import re
import sys

import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import group  # noqa: E402

from reason_words import RX, TYPES  # noqa: E402  2026-12-03: 自分の中の一覧をやめ、共通の lib/reason_words.py(JJJ1 で改訂)を使う
LABS = ["やめさせた", "確認してから通した", "直させた"]

v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & v.label_k3.isin(LABS)].copy()
v["grp"] = v.act.map(group)
v["text"] = v.reason_text.fillna("").astype(str).str.slice(0, 1500)
for k, rx in RX.items():
    v[k] = v.text.map(lambda s: bool(rx.search(s)))
cols = list(TYPES)
v["中身なし"] = ~v[cols].any(axis=1)
cols = cols + ["中身なし"]
v[["tool_call_id", "grp", "label_k3", "has_fb"] + cols].to_parquet("data/derived/reason_types.parquet", index=False)

pd.set_option("display.width", 220)
print(f"止めた場面 {len(v)} 件(理由の文を拒否に添えたもの {v.has_fb.mean():.0%}、残りは直後の発話)")
print("\n== 型ごとの割合(%、重なりあり)")
print((v[cols].mean() * 100).round(1).sort_values(ascending=False).to_string())
bl = (v.groupby("label_k3")[cols].mean() * 100).round(1).T[LABS]
bl.to_csv("data/derived/reason_types_by_label.csv")
print("\n== ラベルごと(%)")
print(bl.to_string())
keep = ["サブエージェントの起動", "commit", "push", "実行", "ファイル編集", "読み取り", "テスト・ビルド", "ネットワーク・Web"]
ba = (v[v.grp.isin(keep)].groupby("grp")[cols].mean() * 100).round(0).T[keep]
ba.loc["件数"] = v[v.grp.isin(keep)].grp.value_counts().reindex(keep)
ba.to_csv("data/derived/reason_types_by_action.csv")
print("\n== 行為ごと(%)")
print(ba.to_string())
print("\n例:")
for k in ["先に別の作業", "対象の指定", "場所の指定", "文面の指定", "不要", "待って・自分で"]:
    s = v[v[k] & (v.text.str.len() < 140)].sample(2, random_state=1)
    for t in s.text:
        print(f"  [{k}] {t[:110]!r}")

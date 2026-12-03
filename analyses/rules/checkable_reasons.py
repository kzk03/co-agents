"""GGG1: 止めた理由の文のうち、守ったかをコマンドの文で確かめられる規則の形(道具・コマンド・オプションの言い換え・禁止)はどれくらいか。
型(語の一致、重なりあり、2026-12-02 に固定):
  道具の言い換え : use X instead / instead of / rather than / not X but / X じゃなくて・ではなく・を使って
  コードの断片   : 理由の文に `...` の形のコマンド・オプション(--xxx)がある
  オプション     : --flag の形がある
どれかに当たる = 確かめられる規則の候補。行為ごと・止めた後の形ごとの割合と、同じ人が別のセッションで同じ型を言った割合を出す。
出力: data/derived/checkable_reasons.csv
実行: docker compose run --rm -T app python analyses/rules/checkable_reasons.py
"""
import re

import pandas as pd

P = {"道具の言い換え": r"(?i)\buse\s+[`'\"]?[\w./-]+[`'\"]?\s+(instead|not)\b|\binstead of\b|\brather than\b|じゃなくて|ではなく|を使って|使って(ください)?$",
     "コードの断片": r"`[^`\n]{2,60}`",
     "オプション": r"(?<![\w-])--[a-z][\w-]{2,}"}
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外")].copy()
v["text"] = v.reason_text.fillna("").astype(str)
v = v[v.text.str.len() > 0]
for k, p in P.items():
    v[k] = v.text.str.contains(p.replace("(instead|not)", "(?:instead|not)").replace("(ください)", "(?:ください)"), regex=True)
v["どれか"] = v[list(P)].any(axis=1)
cols = list(P) + ["どれか"]
by_act = (v.groupby("act")[cols].mean() * 100).round(1)
by_act["件数"] = v.groupby("act").size()
by_act = by_act[by_act.件数 >= 30].sort_values("どれか", ascending=False)
by_lab = (v.groupby("label_k3")[cols].mean() * 100).round(1)
all_ = (v[cols].mean() * 100).round(1)
by_act.to_csv("data/derived/checkable_reasons.csv")
pd.set_option("display.width", 200)
print(f"理由の文がある止め {len(v)} 件のうち、確かめられる規則の候補(%): " + "、".join(f"{k} {x}" for k, x in all_.items()))
print("\n行為ごと(30 件以上)")
print(by_act.to_string())
print("\n止めた後の形ごと")
print(by_lab.to_string())
for k in P:
    ex = v[v[k] & (v.text.str.len() < 110)].text
    print(f"  [{k}]", [re.sub(r"\s+", " ", x)[:90] for x in ex.sample(min(3, len(ex)), random_state=4)])

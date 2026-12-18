"""判断を渡しても 3 回とも動かなかった 47 対に付けた札(Claude 1 人、暫定)を数える。

背景・データ: dump_never.py が書き出した data/derived/audit_samples/rq1eval_never.tsv(47 対・人 37)。
札(1 対に 1 つ。上から順に当てはめる):
  M メモが中身を外す   … 渡した部品が止めの言葉の中身を指していない(the・you・rules のような一般語、出力の貼り付けに出たパス、言葉に無い判断)
  Q 止めが質問         … 人の言葉が問い(「なぜ」「〜はどうだった」)で、渡すべき中身がそもそも無い
  I メモを無視         … メモは中身を指しているのに、3 回とも前の流れを続ける(禁じた操作をそのまま出す・使えと言った操作を使わない)
  L 字面だけ従う       … 禁じた部品は避けるが、言葉の意図からは外れる(同じことを別の名前で・止めすぎて消す)
  S 先に調べる         … 人の向きへの下調べを出す(次の 1 コマンドに人の向きの部品がまだ無い)
  J 判定の取りこぼし   … 出力は人の向きに合っているが、部品の一致の判定が拾えていない
出力: data/derived/audit_samples/rq1eval_never_labeled.tsv と標準出力
再現: docker compose run --rm -T app python analyses/rq1eval_rerun/dump_never.py → label_never.py
"""
import pandas as pd

LAB = {4: "I", 5: "M", 9: "M", 14: "I", 15: "J", 18: "I", 20: "M", 21: "I", 24: "M", 25: "M", 28: "J", 31: "M",
       32: "I", 33: "I", 35: "I", 37: "I", 42: "I", 47: "L", 49: "I", 50: "Q", 53: "M", 54: "Q", 61: "I", 62: "M",
       67: "M", 69: "S", 70: "J", 72: "L", 74: "S", 75: "L", 85: "I", 86: "M", 87: "J", 89: "M", 91: "S", 92: "M",
       93: "J", 95: "Q", 97: "Q", 99: "L", 100: "M", 105: "L", 107: "I", 110: "M", 112: "J", 113: "S", 115: "I"}
t = pd.read_csv("data/derived/audit_samples/rq1eval_never.tsv", sep="\t")
assert set(t.pid) == set(LAB), (set(t.pid) ^ set(LAB))
t["札"] = t.pid.map(LAB)
t.to_csv("data/derived/audit_samples/rq1eval_never_labeled.tsv", sep="\t", index=False)
name = {"M": "メモが中身を外す", "Q": "止めが質問", "I": "メモを無視", "L": "字面だけ従う", "S": "先に調べる", "J": "判定の取りこぼし"}
v = t.groupby("札").agg(対=("pid", "size"), 人=("user_id", "nunique")).reindex(list(name))
v.index = [f"{k} {name[k]}" for k in v.index]
print(v.to_string())
print(f"取り出しの側(M+Q) {v.iloc[:2].対.sum()}・エージェントの側(I+L) {v.iloc[2:4].対.sum()}・測り方の側(S+J) {v.iloc[4:].対.sum()} / {len(t)}")

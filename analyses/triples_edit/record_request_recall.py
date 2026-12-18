"""主張 206 の依頼の拾い方(ASKW)の取りこぼしを読む(2026-12-14 深夜、B)。

なぜ
  主張 206 は、止めの発話で判断を残させる依頼を ASKW(claude.md・memory・remember 等)で拾った。
  「from now on」「always」「never」「今後」「次から」のように、これからも続く判断を言うだけで、残す場所を言わない発話は拾わない。
  そうした発話を読み、(a) 残す場所を言わないが、これからも守ってほしい判断を言っている、(b) その場の指示、を数える。
定義
  record_request.parquet の依頼なしの止めの発話のうち、範囲の語(judgment_completion.py の SCOPE_P:
  never・always・from now on・in this repo・every time・ever・いつも・必ず・今後・毎回 に、going forward・次から・次回から・これから を足す)を含むもの。
  seed 0 で 20 件を書き出し、Claude が読む。
出力
  data/derived/audit_samples/record_request_scope.tsv
再現手順
  docker compose run --rm -T app python analyses/triples_edit/record_request_recall.py
"""
import pandas as pd

SCOPE = r"(?i)\b(never|always|from now on|in this (repo|project)|every time|going forward|in the future)\b|いつも|必ず|今後|毎回|次から|次回から|これから"
rr = pd.read_parquet("data/derived/record_request.parquet")
z = rr[~rr.req & rr.say.fillna("").str.contains(SCOPE, regex=True)]
print(f"依頼なしの止め {(~rr.req).sum()}・範囲の語を含む {len(z)}(人 {z.user_id.nunique()})")
s = z.sample(20, random_state=0)
s.assign(say=s.say.map(lambda t: " ".join(str(t).split())[:300]), 判定="")[["src", "session_id", "user_id", "say", "判定"]].to_csv(
    "data/derived/audit_samples/record_request_scope.tsv", sep="\t", index=False)
for i, r in enumerate(s.itertuples(), 1):
    print(i, "|", " ".join(str(r.say).split())[:230])

"""2026-12-10: 人の介入(拒否・中断)の具体例を、ランダムではなく**プロジェクトの性質(個人かチームか)で層を
先に決めてから**読み、判断の中身(何を見て止めているか)の傾向が層で違うかを見る。「見つける型」の問い
(何を判断しているかを見つける)には、2 群の差の検定は要らない(具体例を十分読んで傾向が分かれば足りる)。
「プロジェクトへの過剰適合」と「本物の文脈依存」を区別するため、層をあらかじめデータで決め、層ごとに
件数を数えて報告する(ユーザーとの議論、2026-12-10)。

背景
  oversight_hazard.py の読んだ 40 件(危なさが低いのに介入した場面に限定)は、「方向・範囲のずれ」「場所・
  環境」が優勢という傾向を見つけた。これは「危なさ下位」という条件づけた部分集合での結果であり、介入全体の
  代表例ではない。また、1〜2 リポジトリの偶然を「プロジェクトによる傾向の違い」と取り違えた事故(claims
  #35・#81・#83)があったため、「プロジェクトの性質による違い」を見るときは、先にデータで層を決めてから
  読む(個人開発(num_contributors_in_dataset<=1)対 チーム(2+))。

何をしたか
  1. data/derived/veto_labels.parquet(既存、拒否・中断の出来事 2,929 件、reason_text に人の言葉がほぼ入っている)
     から、label_k3 が「除外」でなく reason_text がある行を対象にした。
  2. data/swe-chat/repositories.parquet の num_contributors_in_dataset(データの中で分かる作者数)で、
     個人(<=1)・チーム(2+)の 2 層に分けた。
  3. 各層から seed 0 で 20 件(計 40 件)を無作為に抜き、data/derived/audit_samples/ に書き出した。
  4. 目で読んで、oversight_hazard.py の読んだ 40 件で使った分類(方向・範囲のずれ・場所・環境・不要・
     止まって見えた・頼み直し・別の話・不明)に当てはめ、層ごとの件数を数えた(差の検定はしていない。
     「見つける型」の問いなので、件数そのものが結果)。

使ったデータ
  data/derived/veto_labels.parquet、data/swe-chat/repositories.parquet

出力
  data/derived/audit_samples/judgment_examples_solo_2026-12-10.csv
  data/derived/audit_samples/judgment_examples_team_2026-12-10.csv

再現手順
  docker compose run --rm -T app python analyses/taxonomy/judgment_examples_by_project.py(数秒、抜き取りのみ。分類は目で読んで手で追記)
"""
import duckdb
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")

vl = pd.read_parquet("data/derived/veto_labels.parquet")
vl = vl[(vl.label_k3 != "除外") & vl.reason_text.notna() & (vl.reason_text.str.strip() != "")]
print(f"対象(除外でない・reason_textあり) {len(vl):,} 件", flush=True)

repo = pd.read_parquet("data/swe-chat/repositories.parquet")[["repo_id", "num_contributors_in_dataset", "repo_type_audience", "repo_type_domain"]]
vl = vl.merge(repo, on="repo_id", how="left")
vl["team"] = vl.num_contributors_in_dataset.fillna(1) >= 2
print(f"個人(<=1人) {int((~vl.team).sum()):,} 件・チーム(2人以上) {int(vl.team.sum()):,} 件", flush=True)

COLS = ["session_id", "user_id", "repo_id", "t", "action", "label_k3", "reason_text", "next_prompt",
        "num_contributors_in_dataset", "repo_type_audience", "repo_type_domain"]

for name, d in [("solo", vl[~vl.team]), ("team", vl[vl.team])]:
    n = min(20, len(d))
    samp = d.sample(n=n, random_state=0)[COLS].copy()
    samp["判定(手で追記: 方向・範囲のずれ/場所・環境/不要/止まって見えた/頼み直し/別の話/不明)"] = ""
    out = f"data/derived/audit_samples/judgment_examples_{name}_2026-12-10.csv"
    samp.to_csv(out, index=False)
    print(f"{name}: {n} 件を {out} に書き出した", flush=True)

print("done", flush=True)

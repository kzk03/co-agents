"""2026-12-10: [[自動系モードへの切り替え]](VVV4)の次の問い「自動系の人が中断した場面の中身(何を見て止めたか)を読み、
画面の拒否と同じ行為に向いているか」に答えるための、読む例を全件書き出すだけのスクリプト。

背景
  VVV4 は、auto 系モード(auto・bypassPermissions・acceptEdits)に切り替えると画面での拒否は消えるが、
  実行中の中断がわずかに増える(人のターンあたり +0.05、ゆるい版 +0.049 [0.008, 0.104])ことを示した。
  この中断が、画面の拒否と同じ種類の懸念(方向・範囲のずれ、ブランチ・設定・認証などの前提)に向いているかは
  まだ読んでいなかった。

何をしたか
  veto_labels.parquet で outcome='interrupted' かつ perm_mode が auto/bypassPermissions/acceptEdits の行を
  全件(24 件)書き出し、reason_text・next_pushback・prev_prompt・action_c・command・file_path を読んだ。
  新しい計算・統計検定はしていない(質の読みだけ。24 件しかないので全件読める)。
  分類結果と読みは worklog・claims.md(主張 79)・knowledge ノードに書いた(この docstring には書かない。
  数字の出どころは台帳)。

使ったデータ
  data/derived/veto_labels.parquet

出力
  data/derived/audit_samples/auto_interrupt_content_2026-12-10.csv(読んだ 24 件そのもの)

再現手順
  docker compose run --rm -T app python analyses/autoswitch/auto_interrupt_read.py
"""
import pandas as pd

v = pd.read_parquet("data/derived/veto_labels.parquet")
auto = v[(v.outcome == "interrupted") & (v.perm_mode.isin(["auto", "bypassPermissions", "acceptEdits"]))].copy()
print(f"自動系モードでの中断 {len(auto)} 件", flush=True)
print(auto.perm_mode.value_counts(), flush=True)
cols = ["session_id", "t", "perm_mode", "action_c", "act", "obj", "command", "file_path",
        "reason_text", "next_pushback", "prev_prompt"]
auto[cols].to_csv("data/derived/audit_samples/auto_interrupt_content_2026-12-10.csv", index=False)
print("saved", len(auto), flush=True)

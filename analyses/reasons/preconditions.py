"""CCC1: commit・push・PR を止めた場面で、人が「先に」求めているもの(前提の作業)を数える。
前提の種類(重なりあり、語の一致、2026-12-02 に固定):
  テスト      : test / pytest / jest / spec / テスト
  lint・整形  : lint / eslint / ruff / format / prettier / clippy / 整形
  ビルド・型   : build / compile / typecheck / tsc / mypy / ビルド / 型
  見せる・確認 : show me / let me (see|check|review|test|verify) / review / diff / 確認 / 見せて
  ブランチ    : branch / worktree / ブランチ
  ファイルを分ける・まとめる: separate / split / only / also / include / 分けて / まとめて / も含め
  メッセージ   : message / co-author / conventional / メッセージ
出力: data/derived/preconditions.csv
実行: docker compose run --rm -T app python analyses/reasons/preconditions.py
"""
import re

import pandas as pd

P = {"テスト": r"(?i)\b(fail(ing|ed|s)?|pass(ing)?|run|add(ed)?|write|create|cover|regression|negative|unit|integration|e2e)\b[^.]{0,25}\btests?\b|\btests?\b[^.]{0,15}\b(fail(ing|ed|s)?|pass(es|ing)?|first|before)\b|\btest (it|this|them)\b|テスト[^。]{0,10}(落ち|通|追加|書|流)|(落ち|通|追加|書|流)[^。]{0,10}テスト",  # 2026-12-03 改訂: テストの語に動きの語が近くでかかる形だけ(spec・長いレビュー文の中の test を除く)
     "lint・整形": r"(?i)\blint|eslint|ruff|\bformat|prettier|clippy|整形",
     "ビルド・型": r"(?i)\bbuild|compile|typecheck|type check|\btsc\b|mypy|ビルド|型チェック",
     "見せる・確認": r"(?i)show me|let me (see|check|review|test|verify|look)|\breview|\bdiff\b|確認|見せて",
     "ブランチ": r"(?i)\bbranch|worktree|ブランチ",
     "含めるファイル": r"(?i)\bseparate (commits?|prs?)\b|\bsplit (the |this |it |into )?(commits?|prs?|changes)\b|\bleave [^.]{0,30}\bout\b|\b(only|don.?t|do not|not) (commit|add|stage|include) (the |any |this )?[\w./-]+\.\w{1,5}\b|\bunstage|\bexclude [^.]{0,20}(file|from)|を(外|除い)て|分けて(コミット|commit)|だけ(コミット|commit|add)",  # 2026-12-03 改訂: commit に入れる・外す・分ける操作に直接かかる形だけ(also・only 単独は別の意味が多かった)
     "メッセージ": r"(?i)\bmessage|co-?author|conventional|メッセージ"}
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外") & v.act.isin(["git_commit", "git_push", "gh_pr_create", "gh_pr_merge"])].copy()
v["text"] = v.reason_text.fillna("").astype(str)
for k, p in P.items():
    v[k] = v.text.map(lambda s: bool(re.search(p, s)))
cols = list(P)
v["どれか"] = v[cols].any(axis=1)
t = (v.groupby("act")[cols + ["どれか"]].mean() * 100).round(1).T
t["全体"] = (v[cols + ["どれか"]].mean() * 100).round(1)
t.loc["件数"] = list(v.act.value_counts().reindex(t.columns[:-1]).fillna(0).astype(int)) + [len(v)]
t.to_csv("data/derived/preconditions.csv")
pd.set_option("display.width", 200)
print("commit・push・PR を止めた場面の理由の文で、人が先に求めているもの(%、重なりあり)")
print(t.to_string())
for k in cols:
    ex = v[v[k] & (v.text.str.len() < 120)].text
    if len(ex):
        print(f"  [{k}]", [re.sub(r"\s+", " ", x)[:90] for x in ex.sample(min(2, len(ex)), random_state=2)])

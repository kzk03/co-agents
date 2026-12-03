"""定義ファイル(CLAUDE.md・AGENTS.md など)に、コミットで足された行を取り出す(evaluation_plan.md の 1-4)。

clone したリポジトリの全ブランチの履歴から、定義ファイルを変えたコミットの差分を読み、足された行(+ 行)を 1 行 1 行にする。
「人の判断に関わる規則」は、決まった語の一覧で機械的に印を付ける(LLM も人も使わない)。
  act_*  : 行為の語(commit, push, PR, merge, deploy, release/publish, delete, install)
  gate   : 人に確認させる言い回し(ask / confirm / approval / permission / unless ... / never ... without / 確認 / 許可 / 承認 など)
  human_rule = 行為の語があり、かつ gate がある
語の一覧は、評価の期間のデータを見る前にここで固定する(2026-12-01)。
出力: data/derived/def_additions.parquet
実行: docker compose run --rm -T app python pipeline/def_additions.py
"""
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

DEF = re.compile(r"(^|/)(CLAUDE\.md|CLAUDE\.local\.md|AGENTS\.md|GEMINI\.md|\.cursorrules|\.windsurfrules|"
                 r"copilot-instructions\.md)$|(^|/)\.cursor/rules/[^/]+\.mdc?$", re.I)
ACT = {
    "git_commit": r"\bcommit(s|ting|ted)?\b|コミット",
    "git_push": r"\bpush(es|ing|ed)?\b|プッシュ",
    "gh_pr": r"pull request|\bPRs?\b|プルリク",
    "merge": r"\bmerg(e|es|ing|ed)\b|マージ",
    "deploy": r"\bdeploy(s|ing|ed|ment)?\b|デプロイ",
    "publish": r"\brelease\b|\bpublish(es|ing|ed)?\b|リリース|公開",
    "delete": r"\bdelet(e|es|ing|ed|ion)\b|\bremov(e|es|ing|ed)\b|\brm -rf\b|削除",
    "pkg_install": r"\binstall(s|ing|ed)?\b|\bdependenc(y|ies)\b|インストール|依存",
}
GATE = (r"\bask(s|ing)?\b|\bconfirm(s|ation|ed)?\b|\bapprov(e|al|ed)\b|\bpermission\b|\bwithout (asking|approval|permission|confirmation)\b"
        r"|\bunless (i|the user|explicitly|asked|requested|told|instructed)\b|\bonly (when|if) (i|the user|explicitly|asked|requested|told)\b"
        r"|\bexplicit(ly)? (request|ask|instruct|approv)|\bnever\b.*\bwithout\b|\bdo not\b.*\bunless\b|\bdon'?t\b.*\bunless\b"
        r"|\bwait for\b.*\b(user|me|approval|confirmation)\b|\bcheck with (me|the user)\b|\bthe user (decides|will)\b"
        r"|確認|許可|承認|指示があるまで|頼まれ|言われ")
ACT_RE = {k: re.compile(v, re.I) for k, v in ACT.items()}
GATE_RE = re.compile(GATE, re.I)

status = pd.read_csv("data/repos/_status.csv")
repos = status[status.status == "ok"][["repo_id", "path"]].itertuples(index=False)


def git(path, *args):
    r = subprocess.run(["git", "-C", path, *args], capture_output=True, text=True, errors="replace")
    return r.stdout if r.returncode == 0 else ""


def per_repo(item):
    repo_id, path = item
    out = git(path, "log", "--all", "--no-merges", "-p", "--unified=0", "--format=@@@COMMIT %H %aI %ae",
              "--", "*CLAUDE.md", "*CLAUDE.local.md", "*AGENTS.md", "*GEMINI.md", "*.cursorrules", "*.windsurfrules",
              "*copilot-instructions.md", "*.cursor/rules/*")
    rows, commit, date, author, file = [], None, None, None, None
    for line in out.splitlines():
        if line.startswith("@@@COMMIT "):
            _, commit, date, author = (line.split(" ", 3) + [None])[:4]
        elif line.startswith("+++ "):
            f = line[4:].removeprefix("b/")
            file = f if DEF.search(f) else None
        elif line.startswith("+") and not line.startswith("+++") and file:
            text = line[1:].strip()
            if text:
                rows.append((repo_id, commit, date, author, file, text))
    return rows


with ThreadPoolExecutor(16) as ex:
    rows = [r for rs in ex.map(per_repo, repos) for r in rs]
d = pd.DataFrame(rows, columns=["repo_id", "commit", "date", "author", "file", "text"])
# 同じコミットが複数のブランチにあっても --all は 1 回だけ出す。別のコミットで同じ行を足し直した場合は、最初のものだけ残す
d["date"] = pd.to_datetime(d.date, utc=True, errors="coerce")
d = d.sort_values("date").drop_duplicates(["repo_id", "file", "text"], keep="first")
for k, rx in ACT_RE.items():
    d[f"act_{k}"] = d.text.map(lambda s: bool(rx.search(s)))
act_cols = [f"act_{k}" for k in ACT]
d["any_act"] = d[act_cols].any(axis=1)
d["gate"] = d.text.map(lambda s: bool(GATE_RE.search(s)))
d["human_rule"] = d.any_act & d.gate
d.to_parquet("data/derived/def_additions.parquet", index=False)

print("足された行:", len(d), " リポジトリ:", d.repo_id.nunique(), " コミット:", d.commit.nunique())
print("行為の語あり:", int(d.any_act.sum()), " 確認の言い回しあり:", int(d.gate.sum()), " 両方(人の判断の規則):",
      int(d.human_rule.sum()), " リポジトリ:", d[d.human_rule].repo_id.nunique())
d["month"] = d.date.dt.tz_convert(None).dt.to_period("M").astype(str)
print("\n月ごと(2025-10 以降):")
print(d[d.month >= "2025-10"].groupby("month").agg(lines=("text", "size"), human_rule=("human_rule", "sum"),
                                                     repos=("repo_id", "nunique")).to_string())
print("\n行為ごと(人の判断の規則):", d[d.human_rule][act_cols].sum().to_dict())
print("\n例(無作為 15 行):")
for t in d[d.human_rule].sample(15, random_state=0).text:
    print(" -", t[:160])

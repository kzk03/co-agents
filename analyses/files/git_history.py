"""RRR4-1a: clone 済みリポジトリ(data/repos/*.git、blobless・bare)の git の履歴から、commit × ファイル の表を作る。

何をするか
  data/repos/_status.csv の status='ok' のリポジトリそれぞれで
    git log --all --no-merges --no-renames --format='@@%H%x09%ct%x09%aE' --name-only
  を走らせ(ファイルの中身は要らないので blobless のままでよい。--no-renames で中身の取り寄せを避ける)、
  1 行 = (repo_id, sha, ct = commit の時刻 unix 秒, author = 作者のメール小文字, nfiles = その commit のファイル数, path) にする。
  ネットワークは使わない(GIT_ALLOW_PROTOCOL を空にして取り寄せを止める。取り寄せが要る場面は失敗として数える)。
  1 つのリポジトリは 300 秒で打ち切る(打ち切りは status に残す)。
使ったデータ
  data/repos/_status.csv(repo_id, path, status)、data/repos/*.git
出力
  data/derived/file_git_history.parquet   commit × ファイル
  data/derived/file_git_history_status.csv  リポジトリごとの commit 数・行数・状態
再現
  docker compose run --rm -T app python analyses/files/git_history.py   (約 10〜20 分。並列 8。出力は repo_id, ct, sha, path で並べる)
結果(2026-12-08): 670 リポジトリ中 669 で取れた(pjbgf/linux は 300 秒で打ち切り)。9,983,675 行・1,019,923 commit・668 リポジトリ(空の 1 つを除く)。
  clone できなかった 37 リポジトリ(非公開・削除)は data/repos に無いので履歴なし。約 8 分。
"""
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

st = pd.read_csv("data/repos/_status.csv", dtype=str).fillna("")
st = st[st.status == "ok"].sort_values("repo_id").reset_index(drop=True)
ENV = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "none-allowed", "GIT_NO_LAZY_FETCH": "1"}


def one(row):
    repo_id, path = row
    cmd = ["git", "-C", path, "log", "--all", "--no-merges", "--no-renames", "--format=@@%H%x09%ct%x09%aE", "--name-only"]
    try:
        r = subprocess.run(cmd, capture_output=True, env=ENV, timeout=300)
    except subprocess.TimeoutExpired:
        return repo_id, [], "timeout"
    if r.returncode != 0:
        return repo_id, [], "error:" + r.stderr.decode("utf-8", "replace")[:200].replace("\n", " ")
    rows, cur, files = [], None, []

    def flush():
        if cur:
            for f in files:
                rows.append((repo_id, cur[0], int(cur[1]), cur[2].lower(), len(files), f))

    for ln in r.stdout.decode("utf-8", "replace").split("\n"):
        if ln.startswith("@@"):
            flush()
            p = ln[2:].split("\t")
            cur, files = (p + ["", "", ""])[:3], []
        elif ln.strip():
            files.append(ln.strip())
    flush()
    return repo_id, rows, "ok"


with ThreadPoolExecutor(8) as ex:
    res = list(ex.map(one, list(zip(st.repo_id, st.path))))
allrows, stat = [], []
for repo_id, rows, s in res:
    allrows += rows
    stat.append({"repo_id": repo_id, "status": s, "rows": len(rows), "commits": len({x[1] for x in rows})})
df = pd.DataFrame(allrows, columns=["repo_id", "sha", "ct", "author", "nfiles", "path"])
df = df.drop_duplicates(["repo_id", "sha", "path"]).sort_values(["repo_id", "ct", "sha", "path"]).reset_index(drop=True)
df.to_parquet("data/derived/file_git_history.parquet", index=False)
s = pd.DataFrame(stat)
s.to_csv("data/derived/file_git_history_status.csv", index=False)
print(s.status.str.split(":").str[0].value_counts().to_string())
print("行", len(df), "commit", df[["repo_id", "sha"]].drop_duplicates().shape[0], "リポジトリ", df.repo_id.nunique())
print(s.sort_values("rows", ascending=False).head(10).to_string())

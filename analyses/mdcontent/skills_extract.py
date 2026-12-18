"""リポジトリの最新版(HEAD)にあるスキル・スラッシュコマンド・サブエージェントの定義の中身を取り出す(2026-12-15)。

なぜ
  md の分析(def_additions・session_defs)は CLAUDE.md・AGENTS.md など 7 種類だけを見ていて、
  スキル(SKILL.md)・.claude/commands/*.md・.claude/agents/*.md は入っていなかった。
  ユーザー「スキルの方も(類似度を)」。まず中身を集める。

何をしたか
  data/repos/*.git(部分クローン)の HEAD を ls-tree し、次のパスのファイルを cat-file で読む
  (手元に無い中身は git が GitHub から取る)。
    skill:   (^|/)SKILL.md
    command: (^|/).claude/commands/<名前>.md
    agent:   (^|/).claude/agents/<名前>.md
  ディレクトリ名 owner__repo.git を repositories.parquet の repo_id に戻す(/ を __ に置き換えたものと突き合わせる)。

使ったデータ
  data/repos/*.git、data/swe-chat/repositories.parquet

出力
  data/derived/skills_head.parquet(repo_id, path, kind, oid, text)

再現
  docker compose run --rm -T app python analyses/mdcontent/skills_extract.py
  (手元に中身があれば数分。無い分は GitHub から取るので長くなる)

限界
  最新版だけ。止めた時点にそのファイルがあったかは見ていない。
"""
import os
import re
import subprocess

import duckdb
import pandas as pd

REPOS = "data/repos"
PAT = re.compile(r"(^|/)SKILL\.md$|(^|/)\.claude/(commands|agents)/[^/]+\.md$", re.I)
rid = duckdb.sql("select repo_id from 'data/swe-chat/repositories.parquet'").df().repo_id
dir2id = {r.replace("/", "__") + ".git": r for r in rid}


def kind(p):
    if re.search(r"(^|/)SKILL\.md$", p, re.I):
        return "skill"
    return "command" if "/commands/" in "/" + p.lower() else "agent"


rows = []
dirs = sorted(os.listdir(REPOS))
for i, d in enumerate(dirs):
    path = f"{REPOS}/{d}"
    r = subprocess.run(["git", "-C", path, "ls-tree", "-r", "HEAD"], capture_output=True, text=True)
    if r.returncode:
        continue
    ents = []
    for ln in r.stdout.splitlines():
        meta, p = ln.split("\t", 1)
        _, typ, oid = meta.split()
        if typ == "blob" and PAT.search(p):
            ents.append((p, oid))
    if not ents:
        continue
    c = subprocess.run(["git", "-C", path, "cat-file", "--batch"], input=("\n".join(o for _, o in ents) + "\n").encode(),
                       capture_output=True, timeout=1800)
    buf, pos = c.stdout, 0
    texts = {}
    while pos < len(buf):
        nl = buf.index(b"\n", pos)
        head = buf[pos:nl].decode().split()
        pos = nl + 1
        if len(head) < 3 or head[1] == "missing":
            continue
        n = int(head[2])
        texts[head[0]] = buf[pos:pos + n].decode("utf-8", "replace")
        pos += n + 1
    for p, o in ents:
        if o in texts:
            rows.append({"repo_id": dir2id.get(d, d[:-4].replace("__", "/", 1)), "path": p, "kind": kind(p),
                         "oid": o, "text": texts[o]})
    if i % 50 == 0:
        print(f"{i}/{len(dirs)} 行 {len(rows)}", flush=True)

df = pd.DataFrame(rows)
df.to_parquet("data/derived/skills_head.parquet", index=False)
print(df.groupby("kind").agg(files=("path", "size"), repos=("repo_id", "nunique")))

"""T2-2・T2-2b 止めた時点のリポジトリから、md(定義ファイル 7 種)以外の置き場所のファイルを取り出す(2026-12-15、トラック 2)。

背景: RQ3 は定義ファイル 7 種だけを見ている。判断は README・docs・CONTRIBUTING・設定ファイル(T2-2)や、
  スキル・スラッシュコマンド・サブエージェントの定義(T2-2b)に書かれているかもしれない。
何をしたか: 止めた時点の commit(storyB_t2_defs_at_stop、T2-1 で作った)ごとに ls-tree し、パスで置き場所を分ける:
  md     = 定義ファイル 7 種(defs_at_session.py の DEF)
  skill  = SKILL.md、.claude/commands/**.md、.claude/agents/**.md(T2-2b)
  readme = README*(どの階層でも)
  doc    = そのほかの .md・.mdx・.rst(CHANGELOG・LICENSE・HISTORY を除く)
  config = package.json・Makefile・justfile・mise.toml・.mise.toml・pyproject.toml・Cargo.toml・Taskfile.yml・.tool-versions・
           .pre-commit-config.yaml・docker-compose*.yml・Dockerfile・.github/workflows/*.yml
  node_modules・vendor・third_party・.venv・site-packages の下は除く。
  部分クローンで欠けている blob は、リポジトリごとに 1 回の fetch(--filter=blob:none --stdin に sha を並べる)でまとめて取り、
  cat-file --batch で読む。200 KB を超える blob は読まない(本文を空にし too_big の印)。取れなかった blob は missing の印。
データ: data/derived/storyB_t2_defs_at_stop.parquet、data/repos/*.git(取った blob は object に溜まる)
出力: data/derived/storyB_t2_tree_files.parquet(repo_id, commit, path, cat, sha)・data/derived/storyB_t2_blobs.parquet(repo_id, sha, text, state)
再現: nice -n 10 docker compose run --rm -T app python analyses/storyB_t2_elsewhere/fetch_files.py(git は Docker の 2.39。ネットワークが要る)
"""
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

DEF = re.compile(r"(^|/)(CLAUDE\.md|AGENTS\.md|GEMINI\.md|\.cursorrules|\.windsurfrules|"
                 r"copilot-instructions\.md)$|(^|/)\.cursor/rules/[^/]+\.mdc?$", re.I)
SKILL = re.compile(r"(^|/)SKILL\.md$|(^|/)\.claude/(commands|agents)/.+\.md$", re.I)
README = re.compile(r"(^|/)README[^/]*$", re.I)
DOC = re.compile(r"\.(md|mdx|rst)$", re.I)
DOCSKIP = re.compile(r"(^|/)(CHANGELOG|LICENSE|HISTORY|CHANGES)[^/]*$", re.I)
CONFIG = re.compile(r"(^|/)(package\.json|Makefile|justfile|Justfile|mise\.toml|\.mise\.toml|pyproject\.toml|Cargo\.toml|"
                    r"Taskfile\.ya?ml|\.tool-versions|\.pre-commit-config\.ya?ml|docker-compose[^/]*\.ya?ml|Dockerfile)$|"
                    r"^\.github/workflows/[^/]+\.ya?ml$", re.I)
SKIP = re.compile(r"(^|/)(node_modules|vendor|third_party|\.venv|site-packages)/", re.I)
MAXB = 200_000


def cat_of(p):
    if SKIP.search(p):
        return None
    if DEF.search(p):
        return "md"
    if SKILL.search(p):
        return "skill"
    if README.search(p):
        return "readme"
    if CONFIG.search(p):
        return "config"
    if DOC.search(p) and not DOCSKIP.search(p):
        return "doc"
    return None


st = pd.read_csv("data/repos/_status.csv").set_index("repo_id").path.to_dict()
s = pd.read_parquet("data/derived/storyB_t2_defs_at_stop.parquet")
s = s[s.commit.notna()].drop_duplicates(["repo_id", "commit"])


def git(path, *args, inp=None):
    return subprocess.run(["git", "-C", path, *args], input=inp, capture_output=True)


def per_repo(item):
    repo, g = item
    path = st[repo]
    tree, need = [], set()
    for c in g.commit:
        out = git(path, "ls-tree", "-r", c).stdout.decode("utf-8", "replace")
        for ln in out.splitlines():
            meta, _, p = ln.partition("\t")
            parts = meta.split()
            if len(parts) != 3 or parts[1] != "blob":
                continue
            k = cat_of(p)
            if k:
                tree.append(dict(repo_id=repo, commit=c, path=p, cat=k, sha=parts[2]))
                need.add(parts[2])
    # 欠けている blob
    mis = set()
    for c in g.commit:
        out = git(path, "rev-list", "--objects", "--no-walk", "--missing=print", c).stdout.decode("utf-8", "replace")
        mis |= {ln[1:].split()[0] for ln in out.splitlines() if ln.startswith("?")}
    want = need & mis
    if want:
        git(path, "-c", "fetch.negotiationAlgorithm=noop", "fetch", "origin", "--no-tags", "--no-write-fetch-head",
            "--recurse-submodules=no", "--filter=blob:none", "--stdin", inp=("\n".join(sorted(want)) + "\n").encode())
    blobs = []
    shas = sorted(need)
    # 取れたかを確かめる(取れなかったものは cat-file に渡さない。渡すと 1 つずつ取りに行く)
    still = set()
    if want:
        for c in g.commit:
            out = git(path, "rev-list", "--objects", "--no-walk", "--missing=print", c).stdout.decode("utf-8", "replace")
            still |= {ln[1:].split()[0] for ln in out.splitlines() if ln.startswith("?")}
    ok = [x for x in shas if x not in still]
    if ok:
        chk = git(path, "cat-file", "--batch-check=%(objectname) %(objectsize)", inp=("\n".join(ok) + "\n").encode()).stdout.decode().splitlines()
        size = {a.split()[0]: int(a.split()[1]) for a in chk if len(a.split()) == 2 and a.split()[1].isdigit()}
        small = [x for x in ok if size.get(x, MAXB + 1) <= MAXB]
        raw = git(path, "cat-file", "--batch", inp=("\n".join(small) + "\n").encode()).stdout if small else b""
        i = 0
        for x in small:
            hdr_end = raw.index(b"\n", i)
            n = int(raw[i:hdr_end].split()[2])
            body = raw[hdr_end + 1: hdr_end + 1 + n]
            i = hdr_end + 1 + n + 1
            blobs.append(dict(repo_id=repo, sha=x, text=body.decode("utf-8", "replace"), state="ok"))
        blobs += [dict(repo_id=repo, sha=x, text="", state="too_big") for x in ok if x not in set(small)]
    blobs += [dict(repo_id=repo, sha=x, text="", state="missing") for x in shas if x in still]
    return tree, blobs, len(need), len(want), len(still)


T, B = [], []
done = 0
with ThreadPoolExecutor(6) as ex:
    for tree, blobs, n, w, m in ex.map(per_repo, s.groupby("repo_id")):
        T += tree
        B += blobs
        done += 1
        if done % 20 == 0:
            print(f"{done} repo・ファイル {len(T)}・blob {len(B)}", flush=True)
t = pd.DataFrame(T)
b = pd.DataFrame(B)
t.to_parquet("data/derived/storyB_t2_tree_files.parquet", index=False)
b.to_parquet("data/derived/storyB_t2_blobs.parquet", index=False)
print(t.groupby("cat").size().to_string())
print(b.state.value_counts().to_string())

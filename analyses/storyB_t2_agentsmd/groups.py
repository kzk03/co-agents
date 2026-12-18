"""案 K:Claude Code が AGENTS.md を読み込むかどうかで、セッションを群に分ける(2026-12-15、トラック 2)。

背景: 主張 251 で、CLAUDE.md が AGENTS.md へのシンボリックリンクか @AGENTS.md で取り込むとき、Claude Code は AGENTS.md を読み込むと分かった。
  AGENTS.md だけがあり CLAUDE.md が無い(または取り込まない)リポジトリでは、Claude Code は AGENTS.md を自動で読まない。
  同じ「md がある」でも、エージェントに届いているかが違う。届いていない群で止めが多いなら、md は読み込まれて初めて効く。
何をしたか: Claude Code のセッション(sessions.agent)で、最初の呼び出し時点の commit(storyB_defs_at_first_call)の定義ファイルから群を作る:
  なし / CLAUDE.md だけ / AGENTS.md だけ(読まれない)/ 両方・取り込みなし(AGENTS.md は読まれない)/ 両方・CLAUDE.md が AGENTS.md を取り込む(リンク・@)。
  ルートのファイルだけを見る。CLAUDE.md の中身は git cat-file で取る(欠けていればリポジトリごとにまとめて fetch)。
  止め率 = Bash の呼び出し(tool_calls_cond、entireio 除く)のうち rejected・interrupted。補っていない人だけ。人単位 bootstrap 2,000・seed 0。
データ: data/derived/storyB_defs_at_first_call.parquet・tool_calls_cond.parquet、data/swe-chat/sessions.parquet、data/repos/*.git
出力: data/derived/storyB_t2_agentsmd_groups.parquet(1 セッション 1 行)・標準出力
再現: nice -n 10 docker compose run --rm -T app python analyses/storyB_t2_agentsmd/groups.py
"""
import re
import subprocess

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
st = pd.read_csv("data/repos/_status.csv").set_index("repo_id").path.to_dict()
f = pd.read_parquet(f"{OUT}/storyB_defs_at_first_call.parquet")
ag = duckdb.sql("select session_id, any_value(agent) agent from 'data/swe-chat/sessions.parquet' group by 1").df()
f = f.merge(ag, on="session_id", how="left", suffixes=("_x", ""))
f = f[(f.agent == "Claude Code") & f.cloned.fillna(False).astype(bool) & f.commit.notna()].copy()
f["files"] = f.def_files.fillna("").str.split("|")
f["root_claude"] = f.files.map(lambda L: next((x for x in L if x.lower() in ("claude.md", ".claude/claude.md")), None))
f["root_agents"] = f.files.map(lambda L: "AGENTS.md" in L)


def git(path, *a, inp=None):
    return subprocess.run(["git", "-C", path, *a], input=inp, capture_output=True)


need = f[f.root_claude.notna() & f.root_agents].drop_duplicates(["repo_id", "commit", "root_claude"])
body = {}
for repo, g in need.groupby("repo_id"):
    path = st[repo]
    specs = [f"{c}:{p}" for c, p in zip(g.commit, g.root_claude)]
    shas = {}
    for s in specs:
        r = git(path, "rev-parse", s)
        if r.returncode == 0:
            shas[s] = r.stdout.decode().strip()
    mis = set()
    for c in g.commit.unique():
        out = git(path, "rev-list", "--objects", "--no-walk", "--missing=print", c).stdout.decode("utf-8", "replace")
        mis |= {ln[1:].split()[0] for ln in out.splitlines() if ln.startswith("?")}
    want = {v for v in shas.values() if v in mis}
    if want:
        git(path, "-c", "fetch.negotiationAlgorithm=noop", "fetch", "origin", "--no-tags", "--no-write-fetch-head", "--recurse-submodules=no",
            "--filter=blob:none", "--stdin", inp=("\n".join(want) + "\n").encode())
    for s, v in shas.items():
        r = git(path, "cat-file", "-p", v)
        body[(repo, s)] = r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def imports_agents(r):
    t = body.get((r.repo_id, f"{r.commit}:{r.root_claude}"))
    if t is None:
        return None
    if "\n" not in t.strip() and t.strip().lstrip("./") in ("AGENTS.md", "../AGENTS.md"):
        return True
    return bool(re.search(r"(?<![\w`])@(\./)?AGENTS\.md", t))


f["imp"] = [imports_agents(r) if (r.root_claude and r.root_agents) else None for r in f.itertuples()]
f["群"] = np.select([f.root_claude.isna() & ~f.root_agents, f.root_claude.notna() & ~f.root_agents, f.root_claude.isna() & f.root_agents,
                     f.imp == True, f.imp == False],  # noqa: E712
                    ["なし", "CLAUDE.md だけ", "AGENTS.md だけ(読まれない)", "両方・取り込む", "両方・取り込みなし"], "両方・中身不明")
c = duckdb.sql("""select session_id, user_id, user_inferred, outcome from 'data/derived/tool_calls_cond.parquet'
                  where tool_name='Bash' and not coalesce(is_entireio,false)""").df()
c = c[~c.user_inferred.fillna(False).astype(bool)]
s = c.groupby(["session_id", "user_id"]).agg(n=("outcome", "size"), stop=("outcome", lambda x: x.isin(["rejected", "interrupted"]).sum())).reset_index()
f = f.merge(s, on="session_id", how="inner")
f.drop(columns=["files"]).to_parquet(f"{OUT}/storyB_t2_agentsmd_groups.parquet", index=False)
rng = np.random.default_rng(0)
print("群ごと(Claude Code、補っていない人、Bash):")
for g_, d in f.groupby("群"):
    pu = d.groupby("user_id")[["stop", "n"]].sum().to_numpy()
    v = [x[:, 0].sum() / x[:, 1].sum() for x in (pu[rng.integers(0, len(pu), len(pu))] for _ in range(2000))]
    print(f"  {g_}: セッション {len(d)}・人 {d.user_id.nunique()}・repo {d.repo_id.nunique()}・Bash {d.n.sum()}・止め {d.stop.sum()}"
          f"・{d.stop.sum()/d.n.sum()*1000:.2f}‰ [{np.percentile(v, 2.5)*1000:.2f}, {np.percentile(v, 97.5)*1000:.2f}]")
# 群を移ったリポジトリ(読まれない → 取り込む)
x = f[f.群.isin(["AGENTS.md だけ(読まれない)", "両方・取り込みなし", "両方・取り込む"])].copy()
x["loaded"] = x.群 == "両方・取り込む"
mv = x.groupby("repo_id").loaded.agg(["min", "max", "size"])
print(f"\nAGENTS.md がある repo {len(mv)}: 読まれる/読まれないの両方の時期がある repo {((mv['min'] == False) & (mv['max'] == True)).sum()}")  # noqa: E712

"""T2-1 止めた時点に近い md の表を、共有の session_defs と別に作る(2026-12-15、トラック 2)。

背景: data/derived/session_defs.parquet の時刻 t(sessions.parquet の session_started_at、空なら created_at)は、
  セッションの最初の呼び出しより後が 93.8%(worklog 2026-12-15)で、ほぼセッションの終わり。
  そのため「止めた時点の md」と言っていたものは、終わり近くの md を見ている。
何をしたか: pipeline/defs_at_session.py と同じ選び方(セッションの branch が clone にあればそれ、無ければ HEAD。
  t より前の最新 commit のツリーから定義ファイル 7 種のパスを列挙)で、t だけを替えた 2 つの表を作る。
  (1) t = そのセッションの最初のツール呼び出しの時刻(tool_calls.parquet の最小 timestamp)。呼び出しの無いセッションは t が空。
  (2) t = 止めた呼び出しの時刻(却下・中断の判断の表 triples_judgment_map・interrupt_judgment_map と、
      triples_judgments_all 729 対を元の表に結んだ ts)。キーは (session_id, tool_call_id)。
  git の --before には UTC の ISO 時刻を渡す(コンテナは UTC)。共有の表・パイプラインは書き換えない。
データ: data/swe-chat/sessions.parquet、data/derived/tool_calls.parquet・session_defs.parquet(branch・repo_id を読むだけ)、
  triples_judgment_map・interrupt_judgment_map・triples_judgments_all・triples_judgment_sort・interrupt_corrections・triples_noacc_pool、data/repos/*.git
出力: data/derived/storyB_defs_at_first_call.parquet(1 セッション 1 行)・data/derived/storyB_t2_defs_at_stop.parquet(1 止め 1 行)
再現: nice -n 10 docker compose run --rm -T app python analyses/storyB_t2_md_at_start/build_defs.py(git は Docker の 2.39 を使う)
"""
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor

import duckdb
import pandas as pd

OUT = "data/derived"
DEF = re.compile(r"(^|/)(CLAUDE\.md|AGENTS\.md|GEMINI\.md|\.cursorrules|\.windsurfrules|"
                 r"copilot-instructions\.md)$|(^|/)\.cursor/rules/[^/]+\.mdc?$", re.I)
status = pd.read_csv("data/repos/_status.csv")
ok = status[status.status == "ok"].set_index("repo_id").path.to_dict()
sd = pd.read_parquet(f"{OUT}/session_defs.parquet")
assert not sd.session_id.duplicated().any()


def git(path, *args):
    r = subprocess.run(["git", "-C", path, *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def per_repo(item):
    """item = (repo_id, 行の DataFrame: key, branch, t)。同じ選び方で commit と def_files を返す。"""
    repo_id, g = item
    path = ok.get(repo_id)
    out = []
    if path is None:
        return [dict(key=k, cloned=False) for k in g.key]
    heads = set((git(path, "for-each-ref", "--format=%(refname:short)", "refs/heads") or "").split())
    tree_cache = {}
    for row in g.itertuples():
        ref = row.branch if row.branch in heads else "HEAD"
        before = pd.Timestamp(row.t).tz_convert("UTC").isoformat() if pd.notna(row.t) else None
        commit = git(path, "rev-list", "-1", f"--before={before}", ref) if before else None
        files = []
        if commit:
            if commit not in tree_cache:
                ls = git(path, "ls-tree", "-r", "--name-only", commit) or ""
                tree_cache[commit] = [f for f in ls.splitlines() if DEF.search(f)]
            files = tree_cache[commit]
        out.append(dict(key=row.key, cloned=True, ref_used=ref, commit=commit, def_files="|".join(files), n_def=len(files),
                        has_claude=any(f.lower().endswith("claude.md") for f in files),
                        has_agents=any(f.lower().endswith("agents.md") for f in files)))
    return out


def run(df):
    with ThreadPoolExecutor(16) as ex:
        rows = [r for part in ex.map(per_repo, df.groupby("repo_id")) for r in part]
    res = pd.DataFrame(rows)
    m = df.merge(res, on="key", how="left")
    assert len(m) == len(df)
    return m


# ---- (1) 最初の呼び出しの時刻
first = duckdb.sql(f"select session_id, min(timestamp) as t from '{OUT}/tool_calls.parquet' where timestamp is not null group by 1").df()
first["t"] = pd.to_datetime(first.t, utc=True)
s1 = sd[["session_id", "repo_id", "branch", "agent", "t"]].rename(columns={"t": "t_old"}).merge(first, on="session_id", how="left")
assert len(s1) == len(sd)
s1["t_old"] = pd.to_datetime(s1.t_old).dt.tz_localize("UTC")
s1["key"] = s1.session_id
a = run(s1).drop(columns="key")
a.to_parquet(f"{OUT}/storyB_defs_at_first_call.parquet", index=False)
c = a[a.cloned & a.t.notna()]
print(f"(1) セッション {len(a)}・最初の呼び出しあり {a.t.notna().sum()}・clone あり {len(c)}・commit {c.commit.notna().sum()}・md あり {(c.n_def > 0).sum()}")

# ---- (2) 止めた呼び出しの時刻
KEY = ["session_id", "tool_call_id"]
st = []
for f in ["triples_judgment_map", "interrupt_judgment_map"]:
    x = pd.read_parquet(f"{OUT}/{f}.parquet")[KEY + ["ts"]]
    st.append(x)
P = pd.read_parquet(f"{OUT}/triples_judgments_all.parquet")
K3 = ["session_id", "norm_reason", "rej_cmd"]


def keyed(d):
    d = d.copy()
    for k in K3:
        d[k] = d[k].map(str)
    return d[K3 + ["ts", "tool_call_id"]].drop_duplicates(K3)


SRC = {"却下・差あり": keyed(pd.read_parquet(f"{OUT}/triples_judgment_sort.parquet")),
       "中断・C あり": keyed(pd.read_parquet(f"{OUT}/interrupt_corrections.parquet")),
       "中断・C なし": keyed(pd.read_parquet(f"{OUT}/interrupt_corrections.parquet"))}
q = pd.read_parquet(f"{OUT}/triples_noacc_pool.parquet")
SRC["却下・通った案なし"] = keyed(q[q.rej_cmd.notna()])
for src, g in P.assign(**{k: P[k].map(str) for k in K3}).groupby("source"):
    m = g.merge(SRC[src], on=K3, how="left")
    assert len(m) == len(g) and m.ts.notna().all()
    st.append(m[KEY + ["ts"]])
S = pd.concat(st).drop_duplicates(KEY).reset_index(drop=True)
S["ts"] = pd.to_datetime(S.ts, utc=True)
S = S.merge(sd[["session_id", "repo_id", "branch"]], on="session_id", how="left")
print(f"(2) 止め {len(S)}・session_defs に無い {S.repo_id.isna().sum()}")
S = S[S.repo_id.notna()].rename(columns={"ts": "t"})
S["key"] = list(zip(S.session_id, S.tool_call_id))
b = run(S).drop(columns="key")
b.to_parquet(f"{OUT}/storyB_t2_defs_at_stop.parquet", index=False)
print(f"   clone あり {b.cloned.sum()}・commit {b.commit.notna().sum()}・md あり {(b.n_def > 0).sum()}")

"""案 L の 5:コマンドの規則だけで、規則が足される前後に従う割合が上がるかを見直す(2026-12-15、トラック 2)。

背景: comply.py の文字列の一致は精度が低かった(背いたと数えた 20 件のうち本物 約 4)。
何をしたか:
  コマンドの規則 = X・Y がどちらも「プログラム名 [+ サブコマンド 1 語]」の形で、プログラム名が Bash の区切りの先頭に 50 回以上出るもの
    (例 uv run ← python、pnpm ← npm、xcodebuild ← swift build、prek ← pre-commit)。X と Y が同じ語で始まる規則
    (cargo +nightly fmt ← cargo fmt など)も含める。X が Y で始まるとき(uv run python ← python は無い)は、より長い方から当てる。
  使った = エージェントの Bash のコマンド(entireio 除く)を && ; || | 改行 で区切った各区切りの先頭(env の代入・sudo・cd は飛ばす)が、
    X か Y で始まる(語の境目つき)。
  あとは comply2.py と同じ:読み込むエージェントの、同じ規則の 後 − 前(規則を等しく重みづけ)、偽の日時(60 日前)、読まないエージェント。
  リポジトリ単位の bootstrap 2,000・seed 0、MDE。背いたと数えた 20 件を書き出して読む。
データ: data/derived/storyB_t2_rules・storyB_t2_agentsmd_groups・tool_calls_cond.parquet、data/swe-chat/sessions.parquet
出力: data/derived/storyB_t2_rule_use_cmd.parquet・audit_samples/storyB_t2_rule_cmd_violations20.tsv
再現: extract.py の後に nice -n 10 docker compose run --rm -T app python analyses/storyB_t2_rules/comply3.py
"""
import re
from collections import Counter

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
R = pd.read_parquet(f"{OUT}/storyB_t2_rules.parquet")
R = R[R.file.isin(["CLAUDE.md", "AGENTS.md"])].reset_index(drop=True)
R["date"] = pd.to_datetime(R.date, utc=True)
R["rid"] = range(len(R))
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
b = con.sql("""select session_id, repo_id, timestamp, command from 'data/derived/tool_calls_cond.parquet'
               where tool_name='Bash' and command is not null and timestamp is not null and not coalesce(is_entireio,false)""").df()
SEP = re.compile(r"&&|\|\||;|\||\n")
SKIP = re.compile(r"^(?:\s*(?:[A-Z_][A-Z0-9_]*=\S*|sudo|cd\s+\S+|time|nice(?:\s+-n\s*\d+)?|exec)\s+)+")


def heads(cmd):
    out = []
    for seg in SEP.split(cmd):
        s = SKIP.sub("", seg.strip())
        if s:
            out.append(s)
    return out


b["segs"] = b.command.map(heads)
prog = Counter(s.split()[0] for L in b.segs for s in L if s.split())
CMD = re.compile(r"^[a-z][\w.+-]*(?: [\w.+:-]+)?$")


def is_cmd(x):
    return bool(CMD.match(x)) and prog[x.split()[0]] >= 50


R = R[R.X.map(is_cmd) & R.Y.map(is_cmd)].reset_index(drop=True)
print(f"コマンドの規則 {len(R)}(repo {R.repo_id.nunique()})")
for r in R.itertuples():
    print(f"   {r.repo_id[:30]:30s} {r.file:9s} {r.X} ← {r.Y}")
ses = con.sql("select session_id, any_value(agent) agent from 'data/swe-chat/sessions.parquet' group by 1").df()
grp = pd.read_parquet(f"{OUT}/storyB_t2_agentsmd_groups.parquet")[["session_id", "群"]]
b = b[b.repo_id.isin(R.repo_id)]
start = b.groupby("session_id").timestamp.min()
LOADS_AGENTS = {"Codex", "OpenCode", "Pi", "Cursor", "Copilot CLI", "Gemini CLI", "Kimi Code", "Oh My Pi", "Grok CLI", "Factory AI Droid"}


def loads(agent, file, g):
    if agent == "Claude Code":
        if file == "CLAUDE.md" or g == "両方・取り込む":
            return True
        if g in ("AGENTS.md だけ(読まれない)", "両方・取り込みなし"):
            return False
        return None
    if file == "AGENTS.md" and agent in LOADS_AGENTS:
        return True
    if file == "CLAUDE.md" and agent == "Codex":
        return False
    return None


def starts(s, w):
    return s == w or s.startswith(w + " ")


A = dict(zip(ses.session_id, ses.agent))
Gm = dict(zip(grp.session_id, grp.群))
rows, ex = [], []
for r in R.itertuples():
    g = b[b.repo_id == r.repo_id]
    longer_first = sorted([("X", r.X), ("Y", r.Y)], key=lambda t: -len(t[1]))
    for sid, h in g.groupby("session_id"):
        nx = ny = 0
        for cmd, L in zip(h.command, h.segs):
            for s in L:
                for lab, w in longer_first:
                    if starts(s, w):
                        if lab == "X":
                            nx += 1
                        else:
                            ny += 1
                            ex.append(dict(rid=r.rid, session_id=sid, seg=s[:200]))
                        break
        if nx + ny:
            st = pd.Timestamp(start[sid])
            rows.append(dict(rid=r.rid, repo_id=r.repo_id, file=r.file, X=r.X, Y=r.Y, session_id=sid, agent=A.get(sid),
                             after=st >= r.date, loads=loads(A.get(sid), r.file, Gm.get(sid)), nx=nx, ny=ny, start=st, rule_date=r.date))
U = pd.DataFrame(rows)
U.to_parquet(f"{OUT}/storyB_t2_rule_use_cmd.parquet", index=False)
print(f"\n規則 × セッション {len(U)}(規則 {U.rid.nunique()}・repo {U.repo_id.nunique()})")
print(U.groupby(["loads", "after"], dropna=False).agg(規則=("rid", "nunique"), セッション=("session_id", "nunique"), X=("nx", "sum"), Y=("ny", "sum")).to_string())
rng = np.random.default_rng(0)


def per_rule(d, col):
    g = d.groupby(["rid", col])[["nx", "ny"]].sum()
    g["p"] = g.nx / (g.nx + g.ny)
    return g.p.unstack().dropna()


def boot(d, col="after"):
    w = per_rule(d, col)
    if len(w) == 0:
        return "規則 0"
    d = d[d.rid.isin(w.index)]
    reps = d.repo_id.unique()
    G = {k: x for k, x in d.groupby("repo_id")}
    v = []
    for _ in range(2000):
        ww = per_rule(pd.concat([G[k] for k in rng.choice(reps, len(reps))]), col)
        v.append((ww[True] - ww[False]).mean() if len(ww) else np.nan)
    return (f"{(w[True] - w[False]).mean()*100:+.1f}pt [{np.nanpercentile(v, 2.5)*100:+.1f}, {np.nanpercentile(v, 97.5)*100:+.1f}]・MDE {2.8*np.nanstd(v)*100:.1f}pt"
            f"(規則 {len(w)}・repo {len(reps)}・前 {w[False].mean()*100:.1f}% → 後 {w[True].mean()*100:.1f}%)")


L = U[U.loads == True]  # noqa: E712
print("\n読み込むエージェント 後 − 前:", boot(L))
F = L[L.start < L.rule_date].copy()
F["fake"] = F.start >= F.rule_date - pd.Timedelta(days=60)
print("偽の日時(60 日前):", boot(F, "fake"))
print("読み込まないエージェント 後 − 前:", boot(U[U.loads == False]))  # noqa: E712
print("読み込みが分からないものも含めた全体 後 − 前:", boot(U))
w = per_rule(L, "after")
print("\n規則ごと(読み込む側):")
for rid in w.index:
    r = R[R.rid == rid].iloc[0]
    n = L[L.rid == rid]
    print(f"   {r.repo_id[:28]:28s} {r.X} ← {r.Y}: 前 {w.loc[rid, False]*100:.0f}% → 後 {w.loc[rid, True]*100:.0f}%(セッション {n.session_id.nunique()})")
E = pd.DataFrame(ex)
E = E.merge(U[["rid", "session_id", "loads", "after"]], on=["rid", "session_id"])
E = E[(E.loads == True) & (E.after == True)]  # noqa: E712
s = E.sample(min(20, len(E)), random_state=0).merge(R[["rid", "repo_id", "X", "Y"]], on="rid")
s.to_csv(f"{OUT}/audit_samples/storyB_t2_rule_cmd_violations20.tsv", sep="\t", index=False)
print("\n背いたと数えた区切り 20:")
for x in s.itertuples():
    print(f"   {x.repo_id[:22]:22s} {x.X} ← {x.Y} | {x.seg[:150]}")

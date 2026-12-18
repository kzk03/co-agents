"""案 L の 2:md の「X instead of Y」規則に、エージェントが従ったか。規則を読み込むエージェントと読み込まないエージェントで、規則の前後を比べる(差の差)(2026-12-15、トラック 2)。

背景: 止め率で md が届くかの効き目を見るのは件数不足だった(主張 253)。規則ごとに「当てはまる場面」(X か Y を使った場面)を分母にすれば件数が取れる。
  同じリポジトリ・同じ規則でも、ファイルとエージェントの組み合わせで規則が文脈に入るかが変わる:
    CLAUDE.md の規則 → Claude Code は読み込む / Codex は読み込まない。
    AGENTS.md の規則 → Codex・OpenCode・Pi・Cursor・Copilot CLI・Gemini CLI などは読み込む / Claude Code は CLAUDE.md が取り込むときだけ読み込む。
何をしたか:
  規則 = extract.py の (repo, ルートの CLAUDE.md か AGENTS.md, 日時, X, Y)。
  場面 = そのリポジトリのセッションで、エージェントの Bash のコマンド(tool_calls_cond)と、Edit・Write で足した行(conversations)に、
    X か Y がそのままの文字列として出た回数(X が Y を含むとき(例 uv run python ⊃ python)は X を先に数えて取り除いてから Y を数える)。
  従った割合 = X / (X + Y)、規則ごとに回数で足し合わせる。
  時期 = セッションの最初の呼び出しが規則の日時より前 / 後。
  読み込み = 上の決まり。Claude Code × AGENTS.md は storyB_t2_agentsmd_groups の群(両方・取り込む なら読む、AGENTS.md だけ・両方取り込みなし なら読まない、不明は除く)。
  差の差 = (後 − 前)_読むエージェント − (後 − 前)_読まないエージェント。規則ごとの回数を足した割合で、リポジトリ単位の bootstrap 2,000・seed 0。
  主な数字は「両方の時期・両方のエージェントの種類に場面がある規則」だけで出す。entireio は除く。
データ: data/derived/storyB_t2_rules・storyB_t2_agentsmd_groups・tool_calls_cond.parquet、data/swe-chat/conversations・sessions.parquet
出力: data/derived/storyB_t2_rule_use.parquet(規則 × セッションの回数)・標準出力
再現: extract.py・analyses/storyB_t2_agentsmd/groups.py の後に nice -n 10 docker compose run --rm -T app python analyses/storyB_t2_rules/comply.py
"""
import json

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
R = pd.read_parquet(f"{OUT}/storyB_t2_rules.parquet")
R = R[R.file.isin(["CLAUDE.md", "AGENTS.md"])].reset_index(drop=True)
R["date"] = pd.to_datetime(R.date, utc=True)
R["rid"] = range(len(R))
repos = "','".join(R.repo_id.unique().tolist()).replace("''", "'")
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
ses = con.sql(f"""select session_id, any_value(agent) agent from 'data/swe-chat/sessions.parquet' group by 1""").df()
b = con.sql(f"""select session_id, repo_id, timestamp, command as txt from 'data/derived/tool_calls_cond.parquet'
               where tool_name='Bash' and command is not null and not coalesce(is_entireio,false) and repo_id in ('{repos}')""").df()
e = con.sql(f"""select session_id, any_value(repo_id) repo_id, min(timestamp) timestamp, any_value(tool_input_json) js
               from 'data/swe-chat/conversations.parquet'
               where tool_name in ('Edit','Write','MultiEdit') and tool_input_json is not null and repo_id in ('{repos}')
               group by session_id, tool_call_id""").df()


def added(js):
    try:
        j = json.loads(js)
    except Exception:
        return ""
    if "content" in j:
        return str(j.get("content") or "")
    eds = j.get("edits") if isinstance(j.get("edits"), list) else [j]
    out = []
    for x in eds:
        old = set(str(x.get("old_string") or "").splitlines())
        out += [ln for ln in str(x.get("new_string") or "").splitlines() if ln not in old]
    return "\n".join(out)


e["txt"] = e.js.map(added)
T = pd.concat([b[["session_id", "repo_id", "txt"]], e[["session_id", "repo_id", "txt"]]], ignore_index=True)
start = pd.concat([b[["session_id", "timestamp"]], e[["session_id", "timestamp"]]]).groupby("session_id").timestamp.min()
S = T.groupby(["repo_id", "session_id"]).txt.apply(lambda s: "\n".join(s)).reset_index()
S["start"] = pd.to_datetime(S.session_id.map(start), utc=True)
S = S.merge(ses, on="session_id", how="left")
grp = pd.read_parquet(f"{OUT}/storyB_t2_agentsmd_groups.parquet")[["session_id", "群"]]
S = S.merge(grp, on="session_id", how="left")
print(f"規則 {len(R)}(repo {R.repo_id.nunique()})・セッション {len(S)}")
LOADS_AGENTS = {"Codex", "OpenCode", "Pi", "Cursor", "Copilot CLI", "Gemini CLI", "Kimi Code", "Oh My Pi", "Grok CLI", "Factory AI Droid"}


def loads(agent, file, g):
    if agent == "Claude Code":
        if file == "CLAUDE.md":
            return True
        if g == "両方・取り込む":
            return True
        if g in ("AGENTS.md だけ(読まれない)", "両方・取り込みなし"):
            return False
        return None
    if file == "AGENTS.md" and agent in LOADS_AGENTS:
        return True
    if file == "CLAUDE.md" and agent == "Codex":
        return False
    return None


rows = []
BY = {k: g for k, g in S.groupby("repo_id")}
for r in R.itertuples():
    g = BY.get(r.repo_id)
    if g is None:
        continue
    for s in g.itertuples():
        t = s.txt
        nx = t.count(r.X)
        ny = (t.replace(r.X, "\0") if r.Y in r.X else t).count(r.Y)
        if nx + ny == 0:
            continue
        rows.append(dict(rid=r.rid, repo_id=r.repo_id, file=r.file, X=r.X, Y=r.Y, session_id=s.session_id, agent=s.agent,
                         after=bool(s.start >= r.date) if pd.notna(s.start) else None, loads=loads(s.agent, r.file, s.群), nx=nx, ny=ny,
                         start=s.start, rule_date=r.date))
U = pd.DataFrame(rows)
U.to_parquet(f"{OUT}/storyB_t2_rule_use.parquet", index=False)
print(f"規則が当てはまる 規則 × セッション {len(U)}(規則 {U.rid.nunique()}・repo {U.repo_id.nunique()})")
print(U.groupby(["loads", "after"], dropna=False).agg(規則=("rid", "nunique"), セッション=("session_id", "nunique"), X=("nx", "sum"), Y=("ny", "sum")).to_string())
# 比べは comply2.py

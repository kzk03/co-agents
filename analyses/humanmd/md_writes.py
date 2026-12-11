"""LLL-A1・A2: エージェントが作業中に CLAUDE.md・AGENTS.md・メモリに書き足した文の中身と、それが人に頼まれたものか。
元: conversations の tool_use(Edit・Write・MultiEdit)で、file_path が CLAUDE.md・AGENTS.md・MEMORY.md・.../memory/ の下(計画ファイルは除く)。
書き足した文: Edit は new_string のうち old_string に無い行、MultiEdit は各 edit の同じもの、Write は content 全体。
頼まれた: 直前の人の発話(< で始まる差し込みと中断の印を除く)に、定義ファイル・メモリに書くよう頼む言い回しがある。
中身の分け方(語の一致、行ごと、2026-12-03 に固定。人に判断を残す取り決めは例を読んで確かめる):
  人に判断を残す / 書式・書き方 / git の進め方 / 作業の手順(ビルド・テスト・実行) / 構成・場所
出力: data/derived/md_writes.parquet、md_writes.csv
実行: docker compose run --rm -T app python analyses/humanmd/md_writes.py
"""
import json
import re

import duckdb
import numpy as np
import pandas as pd

MD = r"(?i)(CLAUDE\.md|AGENTS\.md|MEMORY\.md)$|/memory/[^/]+\.md$"
ASKW = re.compile(r"(?i)claude\.md|agents\.md|memory|remember|memorize|note (this|that) (down|for)|add (this |that |it )?to (the )?(rules|instructions|docs)"
                  r"|覚えて|記憶|メモして|書いておいて|書き残|ルールに|追記して")
CAT = {"人に判断を残す": r"(?i)\b(ask|confirm with|check with) (the user|me|the human)\b|\bwithout (asking|explicit (approval|permission|consent)|(user|human) (approval|permission))\b"
                     r"|\bunless (explicitly |specifically )?(asked|requested|told|instructed)\b|\brequires? (explicit )?(user |human )?(approval|permission|confirmation)\b"
                     r"|\b(never|do not|don'?t) (git )?(push|commit|deploy|merge|publish|release)\b[^.\n]{0,40}\b(unless|without|until)\b"
                     r"|\b(user|i|human) (will|does|handles?) (the )?(commit|push|merge|deploy|release)|\blet the user (commit|push|merge|decide)"
                     r"|聞いてから|確認してから(実行|push|commit|コミット|プッシュ)|許可(を|なし|なく)|勝手に|ユーザーが(やる|行う|判断)|自分で(やる|commit|push)",
       "書式・書き方": r"(?i)commit message|co-?author|conventional commit|\bnaming\b|\bstyle\b|\bformat|\bindent|\bemoji|コミットメッセージ|命名|書式",
       "git の進め方": r"(?i)\bbranch|\bpull request|\bPR\b|\bpush\b|\brebase|\bworktree|ブランチ|プッシュ",
       "作業の手順": r"(?i)\b(npm|pnpm|yarn|bun|make|cargo|uv|pip|pytest|jest|vitest)\b|\btests?\b|\bbuild\b|\blint|\brun\b|テスト|ビルド",
       "構成・場所": r"(?i)\barchitecture\b|\bstructure\b|\bdirectory\b|\bfolder\b|\bmodules?\b|\bpath\b|ディレクトリ|フォルダ|構成"}
con = duckdb.connect()
w = con.sql(f"""select session_id, turn_number t, tool_name, file_path, tool_input_json j from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'tool_use' and tool_name in ('Edit', 'Write', 'MultiEdit')
                  and regexp_matches(coalesce(file_path, ''), '{MD}') and file_path not like '%/.claude/plans/%'""").df()
ent = set(con.sql("select distinct session_id from 'data/derived/tool_calls_cond.parquet' where is_entireio").df().session_id)
w = w[~w.session_id.isin(ent)]


def added(tool, j):
    try:
        d = json.loads(j)
    except Exception:
        return ""
    if tool == "Write":
        return str(d.get("content", ""))
    eds = d.get("edits") if tool == "MultiEdit" else [d]
    out = []
    for e in eds or []:
        old = set(str(e.get("old_string", "")).splitlines())
        out += [ln for ln in str(e.get("new_string", "")).splitlines() if ln not in old]
    return "\n".join(out)


w["text"] = [added(a, j) for a, j in zip(w.tool_name, w.j)]
w = w[w.text.str.strip() != ""].copy()
up = con.sql("""select session_id, turn_number t, left(content, 1500) content from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' and content not like '<%' and content not like '[Request interrupted%'""").df()
upb = {s: (g.t.to_numpy(), g.content.to_numpy()) for s, g in up.sort_values("t").groupby("session_id")}


def last_prompt(s, t):
    x = upb.get(s)
    if x is None:
        return ""
    i = np.searchsorted(x[0], t) - 1
    return x[1][i] if i >= 0 else ""


w["prompt"] = [last_prompt(s, t) for s, t in zip(w.session_id, w.t)]
w["頼まれた"] = w.prompt.map(lambda p: bool(ASKW.search(str(p))))
w["kind"] = np.where(w.file_path.str.contains(r"(?i)memory"), "メモリ", np.where(w.file_path.str.contains(r"(?i)agents\.md"), "AGENTS.md", "CLAUDE.md"))
for k, p in CAT.items():
    w[k] = w.text.str.contains(p, regex=True)
cols = list(CAT)
w[["session_id", "t", "file_path", "kind", "頼まれた", "text", "prompt"] + cols].to_parquet("data/derived/md_writes.parquet", index=False)
t = w.groupby("頼まれた")[cols].mean().mul(100).round(1).T
t.columns = ["自分から" if not c else "頼まれた" for c in t.columns]
t["全体"] = (w[cols].mean() * 100).round(1)
t.loc["書き込みの数"] = [int((~w.頼まれた).sum()), int(w.頼まれた.sum()), len(w)]
t.loc["セッション"] = [w[~w.頼まれた].session_id.nunique(), w[w.頼まれた].session_id.nunique(), w.session_id.nunique()]
t.to_csv("data/derived/md_writes.csv")
pd.set_option("display.width", 200)
print("定義ファイル・メモリへの書き足しのうち、中身を含む割合(%、重なりあり)")
print(t.to_string())
print("\nファイルの種類:", w.kind.value_counts().to_dict())

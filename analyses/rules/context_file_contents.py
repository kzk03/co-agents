"""KKK1: SWE-chat に読み込まれた定義ファイル(CLAUDE.md・AGENTS.md など)の中身を、Agent READMEs(arXiv 2511.12884)に近い分類と、
「人に判断を残す取り決め」で数える。
元: conversations の attachment のうち type = nested_memory(作業中に下のフォルダの定義ファイルが読み込まれたもの)。
いちばん上の CLAUDE.md はシステムの指示として渡され記録に残らないので、ここには入らない(偏りに注意)。
同じ道・同じ中身のファイルは 1 つに数える。分類は語の一致(2026-12-03 に固定、人に判断を残す取り決めは例を読んで確かめる)。
出力: data/derived/context_file_contents.csv
実行: docker compose run --rm -T app python analyses/rules/context_file_contents.py
"""
import json
import re

import duckdb
import pandas as pd

C = {"ビルド・実行": r"(?i)\b(npm|pnpm|yarn|bun|make|cargo|uv|pip|go (run|build)|build|install)\b",
     "テスト": r"(?i)\btests?\b|\btesting\b|pytest|jest|vitest",
     "構成": r"(?i)\barchitecture\b|\bstructure\b|\bdirectory\b|\bmodules?\b|\bcomponents?\b|\blayout\b",
     "規約・書き方": r"(?i)\bconventions?\b|\bstyle\b|\bnaming\b|\blint|\bformat",
     "git の進め方": r"(?i)\bcommit|\bbranch|\bpull request|\bPR\b|\bpush\b",
     "セキュリティ": r"(?i)\bsecurity\b|\bsecrets?\b|\bcredentials?\b|\bapi[_ -]?keys?\b",
     "人に判断を残す": r"(?i)\b(ask|confirm with|check with) (the user|me|the human)\b|\bwithout (asking|explicit (approval|permission|consent)|(user|human) (approval|permission))\b"
                   r"|\bunless (explicitly |specifically )?(asked|requested|told|instructed)\b|\brequires? (explicit )?(user |human )?(approval|permission|confirmation)\b"
                   r"|\b(never|do not|don'?t) (git )?(push|commit|deploy|merge|publish|release)\b[^.\n]{0,40}\b(unless|without|until)\b"}
d = duckdb.sql("""select session_id, content from 'data/swe-chat/conversations.parquet'
                  where agent = 'Claude Code' and turn_type = 'attachment' and content like '%"nested_memory"%'""").df()
rows = []
for s, c in zip(d.session_id, d.content):
    try:
        a = json.loads(c)["attachment"]
        body = a["content"]["content"] if isinstance(a.get("content"), dict) else a.get("content")
        rows.append(dict(session_id=s, path=a.get("path"), body=str(body)))
    except Exception:
        continue
f = pd.DataFrame(rows)
f["name"] = f.path.fillna("").str.replace("\\", "/").str.extract(r"([^/]+)$")[0]
f = f.drop_duplicates(["path", "body"])
for k, p in C.items():
    f[k] = f.body.str.contains(p, regex=True)
t = pd.DataFrame({"全体": f[list(C)].mean() * 100, "CLAUDE.md": f[f.name == "CLAUDE.md"][list(C)].mean() * 100,
                  "AGENTS.md": f[f.name == "AGENTS.md"][list(C)].mean() * 100}).round(1)
t.loc["ファイル数"] = [len(f), (f.name == "CLAUDE.md").sum(), (f.name == "AGENTS.md").sum()]
t.to_csv("data/derived/context_file_contents.csv")
pd.set_option("display.width", 200)
print(f"読み込まれた定義ファイル {len(f)} 個(道と中身で重複を除く、{f.session_id.nunique()} セッション)。中身を含む割合(%)")
print(t.to_string())
hit = f[f["人に判断を残す"]]
print(f"\n人に判断を残す取り決めの例({len(hit)} 個):")
rx = re.compile(C["人に判断を残す"])
for b in hit.body.head(12):
    b = " ".join(b.split()); m = rx.search(b)
    print("  -", b[max(0, m.start() - 60): m.end() + 40])

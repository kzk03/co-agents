"""Claude Code とのやり取り(このプロジェクトのチャット)を、読める Markdown に書き出す。

ユーザーの発話と Claude の返答の文章だけを残す(ツールの入出力は「🔧 道具名」の 1 行にまとめる)。
実行(チャットの記録のフォルダを /chats に読み取り専用で見せる):
  docker compose run --rm -T -v /mnt/data1/kazuki-h/.claude/projects/-mnt-data1-kazuki-h-co-agents:/chats:ro \
      app python tools/export_chat.py
出力: docs/chat_logs/<最初の日付>_<セッション id 先頭 8 文字>.md(すでにあれば上書き。会話が続けば再実行で追記される)
"""
import json
from pathlib import Path

SRC = Path("/chats")
OUT = Path("docs/chat_logs")
OUT.mkdir(parents=True, exist_ok=True)


def texts(content):
    if isinstance(content, str):
        return [("text", content)]
    out = []
    for b in content or []:
        if not isinstance(b, dict):
            continue
        if b.get("type") == "text":
            out.append(("text", b.get("text", "")))
        elif b.get("type") == "tool_use":
            out.append(("tool", b.get("name", "")))
    return out


for f in sorted(SRC.glob("*.jsonl")):
    lines, first = [], None
    last_tools = []
    for raw in f.open(encoding="utf-8", errors="replace"):
        try:
            e = json.loads(raw)
        except Exception:
            continue
        if e.get("type") not in ("user", "assistant") or e.get("isSidechain"):
            continue
        msg = e.get("message") or {}
        ts = (e.get("timestamp") or "")[:16].replace("T", " ")
        first = first or ts[:10]
        parts = texts(msg.get("content"))
        if e["type"] == "user":
            body = "\n".join(t for k, t in parts if k == "text").strip()
            # 道具の結果・自動の通知・中断の定型は人の発話ではない
            if not body or body.startswith(("<system-reminder", "<task-notification", "[Request interrupted",
                                             "<command-", "<local-command")) or e.get("isMeta"):
                continue
            if last_tools:
                lines.append(f"<sub>🔧 {', '.join(sorted(set(last_tools)))}</sub>\n")
                last_tools = []
            lines.append(f"## 👤 ユーザー <sub>{ts}</sub>\n\n{body}\n")
        else:
            for k, t in parts:
                if k == "tool":
                    last_tools.append(t)
                elif t.strip():
                    if last_tools:
                        lines.append(f"<sub>🔧 {', '.join(sorted(set(last_tools)))}</sub>\n")
                        last_tools = []
                    lines.append(f"### 🤖 Claude <sub>{ts}</sub>\n\n{t.strip()}\n")
    if not lines:
        continue
    path = OUT / f"{first}_{f.stem[:8]}.md"
    path.write_text(f"# チャットの記録 {first}(セッション {f.stem})\n\n" + "\n".join(lines), encoding="utf-8")
    print("書き出し:", path, len(lines), "ブロック")

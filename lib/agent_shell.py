"""ほかのエージェント(Codex・OpenCode)のツール呼び出しから、シェルのコマンドを取り出して git commit・git push・gh pr create・gh pr merge を見つける
(WWW3、2026-12-07。lib/actions.py の分類をそのまま使う)。

ツール呼び出しの形(conversations.parquet の turn_type = 'tool_use'):
  Codex    exec_command  : tool_input_json の "cmd"(文字列か配列。command 列にも同じ文字列)
           shell_command : tool_input_json の "command"(command 列は空)
           shell / local_shell / container.exec : "command"(配列なら最後の要素 = bash -lc の本文)
           exec          : tool_input_json の "input" が JavaScript(tools.exec_command({cmd: "..."}) や、テンプレート文字列にシェルの本文)。
                           JS の文字列リテラル("…"・'…'・`…`)を全部取り出し、それぞれをシェルのコマンドとして分類する
                           (["git", "commit"] のように語が別のリテラルなら当たらない。「Do not commit」のような文は git が先頭に来ないので当たらない)。
           MCP の *create_pull_request → gh_pr_create、*merge_pull_request → gh_pr_merge
  OpenCode bash          : "command"(command 列にも同じ)
1 つの呼び出しに複数の行為があれば全部返す(lib/actions.classify_command は最も重いもの 1 つだけ返すので、
「git commit && git push」は git_push だけになる。ここでは区切りごとの行為の集合を使う)。
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from actions import SPLIT, classify_segment, skeleton  # noqa: E402

TARGET = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge")
SHELL_TOOLS = {"exec_command", "shell_command", "shell", "local_shell", "container.exec", "bash", "exec"}
JS_STR = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|`(?:[^`\\]|\\.)*`', re.S)


def _unescape(lit):
    body = lit[1:-1]
    if lit[0] == '"':
        try:
            return json.loads(lit)
        except Exception:
            pass
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), body)


def shell_commands(agent, tool_name, command, tool_input_json):
    """1 つのツール呼び出しから、シェルとして実行される文字列のリストを返す。"""
    if tool_name not in SHELL_TOOLS:
        return []
    try:
        d = json.loads(tool_input_json) if isinstance(tool_input_json, str) else {}
    except Exception:
        d = {}
    if tool_name == "exec":
        code = d.get("input") or d.get("code") or ""
        return [_unescape(m.group(0)) for m in JS_STR.finditer(code)] if isinstance(code, str) else []
    c = d.get("cmd") or d.get("command") or command or ""
    if isinstance(c, list):
        c = c[-1] if c and c[0] in ("bash", "sh", "zsh", "/bin/bash", "/bin/sh", "/bin/zsh") else " ".join(map(str, c))
    return [c] if isinstance(c, str) and c.strip() else []


def actions_of_command(cmd):
    """シェルのコマンド 1 つの、区切りごとの行為の集合(lib/actions.py の分類)。"""
    out = set()
    if not isinstance(cmd, str) or not cmd.strip():
        return out
    for seg in SPLIT.split(skeleton(cmd)):
        a = classify_segment(seg.split())
        if a:
            out.add(a)
    return out


def target_actions(agent, tool_name, command, tool_input_json):
    """1 つのツール呼び出しに含まれる TARGET の行為の集合と、当たったコマンド(確かめ用)。"""
    if isinstance(tool_name, str) and re.search(r"create_pull_request$", tool_name):
        return {"gh_pr_create"}, tool_name
    if isinstance(tool_name, str) and re.search(r"merge_pull_request$|enable_pr_auto_merge$", tool_name):
        return {"gh_pr_merge"}, tool_name
    acts, hit = set(), []
    for c in shell_commands(agent, tool_name, command, tool_input_json):
        a = actions_of_command(c) & set(TARGET)
        if a:
            acts |= a
            hit.append(c)
    return acts, "\n----\n".join(hit)


if __name__ == "__main__":
    t = [("Codex", "exec_command", None, json.dumps({"cmd": "git add a && git commit -m \"x\" && git push"}), {"git_commit", "git_push"}),
         ("Codex", "shell_command", None, json.dumps({"command": "git commit --gpg-sign -F - <<'EOF'\nmsg push\nEOF"}), {"git_commit"}),
         ("Codex", "exec", None, json.dumps({"input": 'const r = await tools.exec_command({cmd: "git push origin main"});\nconst m = "Do not commit";\nconst p = ["git", "commit"];'}), {"git_push"}),
         ("Codex", "exec", None, json.dumps({"input": "await sh(`cd x\ngit commit -F - <<'EOF'\n${msg}\nEOF`)"}), {"git_commit"}),
         ("OpenCode", "bash", "gh pr create --title x && gh pr merge 3 --squash", json.dumps({"command": "gh pr create --title x && gh pr merge 3 --squash"}), {"gh_pr_create", "gh_pr_merge"}),
         ("OpenCode", "read", None, json.dumps({"filePath": "git commit"}), set())]
    bad = [(x, target_actions(*x[:4])[0]) for x in t if target_actions(*x[:4])[0] != x[4]]
    for x, g in bad:
        print("FAIL", x, g)
    print(f"{len(t) - len(bad)}/{len(t)} ok")

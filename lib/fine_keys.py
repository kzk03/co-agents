"""行為の対象を細かく分ける部品(analyses/repeat/repeat_fine.py と Human.md の試作で共通に使う)。
file_key: ファイルの種類(テスト / エージェントの設定 / CI・git / 設定 / ドキュメント / ソース.拡張子)
cmd_key : コマンドの最初のプログラム名(cd・sudo・npx などの前置きは飛ばす)
"""
import os
import re

from actions import skeleton

WRAP = {"sudo", "env", "time", "nohup", "rtk", "timeout", "npx", "bunx", "uvx", "uv", "pnpx"}
SKIP = {"cd", "pushd", "popd", "source", ".", "export", "set", "echo"}  # 区切りごと飛ばす


def file_key(p):
    p = str(p or "").lower()
    b = os.path.basename(p)
    if re.search(r"(^|/)(tests?|__tests__|spec)(/|$)|(_test|\.test|\.spec|test_)", p):
        return "テスト"
    if "claude.md" in b or "/.claude/" in p or "agents.md" in b:
        return "エージェントの設定"
    if "/.github/" in p or b in (".gitignore", ".gitattributes"):
        return "CI・git"
    if re.search(r"\.(json|ya?ml|toml|ini|cfg|env|lock)$|(^|/)\.env|dockerfile|makefile", b):
        return "設定"
    if re.search(r"\.(md|mdx|txt|rst)$", b):
        return "ドキュメント"
    ext = os.path.splitext(b)[1]
    return "ソース" + ext if ext else "その他"


def cmd_key(c):
    for seg in re.split(r"&&|\|\||;|\|", skeleton(str(c or ""))):
        t = [x for x in seg.split() if not re.match(r"^\w+=", x)]
        if t and t[0] in SKIP:
            continue
        while t and (t[0] in WRAP or t[0].startswith("-")):
            t = t[1:]
        if t:
            return os.path.basename(t[0])
    return "(空)"

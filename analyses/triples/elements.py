"""triples の要素の取り出し(diff_elements.py・after_effect.py が共有)。定義は diff_elements.py の docstring。"""
import os
import re
import sys

sys.path.insert(0, "lib")
from actions import SPLIT, WRAPPERS, skeleton  # noqa: E402

SHAPE = {"head", "tail", "grep", "rg", "wc", "sort", "uniq", "jq", "cat", "echo", "less", "tee", "cut", "tr",
         "awk", "sed", "column", "printf", "true", "xargs", "nl"}
KEYWORDS = {"for", "do", "done", "while", "until", "if", "then", "else", "elif", "fi", "case", "esac", "break",
            "continue", "in", "function", "select", "{", "}", "!", "[[", "]]", "#"}
REDIR = re.compile(r"^\d?>&?\d?|^&>|^>|^<|^/dev/null$")
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_./@-]{2,}")
IMPORT_LINE = re.compile(r"^\s*(?:import|from|require|use|using|include|#include|extern crate)\b.*$", re.M)


def codelike(w, imported):
    """普通の英単語を落とす: 記号(_ . / @ -)・数字・途中の大文字(camelCase)を含むか、import 行に出た語だけ残す。"""
    return bool(re.search(r"[_./@\d-]", w) or re.search(r"[a-z][A-Z]", w) or w in imported)


def cmd_elements(cmd):
    out = set()
    if not isinstance(cmd, str):
        return out
    cmd = re.sub(r"\\\n", " ", cmd)                                    # 行の継続(バックスラッシュ + 改行)
    cmd = "\n".join(L for L in cmd.split("\n") if not L.lstrip().startswith("#"))   # コメント行
    for seg in SPLIT.split(skeleton(cmd)):
        t = [w for w in seg.split() if not REDIR.match(w)]
        while t and (re.match(r"^\w+=", t[0]) or t[0] in WRAPPERS or t[0] in KEYWORDS or re.fullmatch(r"[\d.]+[smhd]?", t[0])):
            t = t[1:]
        if not t or t[0] == "cd":
            continue
        # for/select の繰り返し変数(for i in ...)はプログラムではない(2026-12-13、S2 を読んで P:i が見つかった)
        if seg.split()[:1] and seg.split()[0] in ("for", "select"):
            continue
        prog = os.path.basename(t[0])
        if prog in SHAPE or prog == "Q" or prog.startswith("-") or prog.startswith("$"):
            continue
        out.add(f"P:{prog}")
        sub = None
        for w in t[1:]:
            if w.startswith("-"):
                f = w.split("=")[0]
                if not re.fullmatch(r"-\d+", f):
                    out.add(f"F:{prog} {f}")
            elif w == "Q" or re.fullmatch(r"[\d.:,]+", w) or len(w) < 2:
                continue
            elif sub is None and re.fullmatch(r"[a-z][a-z0-9:_-]*", w):
                sub = w
                out.add(f"S:{prog} {w}")
            else:
                out.add(f"T:{w.rstrip('/')}")
    return out


def edit_elements(path, new):
    out = set()
    if isinstance(new, str):
        txt = new[:20000]
        imported = set(IDENT.findall(" ".join(IMPORT_LINE.findall(txt))))
        out |= {f"I:{m.rstrip('.')}" for m in IDENT.findall(txt) if codelike(m.rstrip('.'), imported)}
    if isinstance(path, str) and path:
        out.add(f"D:{os.path.basename(path)}")
    return out



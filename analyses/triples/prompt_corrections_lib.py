"""prompt_corrections.py・interrupt_corrections.py が共有する要素と突き合わせの関数(定義は prompt_corrections.py の docstring)。"""
import re
import sys

sys.path.insert(0, "analyses/triples")
from elements import cmd_elements  # noqa: E402

GENERIC = {"sleep", "ls", "cat", "echo", "cd", "find", "ps", "seq", "which", "test", "true", "mkdir", "rm", "cp", "mv",
           "kill", "pgrep", "pkill", "open", "date", "touch", "chmod", "export", "source", "printf", "pwd", "env",
           "timeout", "bash", "sh", "zsh", "set", "read", "wait", "exit", "[", "eval", "time", "head", "tail", "grep",
           "lsof", "du", "df", "stat", "file", "diff", "tree", "realpath", "basename", "dirname", "perl", "awk", "sed"}
STOP = {"test", "tests", "run", "build", "file", "files", "main", "this", "that", "with", "from", "into", "only", "just", "should",
        "check", "make", "true", "false", "none", "data", "json", "yaml", "src", "lib", "bin", "tmp", "users", "home", "help",
        "list", "show", "push", "pull", "commit", "status", "update", "name", "path", "type", "code", "user", "config", "output",
        "format", "verbose", "quiet", "force", "all", "dir", "new", "old", "the", "and", "for", "not", "you", "can", "use"}


def els(cmd):
    return {x for x in cmd_elements(cmd) if not (x.startswith("P:") and x[2:] in GENERIC)}


def name(v):
    p = v[2:].split()
    return p[-1].lstrip("-").rstrip("/").split("/")[-1].lower() if p else ""


def word_in(w, txt):
    return re.search(r"(?<![\w.-])" + re.escape(w) + r"(?![\w-])", txt) is not None


def anchor(txt, R, A):
    txt = txt.lower()
    out = []
    for side, S in (("旧", R), ("新", A)):
        for v in S:
            n = name(v)
            parts = [n] if len(n) >= 3 else []
            parts += [p for p in re.split(r"[-_./=:@]+", n) if len(p) >= 4 and not p.isdigit() and p not in STOP]
            if any(word_in(p, txt) for p in parts):
                out.append(side + v)
    return out


def anchor_code(txt, R, A):
    """段 3(2026-12-14 夜に作り直し): 言葉の `...` の中身をコマンドとして要素に分け、差の要素と同じものを返す。
    人が「`dvc repro task_a` ではなく」のようにコマンドを書いて指す場面。前の段 3 は中身がコマンドにそのまま含まれるかを見ていたので、
    人が書いたコマンドとエージェントのコマンドが少しでも違うと当たらなかった(485 件で 0)。"""
    out = []
    for code in re.findall(r"`([^`\n]{2,200})`", str(txt)):
        E = cmd_elements(code)
        for side, S in (("旧", R), ("新", A)):
            out += [side + v for v in S if v in E and not (v.startswith("P:") and v[2:] in GENERIC)]
    return out


def name_parts(v):
    """段 2b(2026-12-14 夜): 要素の名前の切り方を広げる。パスのすべての部分・camelCase の切れ目・末尾の数字を除いた形・
    簡単な複数形。anchor_eval.py の 60 件(開発用)の取りこぼしから作り、別の 60 件(anchor_eval_test.py)で確かめる。"""
    p = v[2:].split()
    if not p:
        return set()
    raw = p[-1].lstrip("-").rstrip("/")
    out = set()
    for seg in re.split(r"[-_./=:@,~$]+", raw):
        for w in re.sub(r"([a-z])([A-Z])", r"\1 \2", seg).split():
            w = w.lower()
            for x in {w, w.rstrip("0123456789")}:
                if len(x) >= 4 and not x.isdigit() and x not in STOP:
                    out.add(x)
    n = name(v)
    if len(n) >= 3:
        out.add(n)
    return out


def anchor2(txt, R, A):
    """段 1・2 + 2b。言葉の語は簡単な複数形(末尾の s・es)も外して照合する。"""
    words = set(re.findall(r"[a-z0-9][a-z0-9_.-]*", str(txt).lower()))
    words |= {w[:-2] for w in words if w.endswith("es") and len(w) > 5} | {w[:-1] for w in words if w.endswith("s") and len(w) > 4}
    words |= {w.strip(".") for w in words}
    out = anchor(txt, R, A)
    have = set(out)
    for side, S in (("旧", R), ("新", A)):
        for v in S:
            if side + v not in have and name_parts(v) & words:
                out.append(side + v)
    return out

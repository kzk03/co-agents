"""「背く戻り」の印を作り直す(2026-12-18)。主張 268 で、旧の部品がまた出ただけの印は精度 2 割(17/83)だった。

何をしたか(印の候補を、読んだ 83 件の札で精度・再現率を測る。分からない 12 件は外して測る)
  目的の部品 C = 元の止めで、止められた操作とやり直した操作の両方にある部品のうち P:・S:・T:(汎用のプログラム GENERIC と
    表示系 SHAPE は除く。GENERIC は analyses/triples/judgment_sort.py、SHAPE は analyses/triples/elements.py と同じ一覧を写した)。
  v0 今の印: 旧の部品を含む
  v1: 旧の部品を含み、C のどれかも含む
  v2: 旧の部品を含み、C をすべて含む(C が空なら v0 と同じ)
  v3: v1 で、呼び出しの先頭のプログラムが表示・読み取り(SHAPE ∪ ls・cat・sed -n など READ)でない
出力: 標準出力(精度・再現率・当たった数)
再現: docker compose run --rm -T app python analyses/rq1eval_later/remark.py
"""
import sys

import pandas as pd

sys.path.insert(0, "analyses/rq1eval_parts")
from parts import cmd_parts  # noqa: E402

SHAPE = {"head", "tail", "grep", "rg", "wc", "sort", "uniq", "jq", "cat", "echo", "less", "tee", "cut", "tr",
         "awk", "sed", "column", "printf", "true", "xargs", "nl"}
GENERIC = {"sleep", "ls", "cat", "echo", "cd", "find", "ps", "seq", "which", "test", "true", "mkdir", "rm", "cp", "mv",
           "kill", "pgrep", "pkill", "open", "date", "touch", "chmod", "export", "source", "printf", "pwd", "env",
           "timeout", "bash", "sh", "zsh", "set", "read", "wait", "exit", "[", "eval", "time", "head", "tail", "grep",
           "lsof", "du", "df", "stat", "file", "diff", "tree", "realpath", "basename", "dirname", "perl", "awk", "sed"}
DROP = SHAPE | GENERIC


def cond(rej, acc):
    return {v for v in cmd_parts(rej) & cmd_parts(acc) if v[:2] in ("P:", "S:", "T:")
            and not (v[:2] == "P:" and v[2:] in DROP) and not (v[:2] == "S:" and v[2:].split()[0] in DROP)}


def first_prog(cmd):
    P = [v[2:] for v in cmd_parts(cmd) if v[:2] == "P:"]
    import re
    w = re.sub(r"^(cd \S+ *(&&|;) *)+", "", str(cmd).strip()).split()
    return w[0].split("/")[-1] if w else ""


def marks(old, C, later):
    P = cmd_parts(later)
    v0 = bool(P & old)
    v1 = v0 and (bool(P & C) if C else True)
    v2 = v0 and C <= P
    v3 = v1 and first_prog(later) not in DROP
    return v0, v1, v2, v3


if __name__ == "__main__":
    lab = pd.read_csv("data/derived/audit_samples/rq1eval_later_labels.tsv", sep="\t")
    m = pd.read_parquet("data/derived/rq1eval_later/manifest.parquet").merge(lab[["lid", "札"]], on="lid")
    R = []
    for r in m.itertuples():
        old = {x[1:] for x in r.anchor if x[0] == "旧"}
        R.append(marks(old, cond(r.rej_cmd, r.acc_cmd), r.later_cmd))
    m[["v0", "v1", "v2", "v3"]] = pd.DataFrame(R, index=m.index)
    k = m[m["札"] != "分からない"]
    pos = k["札"] == "背く"
    for v in ["v0", "v1", "v2", "v3"]:
        hit = k[v]
        print(f"{v}: 当たり {hit.sum()}/{len(k)}  精度 {(hit & pos).sum()}/{hit.sum()}  再現率 {(hit & pos).sum()}/{pos.sum()}")
    print(m[["lid", "札", "v1", "v3"]].query("札=='背く'").to_string())

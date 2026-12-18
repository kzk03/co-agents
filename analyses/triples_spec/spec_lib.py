"""突き合わせに「語の特定性」を足す関数と、評価標本(参照つき)を読む関数(2026-12-14 夜、A)。"""
import ast
import re
import sys

import pandas as pd

sys.path.insert(0, "analyses/triples")
from prompt_corrections_lib import GENERIC, STOP, anchor_code, name, name_parts  # noqa: E402,F401

DF = pd.read_parquet("data/derived/prompt_word_df.parquet").set_index("word")


def words(t):
    w = set(re.findall(r"[a-z0-9][a-z0-9_.-]*", str(t).lower()))
    w |= {x[:-2] for x in w if x.endswith("es") and len(x) > 5} | {x[:-1] for x in w if x.endswith("s") and len(x) > 4}
    w |= {x.strip(".") for x in w}
    return w


def matched(txt, v):
    """要素 v が言葉に当たるとき、当たった語の集合(anchor2 と同じ当たり方)。当たらなければ空。"""
    W = words(txt)
    low = str(txt).lower()
    n = name(v)
    parts = ([n] if len(n) >= 3 else []) + [p for p in re.split(r"[-_./=:@]+", n) if len(p) >= 4 and not p.isdigit() and p not in STOP]
    hit = {p for p in parts if re.search(r"(?<![\w.-])" + re.escape(p) + r"(?![\w-])", low)}
    hit |= name_parts(v) & W
    return hit


def spec(ws, col="df_user"):
    """当たった語のうち最も特定的な語の出やすさ(人の発話で無ければ 0)。"""
    return min((float(DF[col].get(w, 0.0)) for w in ws), default=1.0)


def anchor_spec(txt, R, A, tau, col="df_user"):
    """anchor2 + anchor_code のうち、当たった語の出やすさが tau 未満のものだけ残す。コード片で当たったものは常に残す。"""
    out = set()
    for v in set(R) | set(A):
        ws = matched(txt, v)
        if ws and spec(ws, col) < tau:
            out.add(v)
    out |= {a[1:] for a in anchor_code(txt, R, A)}
    return out


def load_ref(path, var):
    src = open(path).read()
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == var:
            return ast.literal_eval(node.value)
    raise KeyError(var)


def samples():
    """3 つの参照つき標本: 却下・開発 60、却下・確かめ 60、中断 40。"""
    s = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
    dev = s.sample(60, random_state=0).reset_index(drop=True)
    test = s.drop(s.sample(60, random_state=0).index).sample(60, random_state=1).reset_index(drop=True)
    x = pd.read_parquet("data/derived/interrupt_corrections.parquet")
    x = x[x.has_C & ((x.R.map(len) + x.A.map(len)) > 0)]
    it = x.sample(40, random_state=2).reset_index(drop=True)
    return {"rej_dev": (dev, load_ref("analyses/triples/anchor_eval.py", "REF")),
            "rej_test": (test, load_ref("analyses/triples/anchor_eval_test.py", "REF_TEST")),
            "int_dev": (it, load_ref("analyses/triples/anchor_eval_interrupt.py", "REF_INT"))}


def own_words(repo_id, user_id):
    """リポジトリ名・持ち主・利用者名の部分(4 字以上)。人がプロジェクトの名前を言っても、それは判断の対象ではない。"""
    w = set()
    for v in [repo_id, user_id]:
        for p in re.split(r"[-_./:]+", str(v).lower()):
            if len(p) >= 4:
                w.add(p)
    return w


def anchor_own(txt, R, A, repo_id, user_id):
    """段 1・2 + コード片の突き合わせ(主張 193 の「突き合わせ」)から、当たった語がすべて作品・人の名前である要素を外す。
    2026-12-14 深夜に中断の空振り(marin・sandcastle)を読んで作り、ここで凍結(anchor_eval_interrupt3.py の標本を読む前)。"""
    sys.path.insert(0, "analyses/triples")
    from prompt_corrections_lib import anchor
    O = own_words(repo_id, user_id)
    an = {v[1:] for v in anchor(str(txt), set(R), set(A))}
    return {v for v in an if matched(txt, v) - O} | {v[1:] for v in anchor_code(txt, R, A)}


# 段 4(2026-12-14 深夜): 種類の語 → 要素の種類。人が名前でなく種類で指す場面(「try one more document」→ docs/...md、
# 「the CI failed」→ checks、「コミットして」→ git commit)。語は英・日・中・韓。要素の判定は名前の形だけで行う。
CAT = {
    "doc": (r"documents?|docs?|documentation|readme|markdown|ドキュメント|文書|文档|문서",
            lambda v: v.startswith("T:") and re.search(r"\.(md|mdx|rst|txt)$|(^|/)docs?(/|$)", v[2:].lower())),
    "config": (r"configs?|configuration|settings|設定|配置|설정",
               lambda v: v.startswith("T:") and re.search(r"\.(ya?ml|json|toml|ini|cfg|conf)$|(^|/)\.env|config|settings", v[2:].lower())),
    "image": (r"images?|screenshots?|pictures?|icons?|画像|スクショ|图片|截图|이미지",
              lambda v: v.startswith("T:") and re.search(r"\.(png|jpe?g|gif|svg|webp|ico)$", v[2:].lower())),
    "ci": (r"ci|workflows?|github actions|pipelines?|checks",
           lambda v: v in ("S:gh run", "T:checks") or (v.startswith("T:") and ".github/workflows" in v)),
    "test": (r"tests?|testing|specs?|テスト|测试|테스트",
             lambda v: (v.startswith("T:") and re.search(r"(^|[/_.-])(tests?|specs?)([/_.-]|$)", v[2:].lower()))
             or (v.startswith("S:") and v.split()[-1] == "test") or v in ("P:pytest", "T:pytest")),
    "commit": (r"コミット|提交|커밋", lambda v: v == "S:git commit"),
    "push": (r"プッシュ|推送|푸시", lambda v: v == "S:git push"),
    "branch": (r"branch(es)?|ブランチ|分支|브랜치", lambda v: v in ("F:git -b", "S:git branch", "S:git switch", "S:git checkout")),
    "pr": (r"prs?|pull requests?|プルリク|拉取请求", lambda v: v == "S:gh pr"),
    "log": (r"logs?|ログ|日志|로그", lambda v: v.endswith(" logs") or v == "T:logs" or v.startswith("F:") and "--log" in v),
    "venv": (r"venv|virtualenv|virtual environment|仮想環境|虚拟环境", lambda v: ".venv" in v or v == "S:uv venv"),
}


def anchor4(txt, R, A):
    """段 4 だけで当たる要素(段 1〜3 と合わせて使う)。語は英字なら単語の境界、CJK なら部分一致。"""
    t = str(txt).lower()
    out = set()
    for pat, ok in CAT.values():
        if re.search(r"(?<![a-z0-9_-])(" + pat + r")(?![a-z0-9_-])", t):
            out |= {v for v in set(R) | set(A) if ok(v)}
    return out

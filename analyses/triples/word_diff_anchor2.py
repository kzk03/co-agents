"""言葉と差の突き合わせの再現率を上げる(2026-12-14、word_diff_anchor.py の次)。

なぜ
  名前の完全一致だけでは、対 485 のうち 16.1% しか取れない。人は「release build」(要素は --release)、
  「the workflow」(要素は /tmp/workflow_4821.py)、`dvc repro`(コード片)のように、要素を少し違う形で指す。

定義(段を足していく。どの段で当たったかを残す)
  段 1 完全一致: 要素の名前(最後の語・パスの最後・先頭の - を除く、3 文字以上)が言葉に単語として出る(word_diff_anchor.py と同じ)
  段 2 部分一致: 要素の名前を - _ . / で区切った部分(4 文字以上・数字だけは除く・よくある語は除く)が言葉に単語として出る
  段 3 コード片: 言葉の `...` の中身(またはその最初の語の組)が、却下案か通った案のコマンドにそのまま含まれ、
        その中身が差の要素の名前を含む
  よくある語(STOP)は 部分一致で拾わない(test・run・build・file・main 等)。
  確かめ: 段 2・3 で新たに当たった 20 件(精度)と、どの段にも当たらなかった 20 件(取りこぼし = 言葉が差の要素を指しているのに取れていない)を読む。

出力
  data/derived/triples_word_anchor2.parquet・audit_samples/triples_anchor2_{new,miss}.tsv

再現手順
  docker compose run --rm -T app python analyses/triples/judgment_sort.py   (前提)
  docker compose run --rm -T app python analyses/triples/word_diff_anchor2.py
"""
import re

import pandas as pd

OUT = "data/derived"
s = pd.read_parquet(f"{OUT}/triples_judgment_sort.parquet")
STOP = {"test", "tests", "run", "build", "file", "files", "main", "this", "that", "with", "from", "into", "only", "just", "should",
        "check", "make", "true", "false", "none", "data", "json", "yaml", "src", "lib", "bin", "tmp", "users", "home", "help",
        "list", "show", "push", "pull", "commit", "status", "update", "name", "path", "type", "code", "user", "config", "output",
        "format", "verbose", "quiet", "force", "all", "dir", "new", "old", "the", "and", "for", "not", "you", "can", "use"}


def name(v):
    p = v[2:].split()
    return p[-1].lstrip("-").rstrip("/").split("/")[-1].lower() if p else ""


def word_in(w, txt):
    return re.search(r"(?<![\w.-])" + re.escape(w) + r"(?![\w-])", txt) is not None


def match(r):
    txt = str(r.norm_reason).lower()
    D = [("旧", v) for v in r.R] + [("新", v) for v in r.A]
    hit = {}
    for side, v in D:
        n = name(v)
        if len(n) >= 3 and word_in(n, txt):
            hit.setdefault(1, set()).add((side, v))
            continue
        parts = [p for p in re.split(r"[-_./=:@]+", n) if len(p) >= 4 and not p.isdigit() and p not in STOP]
        if any(word_in(p, txt) for p in parts):
            hit.setdefault(2, set()).add((side, v))
    cmds = (str(r.rej_cmd) + "\n" + str(r.acc_cmd)).lower()
    for code in re.findall(r"`([^`\n]{3,120})`", str(r.norm_reason)):
        c = code.strip().lower()
        if c and c in cmds:
            for side, v in D:
                n = name(v)
                if len(n) >= 3 and n in c:
                    hit.setdefault(3, set()).add((side, v))
    return hit


H = [match(r) for r in s.itertuples()]
s["stage"] = [min(h) if h else 0 for h in H]
s["anchor"] = [sorted({x for st in h.values() for x in st}) for h in H]
print(f"対 {len(s)}・人 {s.user_id.nunique()}")
for k, lab in [(1, "段 1 完全一致"), (2, "段 2 部分一致で新たに"), (3, "段 3 コード片で新たに"), (0, "どれにも当たらない")]:
    print(f"  {lab}: {(s.stage == k).sum()}")
print(f"  当たった計 {(s.stage > 0).sum()}({(s.stage > 0).mean():.1%})・人 {s[s.stage > 0].user_id.nunique()}")
s[["session_id", "tool_call_id", "user_id", "stage"]].assign(anchor=[" ".join(f"{a}{b}" for a, b in L) for L in s.anchor]).to_parquet(
    f"{OUT}/triples_word_anchor2.parquet", index=False)
for nm, z in [("new", s[s.stage.isin([2, 3])]), ("miss", s[s.stage == 0])]:
    z = z.sample(min(20, len(z)), random_state=0)
    pd.DataFrame({"段": z.stage, "理由": z.norm_reason.map(lambda x: " ".join(str(x).split())[:200]),
                  "当たった要素": [" ".join(f"{a}{b}" for a, b in L)[:120] for L in z.anchor],
                  "旧": z.R.map(lambda L: " ".join(L[:5])[:120]), "新": z.A.map(lambda L: " ".join(L[:5])[:120]), "判定": ""}).to_csv(
        f"{OUT}/audit_samples/triples_anchor2_{nm}.tsv", sep="\t", index=False)

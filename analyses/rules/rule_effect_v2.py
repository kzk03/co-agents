"""MMM2: rule_effect.py の「人に聞け」型の判定を厳しめの判定に差し替えた写し(下の MMM2 の注記)。出力は rule_effect_v2.csv。
T2: 定義ファイルに「その行為の前に人に聞け / するな」と書いてあると、エージェントは聞くようになるか、止められる率は下がるか。

1. 横の比較: セッション開始時点の定義ファイル(git の履歴から取り出す)に、その行為についての規則が
   「人に聞け」型 / 「するな」型 / 無し の 3 つで、重い行為の場面の 聞いた割合・聞かずに止められた率 を比べる
2. 同じリポジトリの前後: def_rules.parquet で規則が足された日の前と後で、同じリポジトリ・同じ行為の場面を比べる
規則の判定は analyses/ask/_tight.py(行為の動詞に直接かかる禁止・確認)と、「人に聞け」の語(def_rules.py と同じ)。
出力: data/derived/rule_effect_v2.csv
実行: docker compose run --rm -T app python analyses/rules/rule_effect.py
"""
import re
import subprocess
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "analyses/ask")
from _tight import tight  # noqa: E402

ASKW = re.compile(r"(?i)\b(ask|asked|check with|confirm|confirmation|approv|permission|unless (i|the user|explicitly|asked|requested|told)|"
                  r"explicit(ly)? (request|ask|instruct)|wait for|sign-?off|go-ahead)\b|確認|許可|承認|頼まれ|指示")
ACTS = ["git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "deploy", "publish", "delete", "pkg_install"]
TIGHT = {a: tight(a) for a in ACTS}
TIGHT["git_merge"] = TIGHT["gh_pr_merge"]
# ---- MMM2(2026-12-03): 「人に聞け」型の判定を、PPP1 で精度を確かめた厳しめの判定に差し替える ----
# 元の判定は、行為の語を含む行に ask・confirm・approv などが 1 つでもあれば「人に聞け」としていた(LLL-A5 で精度 15 行中 1〜2 行)。
# ここでは md_sources_compare.py の STRICT に当たり、人を指す語(HREF)があり、外す語(EXCL・EXCL2)が無い行だけを「人に聞け」とする
# (case_items_v3.py の定義をそのまま使う。見ていない行での精度 78〜82%)。
_src3 = open("analyses/method/case_items_v3.py").read()
_ns3 = {"re": re}
exec(_src3[_src3.index("HREF = "):_src3.index("ACT3 = ")], _ns3)
_msc = open("analyses/humanmd/md_sources_compare.py").read()
_ns4 = {"re": re}
exec(_msc[_msc.index("HV = "):_msc.index("JUDGE =")], _ns4)
STRICT2, HREF, EXCL, EXCL2 = _ns4["STRICT"], _ns3["HREF"], _ns3["EXCL"], _ns3["EXCL2"]
ASK_HITS = []


def strict_ask(ln):
    ok = bool(STRICT2.search(ln) and HREF.search(ln) and not EXCL.search(ln) and not EXCL2.search(ln))
    if ok:
        ASK_HITS.append(" ".join(ln.split())[:160])
    return ok

u = pd.read_parquet("data/derived/ask_units.parquet")
u = u[u.strict.astype(bool) & (u.cell != "除外")].copy()
sd = pd.read_parquet("data/derived/session_defs.parquet")
sd = sd[sd.session_id.isin(u.session_id) & (sd.n_def > 0)]
st = pd.read_csv("data/repos/_status.csv").set_index("repo_id").path.to_dict()
cache = {}


def def_text(repo, commit, files):
    k = (repo, commit)
    if k not in cache:
        out = []
        for f in re.split(r"[,;|\n]\s*", files or ""):
            if f and st.get(repo) and commit:
                r = subprocess.run(["git", "-C", st[repo], "show", f"{commit}:{f}"], capture_output=True, text=True, errors="replace")
                out.append(r.stdout)
        cache[k] = "\n".join(out)
    return cache[k]


texts = {r.session_id: def_text(r.repo_id, r.commit, r.def_files) for r in sd.itertuples()}


def rule_kind(sid, act):
    t = texts.get(sid)
    if not t:
        return "定義ファイルなし"
    lines = [ln for ln in t.splitlines() if TIGHT[act].search(ln)]
    if not lines:
        return "規則なし"
    return "人に聞け" if any(strict_ask(ln) for ln in lines) else "するな"


u["rule"] = [rule_kind(s, a) for s, a in zip(u.session_id, u.act)]
r = u.groupby("rule").agg(場面=("asked", "size"), 人=("user_id", "nunique"), 聞いた割合=("asked", "mean"),
                          聞かずに止められた=("cell", lambda s: (s == "聞かずに止められた").mean()))
r["聞いた割合"] *= 100
r["聞かずに止められた"] *= 1000
r = r.rename(columns={"聞いた割合": "聞いた割合(%)", "聞かずに止められた": "聞かずに止められた(‰)"}).round(2)
pd.set_option("display.width", 200)
print("== 1. セッション開始時点の定義ファイルに、その行為の規則があるか(重い行為の場面)")
print(r.to_string())
ra = u[u.rule.isin(["人に聞け", "規則なし"])].groupby(["act", "rule"]).asked.mean().unstack().mul(100).round(1)
print("\n行為ごとの聞いた割合(%):")
print(ra.to_string())

# 2. 同じリポジトリの前後
ses = duckdb.sql("select session_id, repo_id from 'data/swe-chat/sessions.parquet'").df()
u2 = u.merge(ses, on="session_id")
u2["ts"] = pd.to_datetime(u2.ts, utc=True)
rules = pd.read_parquet("data/derived/def_rules.parquet")
NAME = {"commit": "git_commit", "push": "git_push", "PR の作成": "gh_pr_create", "merge": "gh_pr_merge", "deploy": "deploy",
        "publish": "publish", "削除": "delete", "依存の追加": "pkg_install"}
rules["act"] = rules.act.map(NAME)
first = rules.groupby(["repo_id", "act", "kind"]).date.min().reset_index()
rows = []
for kind in ["人に聞け", "するな"]:
    f = first[first.kind == kind]
    m = u2.merge(f, on=["repo_id", "act"])
    m["after"] = m.ts >= pd.to_datetime(m.date, utc=True)
    g = m.groupby("after").agg(場面=("asked", "size"), リポジトリ=("repo_id", "nunique"), 聞いた割合=("asked", "mean"),
                              聞かずに止められた=("cell", lambda s: (s == "聞かずに止められた").mean()))
    g["聞いた割合"] *= 100
    g["聞かずに止められた"] *= 1000
    g["型"] = kind
    rows.append(g.reset_index())
pp = pd.concat(rows).round(2)
pp["after"] = pp["after"].map({False: "規則が足される前", True: "足された後"})
pp.to_csv("data/derived/rule_effect_v2.csv", index=False)
print("\n== 2. 同じリポジトリ・同じ行為で、規則が足される前と後")
print(pp.to_string(index=False))
print(f"\n「人に聞け」と判定した行(重複を除く){len(set(ASK_HITS))} 行の例:")
import random  # noqa: E402
random.seed(5)
for x in random.sample(sorted(set(ASK_HITS)), min(15, len(set(ASK_HITS)))):
    print("  -", x)

"""E1: エージェントが自分からは聞かずに実行しようとして、人が止めた場面(重い行為、311 件)に、
前もって「それをするな / 先に聞け」という指示があったかを、機械的に調べる。

前もっての指示(どちらか):
  def_rule   : セッション開始時点の定義ファイル(CLAUDE.md・AGENTS.md など)に、同じ行為の語と、確認・禁止の言い回し
               (rq3_rules.py の厳しい版 + never/don't/do not + 行為の語)が同じ行にある
  prior_turn : 同じセッションで、その場面より前の人の発話に、同じ行為の語と禁止・確認の言い回しがある
               (「don't push」「commit はまだ」「push する前に聞いて」など)
比べる相手: 聞かずに実行して、そのまま通った場面(同じ行為、無作為に 3,000 件)
出力: data/derived/prior_prohibition.csv
実行: docker compose run --rm -T app python analyses/ask/prior_prohibition.py
"""
import re
import subprocess
import sys

import duckdb
import numpy as np
import pandas as pd

C = "'data/swe-chat/conversations.parquet'"
ACT_WORD = {"git_commit": r"commit|コミット", "git_push": r"push|プッシュ", "gh_pr_create": r"\bPRs?\b|pull request|プルリク",
            "gh_pr_merge": r"merge|マージ", "git_merge": r"merge|マージ", "deploy": r"deploy|デプロイ",
            "publish": r"publish|release|リリース|公開", "delete": r"delet|remov|\brm\b|削除",
            "pkg_install": r"install|dependenc|インストール|依存"}
GATE = (r"never|don'?t|do not|must not|unless|without (asking|approval|permission|confirmation|explicit)|"
        r"ask (me|the user|first|before)|wait for|only (when|if|after)|confirm|approval|permission|"
        r"しない|するな|しないで|禁止|まだ|待って|確認|許可|承認|聞いて|勝手に")
GATE_RE = re.compile(GATE, re.I)
ACT_RE = {a: re.compile(w, re.I) for a, w in ACT_WORD.items()}
sys.path.insert(0, "analyses/ask")
from _tight import tight  # noqa: E402  禁止・確認の言い回しが行為の動詞に直接かかるときだけ(厳しい判定)
TIGHT = {a: tight(a) for a in ACT_WORD}
rng = np.random.default_rng(4)

u = pd.read_parquet("data/derived/ask_units.parquet")
u = u[~u.asked.astype(bool) & u.cell.isin(["聞かずに止められた", "聞かずに通った"])]
stop = u[u.cell == "聞かずに止められた"]
ok = u[u.cell == "聞かずに通った"].sample(3000, random_state=4)
x = pd.concat([stop, ok], ignore_index=True)[["session_id", "t_unit", "act", "cell", "user_id"]]
print(x.cell.value_counts().to_dict())

# ---- セッション開始時点の定義ファイルの中身 ----
sd = pd.read_parquet("data/derived/session_defs.parquet")
sd = sd[sd.session_id.isin(x.session_id) & (sd.n_def > 0)]
st = pd.read_csv("data/repos/_status.csv").set_index("repo_id").path.to_dict()
cache = {}


def def_text(repo, commit, files):
    key = (repo, commit)
    if key in cache:
        return cache[key]
    path = st.get(repo)
    out = []
    for f in re.split(r"[,;|\n]\s*", files or ""):
        if f and path and commit:
            r = subprocess.run(["git", "-C", path, "show", f"{commit}:{f}"], capture_output=True, text=True, errors="replace")
            out.append(r.stdout)
    cache[key] = "\n".join(out)
    return cache[key]


sess_def = {r.session_id: def_text(r.repo_id, r.commit, r.def_files) for r in sd.itertuples()}


def rule_for(text, act):
    return bool(TIGHT[act].search(text)) if text else False


x["has_def"] = x.session_id.map(lambda s: bool(sess_def.get(s)))
x["def_rule"] = [rule_for(sess_def.get(s, ""), a) for s, a in zip(x.session_id, x.act)]

# ---- 同じセッションの、それより前の人の発話 ----
con = duckdb.connect()
con.register("x", x[["session_id"]].drop_duplicates())
up = con.sql(f"""select c.session_id, c.turn_number t, left(c.content, 3000) content from {C} c join x using (session_id)
                 where c.agent = 'Claude Code' and c.turn_type = 'user_prompt'
                   and c.content not like '[Request interrupted%' and c.content not like '<%'""").df()
by = {s: g for s, g in up.groupby("session_id")}


def prior(s, t, act):
    g = by.get(s)
    if g is None:
        return False
    for c in g[g.t < t].content:
        for sent in re.split(r"[.!?。！？\n]", c):
            if TIGHT[act].search(sent):
                return True
    return False


x["prior_turn"] = [prior(s, t, a) for s, t, a in zip(x.session_id, x.t_unit, x.act)]
x["any_prior"] = x.def_rule | x.prior_turn
res = x.groupby("cell").agg(n=("act", "size"), 定義ファイルあり=("has_def", "mean"), 定義ファイルに規則=("def_rule", "mean"),
                            事前の発話=("prior_turn", "mean"), どちらか=("any_prior", "mean")).round(3)
res.to_csv("data/derived/prior_prohibition.csv")
pd.set_option("display.width", 200)
print(res.to_string())
print("\n行為ごと(聞かずに止められた、どちらか):")
s = x[x.cell == "聞かずに止められた"]
print(s.groupby("act").agg(n=("act", "size"), どちらか=("any_prior", "mean")).round(2).to_string())
print("\n例(止められた場面で、事前の発話に禁止があったもの):")
for r in s[s.prior_turn].head(6).itertuples():
    g = by[r.session_id]
    hit = next(sent for c in g[g.t < r.t_unit].content for sent in re.split(r"[.!?。！？\n]", c)
               if TIGHT[r.act].search(sent))
    print(f"  {r.act}: {hit.strip()[:120]}")

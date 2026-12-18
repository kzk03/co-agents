"""md のファイル全体は、よそのリポジトリの md とどれだけ似ているか(2026-12-15)。

なぜ
  12-9 の MTG での先生のコメント「md がどれだけプロジェクトに最適化されているか。配られているものをみんなが採用しているならそれでよいのでは」。
  md_template.py(12-9)は「正規化した行がまったく同じか」だけで数えたので、言い換え・少しの書き足しを使い回しとして拾えない。
  ここでは md 全体をベクトルにして、リポジトリごとに「いちばん似ている他のリポジトリ」との近さを出す。

何をしたか
  (1) 文書の作り方: md_template.py と同じく data/derived/def_additions.parquet(md に足された行)から fork を除き、
      同じ正規化(md_template.norm と同じ規則)をした行を、(repo_id, file, 行)で重複を畳んで、リポジトリごとに 1 つの文書にする
      (CLAUDE.md・AGENTS.md・.cursorrules などの種類はまとめる)。行が MIN_LINES 未満のリポジトリは別に数えて外す。
  (2) ベクトル: TF-IDF(語の 1〜2 語のつながり、sublinear_tf)。確かめに文字の 3〜5 文字(char_wb)でも出す。
  (3) リポジトリごとに、他のリポジトリとの余弦の最大値と、その相手を出す。持ち主(repo_id の / の前)が同じ相手は
      自分の md を写しただけのことがあるので、持ち主が違う相手に限った最大値も出す(主に使うのはこちら)。
  (4) 帯(0.9 以上・0.7〜0.9・0.5〜0.7・0.3〜0.5・0.3 未満)ごとのリポジトリ数と、スター別の分布。
  (4b) SCOPE=own では、インストールしたスキル・vendor の下のファイル(パスに skills/ か vendor/)を除き、プロジェクト自身の指示ファイルだけで同じことをする。
      2026-12-15 に SCOPE=all の近い対を読んだら、vercel-react-best-practices のようなスキル(1 本 1,656 行)が近さを作っていたため。
  (5) 値の意味を確かめるため、帯ごとに seed 0 で対を書き出し、両方の先頭の行を並べて読めるようにする
      (data/derived/audit_samples/md_file_similarity_pairs.txt)。

使ったデータ
  data/derived/def_additions.parquet、data/swe-chat/repositories.parquet(is_fork・スター)

出力
  data/derived/md_file_similarity_repo.csv   リポジトリごとの最大の近さ・相手・スター
  data/derived/md_file_similarity_summary.csv 帯ごと・スター別のまとめ
  data/derived/audit_samples/md_file_similarity_pairs.txt 読むための対

再現
  docker compose run --rm -T app python analyses/mdcontent/md_file_similarity.py(1 分ほど)
  docker compose run --rm -T -e SCOPE=own app python analyses/mdcontent/md_file_similarity.py(出力の名前に _own が付く)

限界
  def_additions は「足された行」なので、後で消された行も入る(今の md の中身そのものではない)。
  TF-IDF は語の重なりで、意味の近さではない。同じ道具(例: 同じフレームワーク)を使うだけで近くなりうる。
"""
import json
import os
import random
import re
import sys

import duckdb
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

OUT_DIR = os.environ.get("MDC_OUT", "data/derived")
# SCOPE=all: md の行すべて / own: インストールしたスキル・vendor の下のファイル(パスに skills/・vendor/ を含む)を除く
SCOPE = os.environ.get("SCOPE", "all")
SKILL_PATH = re.compile(r"(^|/)(skills|vendor)/", re.I)
SUF = "" if SCOPE == "all" else f"_{SCOPE}"
MIN_LINES = 5
BANDS = [0, 0.3, 0.5, 0.7, 0.9, 1.0001]
BAND_NAMES = ["0.3 未満", "0.3〜0.5", "0.5〜0.7", "0.7〜0.9", "0.9 以上"]
os.makedirs(f"{OUT_DIR}/audit_samples", exist_ok=True)

# md_template.py と同じ正規化
WS = re.compile(r"\s+")
MARK = re.compile(r"^\s*(?:#{1,6}\s+|[-*+]\s+|\d+[.)]\s+|>\s+)")
ALNUM = re.compile(r"[^\W_]", re.UNICODE)


def norm(t):
    if not isinstance(t, str):
        return None
    s = t.strip()
    if s.startswith("```"):
        return None
    s = MARK.sub("", s).strip()
    s = WS.sub(" ", s)
    if len(s) < 15 or not ALNUM.search(s):
        return None
    return s


con = duckdb.connect()
con.sql("set enable_progress_bar=false")
d = con.sql("""select repo_id, file, text, row_number() over () rn
               from 'data/derived/def_additions.parquet'""").df()
rp = con.sql("select repo_id, is_fork, repo_github_metadata m from 'data/swe-chat/repositories.parquet'").df()
rp["star"] = rp.m.map(lambda x: (json.loads(x) or {}).get("stargazers_count") if isinstance(x, str) else None)
forks = set(rp.loc[rp.is_fork.fillna(False), "repo_id"])
d = d[~d.repo_id.isin(forks)].copy()
d["skill"] = d.file.str.contains(SKILL_PATH)
sk = d[d.skill].groupby("repo_id").size()
print(f"スキル・vendor の下の行があるリポジトリ {sk.size}(行 {sk.sum():,})", flush=True)
if SCOPE == "own":
    d = d[~d.skill]
d["line"] = d.text.map(norm)
d = d[d.line.notna()].sort_values("rn").drop_duplicates(["repo_id", "file", "line"])
nl = d.groupby("repo_id").size()
keep = nl[nl >= MIN_LINES].index
print(f"リポジトリ {nl.size}(fork を除く)。行が {MIN_LINES} 未満で外す {nl.size - keep.size}・使う {keep.size}", flush=True)
docs = d[d.repo_id.isin(keep)].groupby("repo_id").line.apply(lambda s: "\n".join(s))
repos = docs.index.to_numpy()
owner = np.array([r.split("/")[0].lower() for r in repos])


def nearest(X):
    S = (X @ X.T).toarray()
    np.fill_diagonal(S, -1)
    best_any = S.argmax(1)
    S2 = S.copy()
    S2[owner[:, None] == owner[None, :]] = -1
    best_other = S2.argmax(1)
    return S, S[np.arange(len(S)), best_any], best_any, S2[np.arange(len(S)), best_other], best_other


vecs = {
    "word": TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, token_pattern=r"(?u)\b\w+\b", min_df=1),
    "char": TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=2),
}
out = pd.DataFrame({"repo_id": repos, "n_lines": nl.reindex(repos).to_numpy()})
star = rp.set_index("repo_id").star
out["star"] = star.reindex(repos).to_numpy()
for name, v in vecs.items():
    X = v.fit_transform(docs.to_numpy())
    S, mx, ia, mo, io = nearest(X)
    out[f"{name}_max_any"] = mx
    out[f"{name}_nn_any"] = repos[ia]
    out[f"{name}_max_other"] = mo
    out[f"{name}_nn_other"] = repos[io]
    if name == "word":
        S_word = S
out.to_csv(f"{OUT_DIR}/md_file_similarity_repo{SUF}.csv", index=False)

out["sb"] = pd.cut(out.star.fillna(0), [-1, 0, 9, 99, 999, 10 ** 9], labels=["0", "1-9", "10-99", "100-999", "1000+"])
rows = []
for col in ["word_max_other", "word_max_any", "char_max_other"]:
    b = pd.cut(out[col], BANDS, labels=BAND_NAMES, right=False)
    vc = b.value_counts().reindex(BAND_NAMES)
    rows.append({"区分": f"全体 {col}", "リポジトリ": len(out), "中央値": round(out[col].median(), 3),
                 **{k: int(vc[k]) for k in BAND_NAMES}})
    print(f"{col}: 中央値 {out[col].median():.3f}  " + "  ".join(f"{k} {vc[k]}" for k in BAND_NAMES), flush=True)
for sb, g in out.groupby("sb", observed=True):
    b = pd.cut(g.word_max_other, BANDS, labels=BAND_NAMES, right=False).value_counts().reindex(BAND_NAMES)
    rows.append({"区分": f"star {sb} word_max_other", "リポジトリ": len(g), "中央値": round(g.word_max_other.median(), 3),
                 **{k: int(b[k]) for k in BAND_NAMES}})
    print(f"  star {sb}: {len(g)} 本、中央値 {g.word_max_other.median():.3f}  " + "  ".join(f"{k} {b[k]}" for k in BAND_NAMES), flush=True)
pd.DataFrame(rows).to_csv(f"{OUT_DIR}/md_file_similarity_summary{SUF}.csv", index=False)

# (5) 帯ごとに読むための対(持ち主が違う、いちばん近い相手)
random.seed(0)
with open(f"{OUT_DIR}/audit_samples/md_file_similarity_pairs{SUF}.txt", "w") as f:
    out["band"] = pd.cut(out.word_max_other, BANDS, labels=BAND_NAMES, right=False)
    for bn in BAND_NAMES[::-1]:
        g = out[out.band == bn]
        idx = random.sample(list(g.index), min(4, len(g)))
        for i in idx:
            a, b_ = out.repo_id[i], out.word_nn_other[i]
            f.write(f"\n===== [{bn}] {a} ↔ {b_}  word {out.word_max_other[i]:.3f}  char {out.char_max_other[i]:.3f}\n")
            for r in (a, b_):
                f.write(f"--- {r}({nl[r]} 行)\n")
                f.write("\n".join(docs[r].split("\n")[:12]) + "\n")
print("書き出した", file=sys.stderr)

# (6) 近さ 0.3 以上の対を読んで付けた分類(SCOPE=own、2026-12-15、Claude が共通の行と片方だけの行を並べて読んだ)。
#     same = 同じプロジェクトの写し(持ち主の名前だけ違う・移管・写し)、tool = 道具が md に書き込む決まった文面を共有
LAB = {
    "same": ["KuzniAI/inception-engine", "dpiatkowski/inception-engine", "agentrhq/authsome", "manojbajaj95/authsome",
             "entireio/entire-graph", "suhaanthayyil/entire-sem", "entireio/entire-sem",
             "PanthroCorp-Limited/openclaw-skills", "panthrocorp/openclaw-skills",
             "sommelier-arena/sommelier-arena", "francoiducat/sommelier-arena",
             "marcus-sa/osabio", "osabiohq/osabio", "marcus-sa/brain",
             "serg-alexv/rhea-project", "timelabs-npo/rhea-project", "EduAI-Lab/AI-Tutor", "Whiteknight07/AiTutor",
             "athenian-programming/kotlin-lambdas", "pambrose/kotlin-lambdas",
             "scholar-zishan/-prompts.chat_prompt-library-for-AI", "anandgeorgejohny/AI-prompting-on-your-finger-tips",
             "le-dawg/AIRstack-Promptbar", "sunmh207/entire-dashboard", "xuxinlin123/entire"],
    "tool": ["AndreaPT1/mkdownEditor", "ProjectAI00/imi-agent",            # imi の指示
             "balkhaev/yep", "photon-hq/spectrum-ts",                       # Ultracite(Biome)
             "tslateman/shipyard", "Safecast/bGeigieZen", "tslateman/reck",  # GitNexus
             "Syati/agent-stack", "lgulliver/farspace", "PackmindHub/context-evaluator"],  # RTK
}
if SCOPE == "own":
    lab = {r: k for k, v in LAB.items() for r in v}
    hi = out[out.word_max_other >= 0.3]
    assert set(hi.repo_id) == set(lab), set(hi.repo_id) ^ set(lab)
    out["読んだ分類"] = out.repo_id.map(lab).fillna("")
    # 持ち主の違うよそのリポジトリと共有している行の割合。同じプロジェクトの写しどうしは比べる相手から外す
    # (写しの組は「same」の中で名前の近い組。ここでは same に入ったリポジトリを相手としても、自分としても除く)
    dd = d[d.repo_id.isin(keep) & ~d.repo_id.isin(LAB["same"])][["repo_id", "line"]].drop_duplicates()
    dd["owner"] = dd.repo_id.str.split("/").str[0].str.lower()
    n_owner = dd.groupby("line").owner.nunique()
    dd["shared"] = dd.line.map(n_owner) >= 2
    fr = dd.groupby("repo_id").shared.mean().rename("共有の行の割合")
    out = out.join(fr, on="repo_id")
    g = out[out.共有の行の割合.notna()]
    print(f"(6) 同じプロジェクトの写し {len(LAB['same'])} 本を除く {len(g)} 本: 共有の行の割合 中央値 {g.共有の行の割合.median() * 100:.1f}%", flush=True)
    for t in [0.1, 0.2, 0.5]:
        print(f"    {t * 100:.0f}% 以上の行をよそと共有: {(g.共有の行の割合 >= t).sum()} 本({(g.共有の行の割合 >= t).mean() * 100:.1f}%)", flush=True)
    print(f"    共有 0 行: {(g.共有の行の割合 == 0).sum()} 本", flush=True)
    for sb, gg in g.groupby("sb", observed=True):
        print(f"    star {sb}: {len(gg)} 本、中央値 {gg.共有の行の割合.median() * 100:.1f}%・20% 以上 {(gg.共有の行の割合 >= 0.2).mean() * 100:.0f}%", flush=True)
    out.drop(columns=["band"]).to_csv(f"{OUT_DIR}/md_file_similarity_repo{SUF}.csv", index=False)
    # 共有が 20% 以上のリポジトリの、よそと共有している行の例(何が配られているのかを読む)
    with open(f"{OUT_DIR}/audit_samples/md_shared_lines{SUF}.txt", "w") as f:
        for r in g[g.共有の行の割合 >= 0.2].sort_values("共有の行の割合", ascending=False).repo_id:
            x = dd[(dd.repo_id == r) & dd.shared].line.head(6)
            f.write(f"\n== {r} 共有 {fr[r] * 100:.0f}%\n" + "\n".join("   " + s[:140] for s in x) + "\n")
    # (7) 埋め込み(md_embed_gpu.py)に渡す行。写しを除いた own の行、(repo_id, line) で重複なし
    dd[["repo_id", "owner", "line"]].to_parquet(f"{OUT_DIR}/md_lines{SUF}.parquet", index=False)
    print(f"(7) 埋め込み用の行 {len(dd):,}・違う文字列 {dd.line.nunique():,}", flush=True)

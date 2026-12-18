"""T2-2・T2-2b 取れた判断の名前は、止めた時点のリポジトリの md 以外の置き場所に出るか(2026-12-15、トラック 2)。

背景: RQ3 は定義ファイル 7 種(md)だけを見た。意図の負債(目的・根拠・制約がどこにも明示されていない)を言うには、
  README・文書・設定ファイル・スキル等も見る必要がある。名前が出なければ「書かれていない」の強い根拠になり、出れば読む候補になる。
何をしたか:
  判断 = triples_judgments_all 729 対(pairs.py で tool_call_id を付ける)。止めた時点の commit = storyB_t2_defs_at_stop。
  指した名前 = an の要素の名前(judgment_map.py の ename、3 文字以上)。
  比べる相手 = 同じ対の差の要素で人が指さなかったもの(主張 228 と同じ形:旧 = rej_cmd にだけ、新 = acc_cmd にだけある要素。
    prompt_corrections_lib.els でありふれた道具を除く)。名前は同じ ename。指した名前と同じ名前は除く。
  置き場所(fetch_files.py の cat): md / skill(SKILL.md・.claude/commands・.claude/agents)/ readme / doc / config。
  出る = その置き場所のどれかのファイルの本文に、名前が語として出る(前後が英数字・_・- でない、小文字で)。
  判断ごとの値 = 指した名前のどれかが出るか(主張 195 と同じ「どれか」)。基準は「指さなかった名前のどれかが出るか」と、
    名前 1 つあたりの割合(主張 220 と同じ、指した − 指さなかった)。
  置き場所の段:md に出る → skill にだけ → readme・doc にだけ → config にだけ → どこにも出ない。
  区間は人単位 bootstrap 2,000・seed 0。commit が無い・clone が無い判断は除く。読めなかった blob(missing・too_big)の割合も出す。
データ: data/derived/storyB_t2_tree_files・storyB_t2_blobs・storyB_t2_defs_at_stop・triples_judgments_all ほか pairs.py の表
出力: data/derived/storyB_t2_elsewhere.parquet(1 判断 1 行、置き場所ごとの出る/出ない・当たったファイル)・標準出力
再現: fetch_files.py の後に docker compose run --rm -T app python analyses/storyB_t2_elsewhere/count.py
"""
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
sys.path.insert(0, "analyses/storyB_t2_md_at_start")
from prompt_corrections_lib import els  # noqa: E402
from pairs import load_pairs  # noqa: E402

OUT = "data/derived"
CATS = ["md", "skill", "readme", "doc", "config"]


def ename(x):
    v = x[1:] if x[0] in "旧新" else x
    body = v[2:].split()
    if not body:
        return None
    n = body[-1].strip()
    return n if len(n.strip("-")) >= 3 else None


P = load_pairs()
S = pd.read_parquet(f"{OUT}/storyB_t2_defs_at_stop.parquet")[["session_id", "tool_call_id", "commit", "cloned"]]
n0 = len(P)
P = P.merge(S, on=["session_id", "tool_call_id"], how="left")
assert len(P) == n0
T = pd.read_parquet(f"{OUT}/storyB_t2_tree_files.parquet")
B = pd.read_parquet(f"{OUT}/storyB_t2_blobs.parquet").drop_duplicates(["repo_id", "sha"])
txt = {(r.repo_id, r.sha): r.text.lower() for r in B.itertuples() if r.state == "ok"}
stt = B.set_index(["repo_id", "sha"]).state
T["state"] = [stt.get((a, b), "unread") for a, b in zip(T.repo_id, T.sha)]
print("ファイル(止めた時点の commit・置き場所ごと)と読めた割合:")
print(T.groupby("cat").state.value_counts(normalize=True).unstack().round(3).assign(n=T.groupby("cat").size()).to_string())
FILES = {k: g for k, g in T.groupby(["repo_id", "commit", "cat"])}


def word(n):
    return re.compile(r"(?<![\w-])" + re.escape(n.lower()) + r"(?![\w-])")


def where(repo, commit, cat, names):
    """名前ごとに、出たファイルのパスの一覧"""
    g = FILES.get((repo, commit, cat))
    out = {n: [] for n in names}
    if g is None:
        return out
    pats = {n: word(n) for n in names}
    for r in g.itertuples():
        t = txt.get((repo, r.sha))
        if not t:
            continue
        for n, p in pats.items():
            if p.search(t):
                out[n].append(r.path)
    return out


rows = []
for r in P.itertuples():
    if not r.cloned or pd.isna(r.commit):
        continue
    pointed = set(r.an)
    named = {ename(x) for x in pointed} - {None}
    R = {"旧" + v for v in els(r.rej_cmd)} if r.rej_cmd not in (None, "None", "nan") else set()
    A = {"新" + v for v in els(r.acc_cmd)} if isinstance(r.acc_cmd, str) and r.acc_cmd not in ("None", "nan", "") else set()
    diff = {x for x in R if "新" + x[1:] not in A} | {x for x in A if "旧" + x[1:] not in R}
    other = {ename(x) for x in diff if x not in pointed} - {None} - named
    if not named:
        continue
    d = dict(pid=r.pid, source=r.source, user_id=r.user_id, repo_id=r.repo_id, session_id=r.session_id, tool_call_id=r.tool_call_id,
             commit=r.commit, names=" ".join(sorted(named)), others=" ".join(sorted(other)), n_other=len(other))
    for c in CATS:
        w = where(r.repo_id, r.commit, c, named)
        d[f"{c}_hit"] = any(w.values())
        d[f"{c}_share"] = np.mean([bool(v) for v in w.values()])
        d[f"{c}_files"] = " ".join(sorted({p for v in w.values() for p in v}))[:2000]
        d[f"{c}_has"] = (r.repo_id, r.commit, c) in FILES
        if other:
            wo = where(r.repo_id, r.commit, c, other)
            d[f"{c}_ohit"] = any(wo.values())
            d[f"{c}_oshare"] = np.mean([bool(v) for v in wo.values()])
    rows.append(d)
E = pd.DataFrame(rows)
E["nonmd_hit"] = E[[f"{c}_hit" for c in CATS[1:]]].any(axis=1)
E["any_hit"] = E.md_hit | E.nonmd_hit
lvl = np.select([E.md_hit, E.skill_hit, E.readme_hit | E.doc_hit, E.config_hit],
                ["md に出る", "skill にだけ", "README・文書にだけ", "設定にだけ"], "どこにも出ない")
E["level"] = lvl
rng = np.random.default_rng(0)


def ci(df, col, B=2000):
    df = df[df[col].notna()]
    us = df.user_id.unique()
    G = {u: df.loc[df.user_id == u, col].values.astype(float) for u in us}
    v = [np.concatenate([G[u] for u in rng.choice(us, len(us))]).mean() for _ in range(B)]
    return f"{df[col].astype(float).mean()*100:.1f}% [{np.percentile(v, 2.5)*100:.1f}, {np.percentile(v, 97.5)*100:.1f}]"


def ci_diff(df, a, b, B=2000):
    df = df[df[a].notna() & df[b].notna()]
    us = df.user_id.unique()
    G = {u: (df.loc[df.user_id == u, a].values.astype(float), df.loc[df.user_id == u, b].values.astype(float)) for u in us}
    v = []
    for _ in range(B):
        s = rng.choice(us, len(us))
        v.append(np.concatenate([G[u][0] for u in s]).mean() - np.concatenate([G[u][1] for u in s]).mean())
    return f"{(df[a].astype(float).mean() - df[b].astype(float).mean())*100:+.1f}pt [{np.percentile(v, 2.5)*100:+.1f}, {np.percentile(v, 97.5)*100:+.1f}](n={len(df)})"


print(f"\n判断 {len(E)}(人 {E.user_id.nunique()}・repo {E.repo_id.nunique()})、指さなかった名前がある {(E.n_other > 0).sum()}")
print("\n置き場所ごと:そのファイルがある判断の割合・指した名前のどれかが出る・指さなかった名前のどれかが出る・名前 1 つあたりの差(指した − 指さなかった)")
for c in CATS:
    print(f"  {c:6s}: ファイルあり {E[f'{c}_has'].mean()*100:.1f}%・指した {ci(E, f'{c}_hit')}・指さなかった {ci(E, f'{c}_ohit')}・"
          f"1 つあたりの差 {ci_diff(E, f'{c}_share', f'{c}_oshare')}")
print(f"  md 以外のどれか: 指した {ci(E, 'nonmd_hit')}・どこか {ci(E, 'any_hit')}")
print("\n置き場所の段(上の段を優先):")
vc = E.level.value_counts()
for k in ["md に出る", "skill にだけ", "README・文書にだけ", "設定にだけ", "どこにも出ない"]:
    E["_x"] = E.level == k
    print(f"  {k}: {vc.get(k, 0)}  {ci(E, '_x')}")
print("\n出どころ別(md 以外のどれか):")
for s, g in E.groupby("source"):
    print(f"  {s}: n={len(g)}・md {g.md_hit.mean()*100:.1f}%・md 以外 {g.nonmd_hit.mean()*100:.1f}%・どこにも {(~g.any_hit).mean()*100:.1f}%")
E.drop(columns=["_x"]).to_parquet(f"{OUT}/storyB_t2_elsewhere.parquet", index=False)
print(f"\n{OUT}/storyB_t2_elsewhere.parquet")

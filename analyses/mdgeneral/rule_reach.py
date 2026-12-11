"""2026-12-10: 規則が効かないのは「読まれていない」からか、「読まれても縛らない」からか。

なぜ
  主張 100・101 で「その対象の規則が md にあっても、実行前に人に聞く割合は変わらない」と分かった。
  だが最大の交絡は **規則がエージェントの文脈に入っていたとは限らない**こと。
  def_additions は「リポジトリの md に足された行」であって、エージェントが読んだ保証はない。
  Claude Code ではリポジトリ**ルート直下**の CLAUDE.md / AGENTS.md は自動で文脈に入るが、
  **入れ子**(`infra/.../AGENTS.md` など)はエージェントがそのフォルダを触ったときしか読まれない。
  そこで規則の置き場所で切り分ける:
    ルート直下に規則あり → 文脈に入っていた見込みが高い
    入れ子だけに規則あり → 読まれていない見込みが高い
    規則なし
  もし「読まれていないから効かない」なら、**ルート直下だけ差が出る**はず。
  どちらも差が出なければ、規則は読まれても行動を縛っていない(主張 100 の読みが強まる)。

やったこと
  主張 100 と同じ枠組み(単位は (セッション, 対象) の組、同じセッションの中で対象をまたぐ、対象で中心化、
  人を単位の bootstrap 2,000 回・seed 0)。違いは規則を 3 段にしたこと。
  さらに **session_defs.parquet**(セッション時点で実在した md のパス)を使い、
  その md ファイルが**そのセッションに実在していた**ものだけを規則として数える
  (def_additions だけだと、後で消されたファイルの行も入ってしまう)。
  結果は実行前に人に聞いた割合(ask_units の asked)。
  負の対照として、対象と規則の対応を 1 つずらした版も出す。

出力
  data/derived/rule_reach.csv

再現手順
  docker compose run --rm -T app python analyses/mdgeneral/rule_reach.py(約 4 分)
"""
import json
import re

import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)

MARK = re.compile(r"^\s*(?:#{1,6}\s*|[-*+]\s+|\d+[.)]\s+|>\s*)+")
WS = re.compile(r"\s+")
P = re.compile(
    r"(?i)\b(?:always|never|must|must not|should|should not|do not|don'?t|avoid|ensure|require[sd]?)\b"
    r"|\b(?:rule|policy|convention|standard|guideline|invariant|constraint)s?\b"
    r"|必ず|してはいけない|しないこと|原則|方針|規約")
TOPIC = {
    "commit": (re.compile(r"(?i)\bcommit(?:s|ting|ted)?\b|コミット"), ["git_commit"]),
    "push": (re.compile(r"(?i)\bpush(?:es|ing|ed)?\b|プッシュ"), ["git_push"]),
    "依存": (re.compile(r"(?i)\bdependenc(?:y|ies)\b|\b(?:npm|pip|cargo|yarn|pnpm)\s+(?:install|add)\b|依存"), ["pkg_install"]),
    "削除": (re.compile(r"(?i)\bdelete[sd]?\b|\bremov(?:e|es|ing|ed)\b|\brm -rf\b|削除"), ["delete"]),
    "merge/PR": (re.compile(r"(?i)\bmerg(?:e|es|ing|ed)\b|\bpull request\b|\bPR\b|マージ"), ["gh_pr_create", "gh_pr_merge", "git_merge"]),
    "デプロイ/リリース": (re.compile(r"(?i)\bdeploy(?:s|ing|ment)?\b|\brelease[sd]?\b|\bpublish(?:es|ing|ed)?\b|デプロイ|リリース|本番"), ["deploy", "publish"]),
}
A2T = {a: t for t, (_, acts) in TOPIC.items() for a in acts}


def norm(t):
    s = str(t).strip()
    if s.startswith("```"):
        return ""
    s = WS.sub(" ", MARK.sub("", s)).strip()
    return s if len(s) >= 15 and re.search(r"[\w぀-ヿ一-鿿]", s) else ""


print("== md の規則(ファイルの場所つき・足された日つき)==")
md = con.sql("select repo_id, date, file, text from 'data/derived/def_additions.parquet'").df()
md["date"] = pd.to_datetime(md.date, utc=True)
md["line"] = md.text.map(norm)
md = md[(md.line != "") & md.line.str.contains(P, regex=True)].copy()
md["場所"] = np.where(md.file.str.contains("/"), "入れ子", "ルート直下")
print(md.場所.value_counts().to_string())
# (repo, topic, 場所) ごとに、初めて足された日と、どのファイルか
RULE = {}
for tp, (rx, _) in TOPIC.items():
    g = md[md.line.str.contains(rx, regex=True)]
    for (r, lv), gg in g.groupby(["repo_id", "場所"]):
        RULE[(r, tp, lv)] = (gg.date.min(), set(gg.file))
print(f"  (リポジトリ, 対象, 場所) の組 {len(RULE):,}")

print("== セッション時点で実在した md ==")
sd = con.sql("select session_id, def_files from 'data/derived/session_defs.parquet' where def_files is not null").df()


def parse(x):
    try:
        v = json.loads(x) if isinstance(x, str) and x.strip().startswith("[") else x
        return set(v) if isinstance(v, list) else set(str(x).split(","))
    except Exception:
        return set(str(x).split(","))


sd["files"] = sd.def_files.map(parse)
FILES = dict(zip(sd.session_id, sd.files))
print(f"  def_files のあるセッション {len(sd):,}")

a = con.sql(f"""
  select a.session_id, a.user_id, a.act, a.asked
  from 'data/derived/ask_units.parquet' a
  where a.act in ({",".join(repr(x) for x in A2T)}) and a.cell != '除外'
""").df()
sess = con.sql("""
  select session_id, any_value(repo_id) repo_id, min(timestamp) t0
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and repo_id is not null and timestamp is not null
  group by session_id
""").df()
sess["t0"] = pd.to_datetime(sess.t0, utc=True)
a = a.merge(sess, on="session_id", how="inner")
a["対象"] = a.act.map(A2T)
d = a.groupby(["session_id", "user_id", "repo_id", "t0", "対象"]).agg(
    場面=("asked", "size"), 聞いた=("asked", "sum")).reset_index()
print(f"  組 {len(d):,}・セッション {d.session_id.nunique():,}")


def level(sid, repo, t0, tp):
    """そのセッションの時点で、その対象の規則がどこにあったか。実在したファイルに限る。"""
    have = FILES.get(sid)
    out = None
    for lv in ["ルート直下", "入れ子"]:
        v = RULE.get((repo, tp, lv))
        if v is None or v[0] >= t0:
            continue
        if have is not None and not (v[1] & have):
            continue          # そのファイルはセッション時点に存在しない
        if lv == "ルート直下":
            return "ルート直下"
        out = "入れ子だけ"
    return out or "規則なし"


for tp in TOPIC:
    d[f"場所_{tp}"] = [level(s, r, t, tp) for s, r, t in zip(d.session_id, d.repo_id, d.t0)]
d["場所"] = [r[f"場所_{r.対象}"] for _, r in d.iterrows()]
print(d.場所.value_counts().to_string())

tmean = d.groupby("対象").apply(lambda g: g.聞いた.sum() / g.場面.sum() * 100, include_groups=False)
d["y"] = d.聞いた / d.場面 * 100 - d.対象.map(tmean)


def boot(df, f, B=2000):
    us = df.user_id.dropna().unique()
    idx = {u: g.index.values for u, g in df.groupby("user_id")}
    out = []
    for _ in range(B):
        pick = RNG.choice(us, len(us), replace=True)
        out.append(f(df.loc[np.concatenate([idx[u] for u in pick])]))
    out = np.array(out, dtype=float)
    return np.nanpercentile(out, 2.5), np.nanpercentile(out, 97.5), np.nanstd(out)


TL = list(TOPIC)
SHIFT = {t: TL[(i + 1) % len(TL)] for i, t in enumerate(TL)}
rows = []
for label, col in [("本物", "場所"), ("[負の対照] ずらし", None)]:
    x = d.copy()
    if col is None:
        x["場所"] = [r[f"場所_{SHIFT[r.対象]}"] for _, r in x.iterrows()]
    for lv in ["ルート直下", "入れ子だけ"]:
        xx = x[x.場所.isin([lv, "規則なし"])].copy()
        xx["flag"] = xx.場所 == lv
        keep = xx.groupby("session_id").flag.nunique() == 2
        xx = xx[xx.session_id.isin(keep[keep].index)]
        if not len(xx):
            continue
        per = xx.groupby(["session_id", "flag"]).apply(
            lambda g: float((g.y * g.場面).sum() / g.場面.sum()), include_groups=False).unstack().dropna()
        per = per.join(xx.groupby("session_id").user_id.first())
        f = lambda s: float(s[True].mean() - s[False].mean())
        lo, hi, se = boot(per.reset_index(), f)
        rows.append({"対応づけ": label, "規則の場所": lv, "セッション": len(per), "人": per.user_id.nunique(),
                     "規則あり(%)": round(per[True].mean(), 2), "規則なし(%)": round(per[False].mean(), 2),
                     "差(pt)": round(f(per), 2), "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})
t = pd.DataFrame(rows)
t.to_csv("data/derived/rule_reach.csv", index=False)
print("\n== 規則の置き場所で分けた、聞いた割合の差(対象で中心化・同じセッションの中)==")
print(t.to_string(index=False))

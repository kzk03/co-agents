"""書かれていたのに人が止めた判断:そのファイルはエージェントが自動で読み込むものだったか、止める前に読んだか(2026-12-15、トラック 2)。

背景: 主張 195・200・246・247・249 で、判断が md 等に書かれていたのに人が止めた場面と、書かれたやり方を人が止めた場面(逆)が見つかった。
  書かれていたのに守られなかった理由として、(a) エージェントがそのファイルを読んでいない(自動で読み込まれない・Read もしない)、
  (b) 読んでいたのに守らなかった、を分けたい。Claude Code はリポジトリの CLAUDE.md を自動で読み込むが、AGENTS.md・
  .github/copilot-instructions.md は読み込まない(CLAUDE.md が @AGENTS.md で取り込んでいれば読み込む)。
何をしたか:
  場面 = 読んで「書かれている」「逆」とした判断を集める:audit_samples/triples_judgment_map_md.tsv・interrupt_judgment_map_md.tsv(主張 195・200)、
    storyB_t2_elsewhere_skill.tsv・storyB_t2_elsewhere_doc.tsv(主張 246・247)、storyB_t2_kinds_w_written.tsv(主張 249)。同じ止めは 1 つにする。
  ファイル = 止めた時点の commit(storyB_t2_defs_at_stop)のファイル(storyB_t2_tree_files・blobs)のうち、判断の名前が語として出るもの。
  自動で読み込むか(エージェントごとの決まり。2026-12 時点の各道具の説明による):
    Claude Code = ルートの CLAUDE.md・.claude/CLAUDE.md(下の階層の CLAUDE.md はそこを触ったとき)と、それらが @ で取り込むファイル・
      シンボリックリンクの行き先。CLAUDE.md が @ なしで名前だけ出すファイルは「自分で読む」に分ける。
    Codex・OpenCode・Pi・Cursor・Copilot CLI など = AGENTS.md(ほかに Cursor は .cursor/rules、Copilot は copilot-instructions.md、Gemini は GEMINI.md)。
  止める前に読んだか = 同じセッションの止めより前に、Read の file_path がそのファイルで終わる、または Bash のコマンドにそのファイル名が出る。
データ: 上の audit_samples、data/derived/storyB_t2_* ・triples_judgment_map・interrupt_judgment_map・tool_calls・conversations(Read の file_path)、data/swe-chat/sessions.parquet
出力: data/derived/audit_samples/storyB_t2_loaded.tsv(1 場面 × 1 ファイル 1 行)・標準出力
再現: docker compose run --rm -T app python analyses/storyB_t2_loaded/loaded.py
"""
import re
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "analyses/storyB_t2_md_at_start")
from pairs import load_pairs  # noqa: E402

OUT = "data/derived"
AU = f"{OUT}/audit_samples"
KEY = ["session_id", "tool_call_id"]
cases = []
# 主張 195・200(judgment_map の要素の文字列で結ぶ)
for f, tab in [("triples_judgment_map_md", "triples_judgment_map"), ("interrupt_judgment_map_md", "interrupt_judgment_map")]:
    au = pd.read_csv(f"{AU}/{f}.tsv", sep="\t")
    au = au[au["判定"].isin(["判断が書かれている", "md と逆(人が md の方針を外させた・md が止めを禁じる)"])]
    jm = pd.read_parquet(f"{OUT}/{tab}.parquet")[KEY + ["items", "names"]].rename(columns={"items": "要素"})
    m = au.merge(jm.drop_duplicates(["session_id", "要素"]), on=["session_id", "要素"], how="left")
    assert m.tool_call_id.notna().all() and len(m) == len(au)
    for r in m.itertuples():
        cases.append(dict(session_id=r.session_id, tool_call_id=r.tool_call_id, names=r.names.split(), src=f, cats=["md"],
                          判定="書かれている" if r.判定 == "判断が書かれている" else "逆"))
P = load_pairs().set_index("pid")


def ename(x):
    body = x[1:][2:].split()
    if not body:
        return None
    n = body[-1].strip()
    return n if len(n.strip("-")) >= 3 else None


for f in ["storyB_t2_elsewhere_skill", "storyB_t2_elsewhere_doc", "storyB_t2_kinds_w_written"]:
    au = pd.read_csv(f"{AU}/{f}.tsv", sep="\t")
    au = au[au["判定"].isin(["書かれている", "逆"])]
    CATS = {"storyB_t2_elsewhere_skill": ["skill"], "storyB_t2_elsewhere_doc": ["readme", "doc", "config"]}
    for r in au.itertuples():
        p = P.loc[r.pid]
        cats = CATS.get(f) or ([{"md": "md", "skill": "skill", "doc": "doc", "config": "config"}[r.置き場所]] + (["readme"] if r.置き場所 == "doc" else []))
        cases.append(dict(session_id=p.session_id, tool_call_id=p.tool_call_id, names=sorted({n for n in map(ename, p.an) if n}), src=f, cats=cats, 判定=r.判定))
C = pd.DataFrame(cases)
C = C.drop_duplicates(KEY + ["判定"]).reset_index(drop=True)
print(f"場面 {len(C)}: " + str(C.groupby(["src", "判定"]).size().to_dict()))
S = pd.read_parquet(f"{OUT}/storyB_t2_defs_at_stop.parquet").set_index(KEY)
T = pd.read_parquet(f"{OUT}/storyB_t2_tree_files.parquet")
B = pd.read_parquet(f"{OUT}/storyB_t2_blobs.parquet").drop_duplicates(["repo_id", "sha"])
txt = {(r.repo_id, r.sha): r.text for r in B.itertuples() if r.state == "ok"}
ses = duckdb.sql("select session_id, agent from 'data/swe-chat/sessions.parquet'").df().drop_duplicates("session_id").set_index("session_id").agent
con = duckdb.connect()
sids = "','".join(C.session_id.unique())
reads = con.sql(f"""select session_id, tool_name, timestamp, file_path, command from 'data/derived/tool_calls.parquet'
                    where session_id in ('{sids}') and timestamp is not null""").df()
stop_ts = con.sql(f"""select session_id, tool_call_id, min(timestamp) ts from 'data/derived/tool_calls.parquet'
                      where session_id in ('{sids}') group by 1, 2""").df().set_index(KEY).ts


def autoload(agent, path, claude_imports, claude_mentions=()):
    a = (agent or "").lower()
    low = path.lower()
    if "claude" in a:
        if low in ("claude.md", ".claude/claude.md", "claude.local.md"):
            return "読み込む"
        if low.endswith("claude.md"):
            return "下の階層(触れば読み込む)"
        if path in claude_imports:
            return "読み込む(CLAUDE.md が取り込む)"
        if path in claude_mentions:
            return "CLAUDE.md が名前を出す(自分で読む)"
        if re.search(r"(^|/)SKILL\.md$|\.claude/(commands|agents)/", path):
            return "呼べば読み込む(スキル等)"
        return "読み込まない"
    if low == "agents.md" or low.endswith("/agents.md"):
        return "読み込む" if low == "agents.md" else "下の階層(触れば読み込む)"
    if "gemini" in a and low.endswith("gemini.md"):
        return "読み込む"
    if "copilot" in a and low.endswith("copilot-instructions.md"):
        return "読み込む"
    if "cursor" in a and ".cursor/rules" in low:
        return "読み込む"
    return "読み込まない"


rows = []
for r in C.itertuples():
    k = (r.session_id, r.tool_call_id)
    if k not in S.index or pd.isna(S.loc[k, "commit"]):
        rows.append(dict(**r._asdict(), file="(commit なし)"))
        continue
    repo, commit = S.loc[k, "repo_id"], S.loc[k, "commit"]
    allf = T[(T.repo_id == repo) & (T.commit == commit)]
    files = allf[allf.cat.isin(r.cats)]
    cl = allf[allf.path.str.lower().isin(["claude.md", ".claude/claude.md"])]
    imports, mentions = set(), set()
    paths = set(allf.path)
    for x in cl.itertuples():
        body = txt.get((repo, x.sha), "")
        if "\n" not in body.strip() and body.strip() in paths:  # シンボリックリンク(git は行き先のパスを blob に持つ)
            imports.add(body.strip())
        imports |= {m.group(1).lstrip("./") for m in re.finditer(r"(?<![\w`])@([\w./-]+\.md)", body)}
        mentions |= {q for q in paths if q.lower().endswith(".md") and re.search(r"(?<![\w/])" + re.escape(q) + r"(?![\w])", body)}
    pats = [re.compile(r"(?<![\w-])" + re.escape(n.lower()) + r"(?![\w-])") for n in r.names]
    ts = stop_ts.get(k)
    before = reads[(reads.session_id == r.session_id) & (reads.timestamp < ts)] if ts is not None else reads.iloc[:0]
    hit_any = False
    for x in files.itertuples():
        t = txt.get((repo, x.sha), "")
        lines = [ln.strip()[:200] for ln in t.splitlines() if any(p.search(ln.lower()) for p in pats)]
        if not lines:
            continue
        hit_any = True
        base = x.path.split("/")[-1]
        rd = before[(before.tool_name == "Read") & before.file_path.fillna("").str.endswith("/" + x.path)]
        bs = before[(before.tool_name == "Bash") & before.command.fillna("").str.contains(
            r"\b(cat|head|tail|less|sed|grep|rg|awk)\b[^|;&]*" + re.escape(x.path if "/" in x.path else base), regex=True)]
        rows.append(dict(**r._asdict(), agent=ses.get(r.session_id), file=x.path, cat=x.cat, 自動=autoload(ses.get(r.session_id), x.path, imports, mentions),
                         Read=len(rd), Bash=len(bs), 行=" ⏎ ".join(lines[:4])))
    if not hit_any:
        rows.append(dict(**r._asdict(), agent=ses.get(r.session_id), file="(名前が出るファイル無し)"))
R = pd.DataFrame(rows).drop(columns=["Index", "cats"])
RANK = ["読み込む", "読み込む(CLAUDE.md が取り込む)", "CLAUDE.md が名前を出す(自分で読む)", "下の階層(触れば読み込む)", "呼べば読み込む(スキル等)", "読み込まない"]
R["rk"] = R["自動"].map(lambda v: RANK.index(v) if v in RANK else 9)
G = R.sort_values("rk").groupby(KEY + ["判定"], sort=False).agg(src=("src", "first"), agent=("agent", "first"), names=("names", lambda v: " ".join(v.iloc[0])),
    自動=("自動", "first"), file=("file", "first"), n_files=("file", "size"), Read=("Read", "sum"), Bash=("Bash", "sum"), 行=("行", "first")).reset_index()
G["読んだ"] = (G.Read.fillna(0) + G.Bash.fillna(0)) > 0
G.to_csv(f"{AU}/storyB_t2_loaded_cases.tsv", sep="\t", index=False)
print(f"\n場面ごと {len(G)}(人 {G.session_id.map(lambda s: s).nunique()} セッション)")
print(pd.crosstab([G["判定"], G["自動"]], G["読んだ"], margins=True).to_string())
print(G[["判定", "agent", "file", "n_files", "自動", "Read", "Bash", "names"]].to_string())
R.assign(names=R.names.map(" ".join)).to_csv(f"{AU}/storyB_t2_loaded.tsv", sep="\t", index=False)

# ---- 人の数(セッションから)
u = duckdb.sql("select session_id, any_value(user_id) user_id, any_value(repo_id) repo_id from 'data/swe-chat/sessions.parquet' group by 1").df().set_index("session_id")
G["user_id"] = G.session_id.map(u.user_id)
G["repo_id"] = G.session_id.map(u.repo_id)
G["群"] = G["自動"].map(lambda v: "文脈に入っていた" if isinstance(v, str) and v.startswith("読み込む") else
                     "入っていない(スキル・下の階層・名前だけ)" if isinstance(v, str) and v != "読み込まない" else
                     "入っていない(読み込まないファイル)" if v == "読み込まない" else "ファイル無し")
print("\n判定 × 群(場面・人・repo・止める前に読んだ):")
print(G.groupby(["判定", "群"]).agg(場面=("session_id", "size"), 人=("user_id", "nunique"), repo=("repo_id", "nunique"), 読んだ=("読んだ", "sum")).to_string())
G.to_csv(f"{AU}/storyB_t2_loaded_cases.tsv", sep="\t", index=False)

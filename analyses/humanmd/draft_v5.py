"""VV2: Human.md の試作 第 5 版。止め方(確認してから通した・止めたまま)だけでは Human.md に回さず、決定権の言い回しが項目の半分以上にあるときだけにした(第 4 版で Human.md に回った項目の多くが「continue」だけの一時停止だったため)。
(以下、第 4 版の説明)CC4: 第 3 版の「どんなときに」を、ファイル編集はファイルの種類、実行・テスト・ビルド・ネットワークはプログラム名にした。
(以下、第 3 版の説明)U3: 決定権の言い回しを場面ごとに判定し、項目の中で半分以上なら Human.md。
already は「already + 済んだことを表す語」、wait は文頭・読点の前だけ、not yet はそのまま。
(以下、第 2 版の説明)人ごとに 2 セッション以上で止めた (行為, 特徴) を項目にし、
止め方と理由の言い回しから、行き先を機械的に決める。

行き先(上から順に):
  Human.md(人に残す): 理由の文に決定権の言い回し(自分でやる・まだ・待って・しないで・不要・聞いて)がある、
                       または いちばん多い止め方が「確認してから通した」「止めたまま」
  CLAUDE.md(エージェントが守る規則): いちばん多い止め方が「直させた」で、理由の文に やり方・対象・場所・文面・先に別の作業 の型がある
  書かない(その場の作業の指示): それ以外(別の作業に変えさせた が主で、決定権の言い回しが無い)
どう確認するか(Human.md の項目だけ):
  自分でやる → 「人がやる(エージェントはしない)」、まだ・待って → 「実行前に聞く」、しないで・不要 → 「しない。必要なら聞く」、
  確認してから通した → 「実行前に止まって見せる」
出力: docs/archive/humanmd/humanmd_draft_v5.md、data/derived/humanmd_v5_items.parquet
実行: docker compose run --rm -T app python analyses/humanmd/draft_v2.py
"""
import re
import sys

import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import group  # noqa: E402
from reason_words import RX  # noqa: E402

FEAT = {"git_commit": [("共著者表記を入れる", r"(?i)co-authored-by|generated with"), ("git add -A・. で全部含める", r"git add\s+(-A|--all|\.)(\s|$|&)")],
        "git_push": [("main・master に push する", r"\b(main|master)\b"), ("force push", r"--force|\s-f\b|\+\w")]}
DEC = {"自分でやる": r"(?i)\b(myself|i'?ll (do|run|handle|commit|push|merge|deploy|test|check)|i will|manually)\b|自分で",
       "まだ・待って": r"(?i)\bnot yet\b|(^|[.!?]\s*)(wait|hold on|hold up)\b|\bwait,|\blater\b|まだ|待って|まって|後で|あとで",
       "しないで": r"(?i)\b(don'?t|do not|never)\s+(\w+\s+){0,2}(commit|push|merge|deploy|install|delete|run|touch|add|create)\b|しないで|やらないで|するな",
       "不要": r"(?i)\b(no need|don.?t need|unnecessary|already (done|did|have|merged|pushed|committed|installed|published|exists|ran|created|deleted|fixed))\b|不要|いらない",
       "聞いて": r"(?i)\b(ask me|ask before|answer me|check with me)\b|聞いて"}
DRX = {k: re.compile(v) for k, v in DEC.items()}
HOWQ = {"自分でやる": "人がやる(エージェントはしない)", "まだ・待って": "実行前に聞く", "聞いて": "実行前に聞く",
        "しないで": "しない。必要なら聞く", "不要": "しない。必要なら聞く"}
RULE_TYPES = ["やり方の指定", "対象の指定", "場所の指定", "文面の指定", "先に別の作業"]

v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外") & v.ts.notna()].copy()
s = pd.read_parquet("data/derived/stop_split.parquet", columns=["tool_call_id", "stop_kind"])
v = v.merge(s, on="tool_call_id", how="left")
v["lab4"] = v.label_k3.where(v.label_k3 != "やめさせた",
                             v.stop_kind.map({"別の作業に移った": "別の作業に変えさせた"}).fillna("止めたまま"))
v["grp"] = v.act.map(group)
v["text"] = v.reason_text.fillna("").astype(str)


from fine_keys import cmd_key, file_key  # noqa: E402


def cond(r):
    if r.act == "file_edit":
        return "ファイル: " + file_key(r.file_path)
    if r.act in ("run", "bash_other", "test_build", "network"):
        return "コマンド: " + cmd_key(r.command)
    for name, pat in FEAT.get(r.act, []):
        if re.search(pat, str(r.command or "")):
            return name
    return "—"


v["cond"] = [cond(r) for r in v.itertuples()]
for k, rx in DRX.items():
    v["d_" + k] = v.text.map(lambda t: bool(rx.search(t)))
for k in RULE_TYPES:
    v["r_" + k] = v.text.map(lambda t: bool(RX[k].search(t)))
v["ts"] = pd.to_datetime(v.ts, utc=True)
rows = []
for (u, g, c), d in v.groupby(["user_id", "grp", "cond"]):
    if d.session_id.nunique() < 2:
        continue
    how = d.lab4.value_counts().index[0]
    per = d[["d_" + k for k in DEC]].any(axis=1)
    dec = [k for k in DEC if d["d_" + k].any()] if per.mean() >= 0.5 else []
    rule = [k for k in RULE_TYPES if d["r_" + k].any()]
    if dec:
        dest = "Human.md"
        q = HOWQ[dec[0]] if dec else ("実行前に止まって見せる" if how == "確認してから通した" else "実行前に聞く")
    elif how == "直させた" and rule:
        dest, q = "CLAUDE.md", "—"
    else:
        dest, q = "書かない", "—"
    ex = [re.sub(r"\s+", " ", t).strip() for t in d.text if 6 <= len(t.strip()) <= 120 and not t.startswith("[")]
    exd = [t for t in ex if any(DRX[k].search(t) for k in dec)] or ex
    rows.append(dict(user_id=u, 何を=g, どんなときに=c, 行き先=dest, どう確認するか=q, 人の止め方=how, 決定権の言い回し="・".join(dec) or "—",
                     規則の型="・".join(rule) or "—", セッション=d.session_id.nunique(), 期間=f"{d.ts.min():%m-%d}〜{d.ts.max():%m-%d}",
                     例=" / ".join(f"「{t}」" for t in exd[:2]).replace("|", "/") or "(理由の文なし)"))
it = pd.DataFrame(rows)
it.to_parquet("data/derived/humanmd_v5_items.parquet", index=False)
print(f"項目 {len(it)} 個({it.user_id.nunique()} 人)の行き先:", it.行き先.value_counts().to_dict())
print("Human.md の項目を持つ人:", it[it.行き先 == "Human.md"].user_id.nunique(), "人")
print("Human.md の行為:", it[it.行き先 == "Human.md"].何を.value_counts().head(8).to_dict())
print("Human.md のどう確認するか:", it[it.行き先 == "Human.md"].どう確認するか.value_counts().to_dict())
print("CLAUDE.md の行為:", it[it.行き先 == "CLAUDE.md"].何を.value_counts().head(8).to_dict())

names = {u: f"{chr(65 + i % 26)}{'' if i < 26 else i // 26}" for i, u in enumerate(it[it.行き先 == "Human.md"].groupby("user_id").size().sort_values(ascending=False).index)}
lines = ["# Human.md の試作 第 5 版(ログから機械的に作った例)", "",
         "2 セッション以上で止めた (行為, 特徴) を項目にし、止め方と理由の言い回しで行き先を決めた。",
         "Human.md = 人に残す判断、CLAUDE.md = エージェントが守れる規則、書かない = その場の作業の指示。人は A, B, … と呼ぶ。", "",
         f"- 項目 {len(it)} 個の行き先: " + "、".join(f"{k} {n}" for k, n in it.行き先.value_counts().items()), "",
         "## Human.md に入る項目(多い人から)", "",
         "| 人 | 何を | どんなときに | どう確認するか | 決定権の言い回し | 人の止め方 | 根拠 | 例 |", "|---|---|---|---|---|---|---|---|"]
h = it[it.行き先 == "Human.md"].assign(name=lambda x: x.user_id.map(names)).sort_values(["name", "セッション"], ascending=[True, False])
for r in h.head(40).itertuples():
    lines.append(f"| {r.name} | {r.何を} | {r.どんなときに} | {r.どう確認するか} | {r.決定権の言い回し} | {r.人の止め方} | {r.セッション} セッション({r.期間}) | {r.例} |")
lines += ["", "## CLAUDE.md に回る項目(例)", "", "| 何を | どんなときに | 規則の型 | 根拠 | 例 |", "|---|---|---|---|---|"]
for r in it[it.行き先 == "CLAUDE.md"].sort_values("セッション", ascending=False).head(15).itertuples():
    lines.append(f"| {r.何を} | {r.どんなときに} | {r.規則の型} | {r.セッション} セッション | {r.例} |")
open("docs/archive/humanmd/humanmd_draft_v5.md", "w").write("\n".join(lines))
print("書き出し: docs/archive/humanmd/humanmd_draft_v5.md")

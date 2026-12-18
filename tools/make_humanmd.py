"""1 人分のログから、Human.md(人に残す判断)と CLAUDE.md の候補(エージェントが守る規則)を書き出す道具。

作り方は analyses/humanmd/draft_v5.py と同じ(2 セッション以上で止めた (行為, 特徴) を項目にし、
決定権の言い回しが項目の半分以上なら Human.md、直させた が主でやり方などの指定があれば CLAUDE.md)。
README の書式(何を / どんなときに / 誰が決めるか / どう確認するか / 根拠)で出す。根拠にはセッション id の先頭と発話を添える。

使い方(リポジトリの直下で):
  docker compose run --rm -T app python tools/make_humanmd.py --top 3          # 項目の多い 3 人分
  docker compose run --rm -T app python tools/make_humanmd.py --user <user_id>
出力: docs/archive/humanmd/humanmd_users/<名前>.md(user_id は書かない。名前は person-1, person-2, …)
"""
import argparse
import contextlib
import io
import re
import runpy
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--user")
ap.add_argument("--top", type=int, default=0)
a = ap.parse_args()

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ns = runpy.run_path("analyses/humanmd/draft_v5.py", run_name="v3")
v, it = ns["v"], ns["it"]
users = [a.user] if a.user else it[it.行き先 != "書かない"].groupby("user_id").size().sort_values(ascending=False).head(a.top).index.tolist()
out = Path("docs/archive/humanmd/humanmd_users")
out.mkdir(parents=True, exist_ok=True)
WHO = {"Human.md": "人", "CLAUDE.md": "エージェント(規則に従う)"}


def evidence(u, g, c, n=2):
    d = v[(v.user_id == u) & (v.grp == g) & (v.cond == c)].sort_values("ts")
    rows = []
    for r in d.itertuples():
        t = re.sub(r"\s+", " ", str(r.text)).strip()
        if 6 <= len(t) <= 160 and not t.startswith("["):
            rows.append(f"`{r.session_id[:8]}` {r.ts:%m-%d}「{t}」")
        if len(rows) >= n:
            break
    return rows


for i, u in enumerate(users, 1):
    x = it[(it.user_id == u) & (it.行き先 != "書かない")].sort_values(["行き先", "セッション"], ascending=[False, False])
    lines = [f"# person-{i} の Human.md(ログから機械的に作った案)", "",
             f"- もとにした止めた場面: {int((v.user_id == u).sum())} 件、{v[v.user_id == u].session_id.nunique()} セッション",
             "- 2 セッション以上で繰り返し止めた (行為, 特徴) だけを項目にした。", ""]
    for dest, title in [("Human.md", "## 人に残す判断(Human.md)"), ("CLAUDE.md", "## エージェントが守る規則の候補(CLAUDE.md)")]:
        y = x[x.行き先 == dest]
        lines += [title, ""]
        if y.empty:
            lines += ["(該当なし)", ""]
            continue
        for r in y.itertuples():
            lines += [f"### {r.何を}" + (f"({r.どんなときに})" if r.どんなときに != "—" else ""),
                      f"- 何を: {r.何を}", f"- どんなときに: {r.どんなときに if r.どんなときに != '—' else 'いつも'}",
                      f"- 誰が決めるか: {WHO[dest]}"]
            if dest == "Human.md":
                lines.append(f"- どう確認するか: {r.どう確認するか}")
            else:
                lines.append(f"- 規則の中身の手がかり: {r.規則の型}")
            lines.append(f"- 根拠: {r.セッション} セッションで止めた({r.期間})。止め方は主に「{r.人の止め方}」")
            lines += [f"  - {e}" for e in evidence(u, r.何を, r.どんなときに)] + [""]
    p = out / f"person-{i}.md"
    p.write_text("\n".join(lines), encoding="utf-8")
    print("書き出し:", p, f"(Human.md {int((x.行き先 == 'Human.md').sum())} 項目、CLAUDE.md {int((x.行き先 == 'CLAUDE.md').sum())} 項目)")

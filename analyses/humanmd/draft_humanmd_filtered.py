"""L2: Human.md の試作を、理由の文がその行為自体に触れている止め方だけに絞る。

触れている = 理由の文に、止めた行為の語(commit・push など)があるか、
            「自分でやる・聞いてから・やらないで・まだ」のような、行為の決定権に触れる言い回しがある
出力: docs/archive/humanmd/humanmd_examples_filtered.md、件数を表示
実行: docker compose run --rm -T app python analyses/humanmd/draft_humanmd_filtered.py
"""
import re
import runpy
import sys

sys.argv = ["x"]
ns = runpy.run_path("analyses/humanmd/draft_humanmd.py", run_name="base")  # 項目の作り方を流用(出力は上書きされるので最後に書き直す)
v, items_all, examples_fn = ns["v"], ns["items"], ns["examples"]
import pandas as pd  # noqa: E402

ACTW = {"git_commit": r"commit|コミット", "git_push": r"push|プッシュ", "gh_pr_create": r"\bPR\b|pull request|プルリク",
        "gh_pr_merge": r"merge|マージ", "git_merge": r"merge|マージ", "deploy": r"deploy|デプロイ", "publish": r"publish|release|リリース",
        "delete": r"delet|remov|削除|消さ|消す", "pkg_install": r"install|インストール|依存", "subagent": r"agent|エージェント",
        "test_build": r"test|build|テスト|ビルド", "file_edit": r"edit|change|modify|file|編集|変更|ファイル"}
SELF = re.compile(r"(?i)\b(myself|i'?ll (do|run|handle|commit|push)|i will|let me|ask me|ask before|before (you )?(commit|push|run|do)|"
                  r"don'?t (run|do|commit|push|deploy|install|delete|touch)|do not (run|commit|push)|not yet|wait|no need)\b|"
                  r"自分で|聞いて|確認して|しないで|やらないで|まだ|待って|不要|いらない")


def touches(r):
    t = str(r.reason_text or "")
    w = ACTW.get(r.act)
    return bool(SELF.search(t) or (w and re.search(w, t, re.I)))


v["touch"] = [touches(r) for r in v.itertuples()]
f = v[v.touch]
items = f.groupby(["user_id", "grp", "cond"]).agg(sessions=("session_id", "nunique"), n=("tool_call_id", "size"),
                                                   first=("ts", "min"), last=("ts", "max"),
                                                   how=("lab4", lambda x: x.value_counts().index[0])).reset_index()
items = items[items.sessions >= 2]
print(f"止めた場面のうち、理由の文が行為自体に触れている: {v.touch.mean():.0%}({int(v.touch.sum())} 件)")
print(f"絞った項目: {len(items)} 個、{items.user_id.nunique()} 人(絞る前 {len(items_all)} 個、{items_all.user_id.nunique()} 人)")
print("行為ごと:", items.grp.value_counts().to_dict())
print("止め方:", items.how.value_counts().to_dict())
lines = ["# Human.md の試作(絞った版)", "",
         "理由の文がその行為自体に触れている(行為の語、または「自分でやる・聞いてから・やらないで・まだ」)止め方だけを使い、",
         "2 セッション以上で止めた (行為, 特徴) を項目にした。人は A, B, … と呼ぶ。", "",
         f"- 項目 {len(items)} 個、{items.user_id.nunique()} 人", "", "| 人 | 何を | どんなときに | 人の止め方 | 根拠 | 例 |", "|---|---|---|---|---|---|"]
names = {u: chr(65 + i) if i < 26 else f"Z{i}" for i, u in enumerate(items.groupby("user_id").size().sort_values(ascending=False).index)}
for r in items.sort_values("sessions", ascending=False).head(40).itertuples():
    t = f[(f.user_id == r.user_id) & (f.grp == r.grp) & (f.cond == r.cond)].reason_text.dropna().astype(str)
    ex = [re.sub(r"\s+", " ", x).strip() for x in t if 6 <= len(x.strip()) <= 140 and not x.startswith("[")][:2]
    exs = " / ".join(f"「{x}」" for x in ex).replace("|", "/") or "(理由の文なし)"
    lines.append(f"| {names[r.user_id]} | {r.grp} | {r.cond} | {r.how} | {r.sessions} セッション | {exs} |")
open("docs/archive/humanmd/humanmd_examples_filtered.md", "w").write("\n".join(lines))
print("書き出し: docs/archive/humanmd/humanmd_examples_filtered.md")

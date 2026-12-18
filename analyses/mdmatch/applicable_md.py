"""2026-12-10: ログから「そのまま md に貼れる行」と「書けなかった止め」を、実例つきで出す。

なぜ
  ユーザー: 「数値ばっかり見てるけど、具体例とか実際に md に適応できるものじゃないと展望が無くなるのでは」。
  主張 30 で「行動から作った Human.md は後半の止めを 173 件中 9 件しか覆わない」と出ているが、
  **なぜ覆えないのか**が数字でしか示されていない。ここでは
    (1) 書ける項目を、実際に使われている書き方(主張 92 のカタログ)で出す
    (2) 書けなかった止めを、人の発話そのままで並べる
  の 2 つを 1 枚にする。これが「展望」になる。

やり方
  対象: veto_labels(is_entireio を除く、ラベルつき、理由の文あり)。人は user_inferred でない人。
  (1) 書ける項目 = その人が **2 セッション以上**で止めた行為のうち、止めたときの言葉に
      **決定権の言い回し**(I'll / I will / myself / let me / don't ... without / ask me / wait /
      勝手に / 自分で / 聞いて など)が **1 回以上**出てくるもの。
      → 「誰が決めるか」を人が口にした証拠がある場合だけ項目にする。
      書き方は主張 92 のカタログから選ぶ:
        人がやる     → `Do not <行為>. The user does this.`
        聞いてから   → `Don't <行為> unless explicitly asked.`
        条件つき     → `<行為> only when <条件>.`(条件は人の言葉から取れたときだけ)
  (2) 書けなかった止め = 同じ人の残りの止め。発話をそのまま出し、
      **その言葉が止めた行為に触れているか**(行為の語を含むか)で 2 つに分ける。
      触れていないものは「作業の中身への指示であって、その行為についての判断ではない」。

出力
  docs/archive/humanmd/humanmd_applicable.md   人ごとに「貼れる行」「書けなかった止め」を並べた 1 枚
  data/derived/applicable_md.csv       もとになった項目と止め

再現手順
  docker compose run --rm -T app python analyses/mdmatch/applicable_md.py(約 1 分)
"""
import os
import re

import duckdb
import pandas as pd

OUT = os.environ.get("AM_OUT", "docs/results")
os.makedirs(OUT, exist_ok=True)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

# 「誰が決めるか」を口にしている言い回しだけ。
# 2026-12-10: はじめ \bwait\b・hold on・I said・I told you・待って・まだ も入れていたが、
# 例を読むと「Wait explain the -10% tolerance?」のような**ただの割り込み**を拾っていたので外した。
# 残すのは「自分がやる」「私に聞け」「〜なしにするな」とはっきり言っているものだけ。
# 「let me」も、後ろに行為の動詞が来るときだけにした(「Let me answer your questions」を拾っていたため)。
DEC = re.compile(
    r"(?i)\bi'?(?:ll|m going to|will)\s+(?:do|handle|fix|merge|push|commit|take|run|deploy|release)\b"
    r"|\blet me\s+(?:do|handle|fix|merge|push|commit|take|run|deploy|release)\b"
    r"|\b(?:i'?ll do it|i'?ll handle|myself|manually|by hand)\b"
    r"|\bask (?:me|the user) (?:first|before)\b|\bask me\b"
    r"|\bdon'?t\s+(?:\w+\s+){0,3}?without\s+(?:my|me|asking|approval|permission)\b"
    r"|\bdo not\s+(?:\w+\s+){0,3}?(?:unless|until)\s+i\b"
    r"|\b(?:user|i)[- ]only\b|\bthat'?s my (?:call|job|decision)\b"
    r"|勝手に|自分で(?:や|行|決)|私が(?:や|行|決)|俺が|聞いてから|許可(?:を取|なし)")
ACTW = {"git_commit": ["commit"], "git_push": ["push"], "gh_pr_create": ["pr", "pull request"],
        "gh_pr_merge": ["merge"], "git_merge": ["merge"], "delete": ["delete", "remove", "rm "],
        "pkg_install": ["install", "depend"], "deploy": ["deploy"], "publish": ["publish", "release"],
        "file_edit": ["edit", "file", "write"], "test_build": ["test", "build"], "run": ["run", "command"]}
JP = {"git_commit": "commit", "git_push": "push", "gh_pr_create": "PR の作成", "gh_pr_merge": "merge",
      "git_merge": "merge", "delete": "削除", "pkg_install": "依存の追加", "deploy": "deploy",
      "publish": "publish", "file_edit": "ファイル編集", "test_build": "テスト・ビルド", "run": "実行"}
EN = {"git_commit": "commit", "git_push": "push", "gh_pr_create": "open a PR", "gh_pr_merge": "merge a PR",
      "git_merge": "merge", "delete": "delete files", "pkg_install": "add dependencies",
      "deploy": "deploy", "publish": "publish", "file_edit": "edit files",
      "test_build": "run the test suite", "run": "run commands"}

print("== 読む ==", flush=True)
v = con.sql("""select session_id, action, label_k3, reason_text, next_prompt
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 <> '除外' and reason_text is not null""").df()
ses = con.sql("""select session_id, any_value(user_id) uid, any_value(user_inferred) ui,
                        min(timestamp) t0 from 'data/derived/tool_calls_cond.parquet'
                 where not is_entireio group by 1""").df()
v = v.merge(ses, on="session_id", how="left")
v = v[~v.ui.fillna(True)].copy()
v["言葉"] = v.reason_text.fillna("").str.strip()
v["決定権"] = v.言葉.str.contains(DEC, regex=True)
v["行為に触れている"] = [
    any(w in str(t).lower() for w in ACTW.get(a, [])) for a, t in zip(v.action, v.言葉)]
print(f"  止め {len(v):,}・人 {v.uid.nunique()}", flush=True)

g = (v.groupby(["uid", "action"])
     .agg(件=("session_id", "size"), セッション=("session_id", "nunique"),
          決定権=("決定権", "sum"), 行為に触れた=("行為に触れている", "sum"))
     .reset_index())
item = g[(g.セッション >= 2) & (g.決定権 >= 1) & g.action.isin(EN)].copy()
print(f"  書ける項目(2 セッション以上 × 決定権の言い回しあり): {len(item)} 件・{item.uid.nunique()} 人", flush=True)
print(f"  うち行為に触れた発話が 1 つでもある: {int((item.行為に触れた >= 1).sum())}", flush=True)
item.to_csv("data/derived/applicable_md.csv", index=False)

top = item.groupby("uid").件.sum().sort_values(ascending=False).head(3).index
L = ["# ログから作った「そのまま貼れる Human.md」と、書けなかった止め",
     "",
     "作り方: `analyses/mdmatch/applicable_md.py`。2 セッション以上で止めた行為のうち、止めたときの言葉に",
     "「誰が決めるか」の言い回しがあるものだけを項目にした。書き方は主張 92 のカタログ(実際に使われている形)。",
     "人は person-A, B, C と伏せる。発話は原文のまま(研究の内部用)。", ""]
for i, u in enumerate(top):
    name = f"person-{chr(65 + i)}"
    s = v[v.uid == u]
    it = item[item.uid == u].sort_values("件", ascending=False)
    L += [f"## {name}", "",
          f"止めた場面 {len(s)} 件・{s.session_id.nunique()} セッション。うち項目になったのは {len(it)} 行。", "",
          "### そのまま貼れる(AGENTS.md / CLAUDE.md の「人に残す判断」の節)", "", "```markdown",
          "## Decisions that stay with the human", ""]
    for _, r in it.iterrows():
        sub = s[(s.action == r.action) & s.決定権]
        hold = (sub.label_k3 == "やめさせた").mean() if len(sub) else 0
        if hold >= 0.5:
            line = f"- Do not {EN[r.action]}. The user does this."
        else:
            line = f"- Don't {EN[r.action]} unless explicitly asked."
        L.append(line)
    L += ["```", "", "**根拠(実際の発話)**", ""]
    for _, r in it.iterrows():
        sub = s[(s.action == r.action) & s.決定権].head(2)
        L.append(f"- **{JP[r.action]}**({int(r.セッション)} セッションで {int(r.件)} 回)")
        for _, q in sub.iterrows():
            L.append(f"  - 「{str(q.言葉)[:120]}」")
    nc = s[~s.action.isin(it.action)] if len(it) else s
    nc_off = nc[~nc.行為に触れている]
    L += ["", "### 書けなかった止め", "",
          f"残り {len(nc)} 件。うち **{len(nc_off)} 件({len(nc_off) / max(len(nc), 1) * 100:.0f}%)は、"
          f"止めた行為に発話が触れてすらいない**(作業の中身への指示)。", "", "例:", ""]
    for _, q in nc_off.head(5).iterrows():
        L.append(f"- {JP.get(q.action, q.action)} を止めて → 「{str(q.言葉)[:120]}」")
    L.append("")
off_all = v[~v.行為に触れている]
L += ["## まとめ", "",
      f"- 全体で止め {len(v):,} 件のうち、**発話が止めた行為に触れていないのは {len(off_all):,} 件"
      f"({len(off_all) / len(v) * 100:.0f}%)**。",
      "- つまり多くの止めは「その行為についての判断」ではなく、**作業の中身への指示**。",
      "  だから行為を主語にした規則(`Don't push unless asked`)では覆えない。",
      "- 覆えるのは、人が「誰が決めるか」を口にした場面だけ"
      f"({len(item)} 項目・{item.uid.nunique()} 人)。", ""]
open(f"{OUT}/humanmd_applicable.md", "w").write("\n".join(L))
print(f"  → {OUT}/humanmd_applicable.md", flush=True)
print(f"  発話が行為に触れていない止め: {len(off_all):,} / {len(v):,} ({len(off_all) / len(v) * 100:.0f}%)", flush=True)

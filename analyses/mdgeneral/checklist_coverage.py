"""2026-12-10: 論点一覧を作り、既存の md に当てて「どの論点が埋まっていないか」を出す。

なぜ
  主張 99 で「論点は共通・答えは固有」まで来たので、配れるのは**中身の雛形ではなく論点の一覧**だと分かった。
  主張 100・101 で「書いても聞くようにはならない」とも分かっている。
  だから一覧は「埋めれば直る処方箋」ではなく、**何が書かれていないかを見せる診断**として作る。
  ここでは一覧を実際に作り、520 リポジトリの md に当てて、埋まり方の分布を出す。

やったこと
  (1) 論点は主張 99 で対象として数えた 16 個のうち、行為として記録に残る 8 個に絞る
      (commit・push・merge/PR・デプロイ/リリース・削除・依存・テスト・秘密情報)。
  (2) リポジトリごと・論点ごとに 3 段階で判定する:
        E 誰が決めるかまで書いてある (E の印 ∧ 論点の語。精度 16/20)
        P 規則はあるが誰が決めるかは書いていない (P の印 ∧ 論点の語。行の精度 5/20)
        - 何も書いていない
  (3) 埋まり方の分布(リポジトリあたり何個の論点に E があるか)を出す。
  (4) 論点ごとに、実際に使われている E の書き方を**短くて貼れる順**に 5 本ずつ出す
      (長い説明文は貼れないので、40〜160 字で、命令形か must/never で始まるものを優先)。

出力
  data/derived/checklist_coverage.csv     リポジトリ × 論点 の判定の集計
  docs/archive/humanmd/humanmd_checklist.md       論点一覧(そのまま配れる形)+ 実例

再現手順
  docker compose run --rm -T app python analyses/mdgeneral/checklist_coverage.py(約 2 分)
"""
import os
import re

import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
os.makedirs("docs/results", exist_ok=True)

MARK = re.compile(r"^\s*(?:#{1,6}\s*|[-*+]\s+|\d+[.)]\s+|>\s*)+")
WS = re.compile(r"\s+")
E = re.compile(
    r"(?i)\bask (?:the )?(?:user|human|me|operator|owner|maintainer)\b"
    r"|\bask (?:first|before|for permission)\b"
    r"|\bexplicit(?:ly)?\s+(?:user\s+)?(?:approval|permission|request(?:ed)?|consent|instruction|sign[- ]?off|asked|told|approved|requested)\b"
    r"|\b(?:without|unless|until)\b[^.]{0,50}\b(?:explicit|user|human|operator|owner|maintainer)\b[^.]{0,30}"
    r"\b(?:approval|permission|consent|sign[- ]?off|asks?|asked|request|requests?|requested|approves?|approved|says?|instruct)\b"
    r"|\b(?:user|human|operator|owner|maintainer)(?:'s)?\s+(?:approval|permission|consent|sign[- ]?off|review|decision|confirmation)\b"
    r"|\b(?:the )?(?:user|human|operator|owner)\s+(?:will|does|must|should|is responsible|decides|reviews)\b"
    r"|\bhuman (?:in the loop|review|approval)\b|\bconfirm with (?:the )?(?:user|human|me)\b"
    r"|\bnever decide unilaterally\b|\bdefer to (?:the )?(?:user|human)\b"
    r"|ユーザーに(?:確認|承認|聞)|許可を(?:求め|得|取)|勝手に|確認してから|承認を")
P = re.compile(
    r"(?i)\b(?:always|never|must|must not|should|should not|do not|don'?t|avoid|ensure|require[sd]?)\b"
    r"|\b(?:rule|policy|convention|standard|guideline|invariant|constraint)s?\b"
    r"|必ず|してはいけない|しないこと|原則|方針|規約")
TOPICS = {
    "commit する": r"(?i)\bcommit(?:s|ting|ted)?\b|コミット",
    "push する": r"(?i)\bpush(?:es|ing|ed)?\b|プッシュ",
    "merge / PR を出す": r"(?i)\bmerg(?:e|es|ing|ed)\b|\bpull request\b|\bPR\b|マージ",
    "デプロイ / リリースする": r"(?i)\bdeploy(?:s|ing|ment)?\b|\brelease[sd]?\b|\bpublish(?:es|ing|ed)?\b|デプロイ|リリース|本番",
    "消す": r"(?i)\bdelete[sd]?\b|\bremov(?:e|es|ing|ed)\b|\brm -rf\b|削除",
    "依存を足す": r"(?i)\bdependenc(?:y|ies)\b|\b(?:npm|pip|cargo|yarn|pnpm)\s+(?:install|add)\b|依存",
    "テストを書く / 落ちたテストを扱う": r"(?i)\btest(?:s|ing)?\b|\bcoverage\b|テスト",
    "秘密情報を扱う": r"(?i)\bsecret[s]?\b|\bcredential[s]?\b|\bAPI key[s]?\b|\b\.env\b|秘密|鍵",
}
TOPICS = {k: re.compile(v) for k, v in TOPICS.items()}
# 貼れる形かどうか: 短く、命令形か must/never/do not で始まる
PASTE = re.compile(r"(?i)^(?:\*{0,2})(?:never|always|do not|don'?t|must|ask|require|only|confirm|get |obtain|wait)")


def norm(t):
    s = str(t).strip()
    if s.startswith("```"):
        return ""
    s = WS.sub(" ", MARK.sub("", s)).strip()
    return s if len(s) >= 15 and re.search(r"[\w぀-ヿ一-鿿]", s) else ""


print("== md の行 ==")
ent = con.sql("select distinct repo_id from 'data/derived/tool_calls_cond.parquet' where is_entireio").df().repo_id.tolist()
d = con.sql("select repo_id, text from 'data/derived/def_additions.parquet'").df()
d = d[~d.repo_id.isin(ent)]
d["line"] = d.text.map(norm)
d = d[d.line != ""].drop_duplicates(subset=["repo_id", "line"])
REPOS = sorted(d.repo_id.unique())
print(f"  {len(d):,} 行・{len(REPOS):,} リポジトリ")

d["isE"] = d.line.str.contains(E, regex=True)
d["isP"] = d.line.str.contains(P, regex=True)

rows, EX = [], {}
for tp, rx in TOPICS.items():
    g = d[d.line.str.contains(rx, regex=True)]
    hasE = set(g.loc[g.isE, "repo_id"])
    hasP = set(g.loc[g.isP, "repo_id"]) - hasE
    rows.append({"論点": tp, "E 誰が決めるかまで": len(hasE), "P 規則だけ": len(hasP),
                 "- 何も無い": len(REPOS) - len(hasE) - len(hasP),
                 "E(%)": round(len(hasE) / len(REPOS) * 100, 1),
                 "P(%)": round(len(hasP) / len(REPOS) * 100, 1)})
    e = g[g.isE].drop_duplicates("line")
    e = e[e.line.str.len().between(30, 170) & e.line.str.contains(PASTE, regex=True)]
    EX[tp] = e.line.tolist()[:40]
t = pd.DataFrame(rows).sort_values("E(%)", ascending=False)
t.to_csv("data/derived/checklist_coverage.csv", index=False)
print("\n== 論点ごとの埋まり方(520 リポジトリ)==")
print(t.to_string(index=False))

# リポジトリあたり、E が埋まっている論点の数
cov = pd.Series(0, index=REPOS)
for tp, rx in TOPICS.items():
    g = d[d.line.str.contains(rx, regex=True)]
    cov = cov.add(pd.Series(1, index=sorted(set(g.loc[g.isE, "repo_id"]))), fill_value=0)
cov = cov.reindex(REPOS).fillna(0).astype(int)
dist = cov.value_counts().sort_index()
print("\n== リポジトリあたり、誰が決めるかまで書いてある論点の数(8 点満点)==")
print(pd.DataFrame({"論点の数": dist.index, "リポジトリ": dist.values,
                    "割合(%)": (dist.values / len(REPOS) * 100).round(1)}).to_string(index=False))
print(f"  中央値 {cov.median():.0f} / 平均 {cov.mean():.2f} / 1 つ以上ある {(cov>0).mean()*100:.1f}%")

with open("docs/archive/humanmd/humanmd_checklist.md", "w", encoding="utf-8") as f:
    f.write("""# 人に残す判断の論点一覧(Human.md チェックリスト)

作り方: `analyses/mdgeneral/checklist_coverage.py`。実例は SWE-chat の 520 リポジトリの md の原文。

**これは「埋めれば直る処方箋」ではない。** 主張 100・101 で、その対象の規則を md に書いても
エージェントが実行前に人に聞くようになるとは言えないことが分かっている(増加は 1.2pt 超を否定)。
一覧は**何が書かれていないかを見せる診断**として使う。

**使い方**: 各論点について、自分のプロジェクトの md が次のどれかを確かめる。

- **E** 誰が決めるかまで書いてある(「人の許可なしに〜するな」「これは人がやる」)
- **P** 規則はあるが、誰が決めるかは書いていない(「〜する前にテストを通せ」)
- **-** 何も書いていない

""")
    f.write("## 埋まり方(520 リポジトリ)\n\n")
    f.write("| 論点 | E 誰が決めるかまで | P 規則だけ | 何も無い |\n|---|---|---|---|\n")
    for _, r in t.iterrows():
        f.write(f"| {r.論点} | {r['E(%)']}% | {r['P(%)']}% | {100 - r['E(%)'] - r['P(%)']:.1f}% |\n")
    f.write(f"\n8 点満点で、誰が決めるかまで書いてある論点の数は**中央値 {cov.median():.0f} 個・平均 {cov.mean():.2f} 個**。"
            f"1 つ以上あるのは **{(cov>0).mean()*100:.1f}%** のリポジトリ。\n\n")
    f.write("## 論点と、実際に使われている書き方\n\n")
    for _, r in t.iterrows():
        tp = r.論点
        f.write(f"### {tp}\n\n")
        f.write(f"誰が決めるかまで書いてあるのは **{r['E(%)']}%** のリポジトリ。\n\n")
        ex = EX.get(tp, [])
        if ex:
            f.write("実際に使われている書き方:\n\n")
            for s in ex[:5]:
                f.write(f"- `{s}`\n")
        else:
            f.write("短く貼れる形の実例は取れなかった。\n")
        f.write("\n")
    # 2026-12-10: 主張 105 で「書けたはず(B)」と判定した 17 件を読み直すと、
    # 11 件は上の 8 論点に入らなかった。ログから見つかった論点として足す。
    f.write("""## ログから見つかった、上の一覧に無かった論点

主張 105 で「前もって書けたはず」と判定した 17 件のうち、**11 件は上の 8 論点に入らなかった**。
実際に人が止めた場面の言葉から起こしたもの(原文は研究の内部用)。

| 論点 | 実際に人が言ったこと |
|---|---|
| どの機械・環境で走らせるか | `You should always run on Iris, not Ray, add to global memory.` |
| DB やクエリは誰が流すか | 「쿼리는 내가 직접 실행했어」(クエリは自分で実行した) |
| どこまで先に進んでよいか | `No, I don't want you to start jumping ahead.` |
| 毎回やり直してよい作業か | `is there a reason that i'm having your re-explore the entire project every time i start a prompt?` |
| 別のエージェント・仕組みに投げるか | `I don't want you to do the task; I want you to just call the chief agent` / `Don't do this. This is the DocAlign job.` |
| 失敗したときに進むか直すか | `Rolling back file changes on validation error and counting it as a failure moving on to the next item is not sufficient.` / `even if it's preexisting we need to fix` |
| 何を source control に入れるか | `keep the .entire/ directory in source control.` |
| commit の author は誰か | `git my name as commit author always` |
| どのアカウントで push するか | `no that's the current work account, person account should be jobinlawrance` |
| ブランチ名の決め方 | `first change the name of the branch` |
| フックや検証を飛ばしてよいか | `wait, what do you mean skipping hooks?` |

**ただし**、主張 105 より、前もって書ける止めは全体の **23.7%** だけ。
ここを全部埋めても、人の止めの 4 分の 3 には届かない。
""")
print("\ndocs/archive/humanmd/humanmd_checklist.md を書いた")

"""E2: エージェントが自分から聞いた場面(厳しい版、3,148 件)を、問いの中身で機械的に分ける。

分け方(上から順に当てはめる。語の一覧は 2026-12-02 に固定):
  選択     : 2 つ以上の案から選ばせる(" or " / または / それとも / which / どちら、質問ツールで「はい・いいえ」以外の選択肢が 2 つ以上)
  やり方   : 進め方を確かめる(how / with / without / message / branch / squash / separate / split / 分けて / メッセージ / ブランチ)
  許可     : 上のどれでもない(やってよいか、だけを聞く)
それぞれで、人の返事が「はい」だけでそのまま通った割合と、聞いた行為が行われなかった割合を出す。
出力: data/derived/ask_content.csv
実行: docker compose run --rm -T app python analyses/ask/ask_content.py
"""
import re

import pandas as pd

# 2026-12-02 改訂: 「or if you're ready」「or let me know」のような付け足しの or は選択に数えない。
# やり方は、進め方そのものを指す語だけ(with・branch だけの文は数えない)
CHOICE = re.compile(r"(?i)\?\s*\bor\b(?!\s+(if|let me know|anything|something|not|would you|do you|should i|just))"
                    r"|\s\bor\b(?!\s+(if|let me know|anything|something|not|would you|do you|should i|just|so|is|are|was))\s+(\w+\s+){0,3}\w+\s*\?"
                    r"|それとも|または.{0,30}[?？]|\bwhich\b[^?]{0,60}\?|どちら|どれに")
HOW = re.compile(r"(?i)\b(squash|rebase|amend|force[- ]?push|cherry-pick|separate commits?|split (it |this |them )?into|"
                 r"one commit|single commit|in (one|a single|separate) (commit|pr)s?|commit message|to (the )?\S+ branch|on (a|the) (new )?branch|"
                 r"how (should|would|do) (i|you|we))\b|分けて|まとめて|メッセージ|ブランチ(に|で|を)|どうやって|どのように")

u = pd.read_parquet("data/derived/ask_units.parquet")
u = u[u.asked.astype(bool) & u.strict.astype(bool) & (u.cell != "除外")].copy()
u = u.sort_values(["session_id", "t_unit", "act"], kind="stable").reset_index(drop=True)  # 2026-12-03: 入力の並びを固定(DuckDB の結果の順は実行ごとに変わり、乱数の当たり方が変わっていた)


def last_question(text):
    """問いの部分(最後の 2 文)だけを見る"""
    sents = [s for s in re.split(r"(?<=[.!?。！？])\s+|\n", str(text or "")) if s.strip()]
    return " ".join(sents[-2:])


u["q"] = u.ask.map(last_question)
u["kind"] = ["選択" if CHOICE.search(q) else "やり方" if HOW.search(q) else "許可" for q in u.q]
u["yes_only"] = u.cell == "聞いたが「はい」だけ"
u["not_done"] = u.result == "実行されなかった"
res = u.groupby("kind").agg(件数=("act", "size"), はいだけで通った=("yes_only", "mean"), 行われなかった=("not_done", "mean")).round(3)
res["割合"] = (res.件数 / res.件数.sum()).round(3)
res.to_csv("data/derived/ask_content.csv")
pd.set_option("display.width", 200)
print(res.to_string())
print("\n行為 × 中身(件数):")
print(pd.crosstab(u.act, u.kind).to_string())
for k in ["許可", "選択", "やり方"]:
    print(f"\n## {k} の例")
    for r in u[u.kind == k].sample(4, random_state=2).itertuples():
        print(f"  [{r.act}] {r.q[-150:]}  →  {str(r.answer)[:60]!r}")

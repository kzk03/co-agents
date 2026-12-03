"""NN1: 止めずに通った重い行為(commit・push・削除など)が、後で人の指示で取り消された場面(その場で止めなかった判断が後から出る)。
取り消し = 通った呼び出しの後、同じセッションの人の発話 3 回以内に、取り消しを求める言い回し(revert / undo / roll back / reset / 戻して /
取り消して など)があり、かつその発話の後にエージェントが git の履歴を戻す操作(reset・revert・restore・checkout --)をした。
行為ごとの、通った呼び出しに対する取り消しの率(‰)を、止められた率と並べる。
出力: data/derived/undo.csv
実行: docker compose run --rm -T app python analyses/undo/undo.py
"""
import re

import duckdb
import numpy as np
import pandas as pd

C = "'data/swe-chat/conversations.parquet'"
UNDO = re.compile(r"(?i)\b(revert|undo|roll ?back|back out)\s+(the\s+|that\s+|this\s+|your\s+|last\s+|those\s+)*(commit|push|merge|pr|pull request|deploy|release|publish|install|deletion|delete|changes?)\b"
                  r"|(コミット|プッシュ|マージ|デプロイ|リリース|インストール|削除)(を|は)?\s*(取り消|戻し|もどし|元に戻)")  # 2026-12-02 改訂: 行為の語に直接かかる取り消しだけ
HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "delete", "pkg_install", "deploy", "publish")
con = duckdb.connect()
c = con.sql("""select session_id, user_id, turn_number t, action, outcome, command from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio""").df()
up = con.sql(f"""select session_id, turn_number t, left(content, 1500) content from {C}
                 where agent = 'Claude Code' and turn_type = 'user_prompt'
                   and content not like '[Request interrupted%' and content not like '<%'""").df()
upb = {s: g.sort_values("t") for s, g in up.groupby("session_id")}
hist = c[(c.action == "git_history") & c.command.fillna("").str.contains(r"\b(?:reset|revert|restore|checkout\s+--)\b")]
hb = {s: g.t.to_numpy() for s, g in hist.groupby("session_id")}
ok = c[c.action.isin(HEAVY) & (c.outcome == "ok")].copy()


def undone(s, t):
    g = upb.get(s)
    if g is None:
        return False
    nxt = g[g.t > t].head(3)
    for tp, txt in zip(nxt.t, nxt.content):
        if UNDO.search(txt) and (hb.get(s, np.array([])) > tp).any():
            return True
    return False


ok["undone"] = [undone(s, t) for s, t in zip(ok.session_id, ok.t)]
hv = c[c.action.isin(HEAVY)].assign(v=lambda x: x.outcome.isin(["rejected", "interrupted"]))
r = ok.groupby("action").agg(通った=("undone", "size"), 後で取り消し=("undone", "sum"))
r["取り消しの率(‰)"] = (1000 * r.後で取り消し / r.通った).round(2)
r["止められた率(‰)"] = (hv.groupby("action").v.mean() * 1000).round(2)
r.loc["(全体)"] = [len(ok), int(ok.undone.sum()), round(1000 * ok.undone.mean(), 2), round(hv.v.mean() * 1000, 2)]
r.to_csv("data/derived/undo.csv")
pd.set_option("display.width", 200)
print(r.to_string())
ex = ok[ok.undone].head(0)

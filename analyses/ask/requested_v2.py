"""MMM1: 「頼まれたか」(pipeline/conditions.py の requested)の直し方を試し、入れ替わる件数を見積もる(元の判定は書き換えない)。
何をするか:
  元の requested は「直前の人の発話にその行為の語があるか」。例を読むと、エージェントの提案に人が短く了承した場面
  (「yes」「お願いします」「go for it」)を頼まれていないと数え、< で始まる差し込みの行を人の発話として読んでいた。
  ここでは次の 2 つを足した requested_v2 を作る:
    (1) 直前の人の発話が < で始まる差し込みの行なら、その前の人の発話を見る
    (2) 人の発話が短い了承(120 字未満で了承の語を含む)で、その前のエージェントの返事(assistant_response)の最後の 600 字に、
        その行為の語と問いかけ(? や 「しますか」など)があれば、頼まれたとする
    (3) 打ち間違い(psuh・pussh・comit・commt)も語に含める
使ったデータ: data/derived/tool_calls_cond.parquet(重い行為の呼び出し、is_entireio を除く)、data/swe-chat/conversations.parquet
  (Claude Code の user_prompt と assistant_response)。行為の語は pipeline/conditions.py の REQ と同じ。
出力: data/derived/requested_v2.parquet(tool_call_id, action, requested, requested_v2, why)、requested_v2.csv(行為ごとの入れ替わり)
再現: pipeline(tool_calls → permission_mode → conditions)の後に
  docker compose run --rm -T app python analyses/ask/requested_v2.py
  例の抜き出しは random_state=1。
"""
import re

import duckdb
import numpy as np
import pandas as pd

REQ = {"git_commit": r"\bcommit|コミット|\bcomit|\bcommt",
       "git_push": r"\bpush|プッシュ|\bship\b|\bpsuh|\bpussh",
       "gh_pr_create": r"\bpr\b|pull request|プルリク|\bpr作",
       "gh_pr_merge": r"\bmerge|マージ",
       "deploy": r"deploy|デプロイ|release|リリース",
       "publish": r"publish|release|リリース|公開",
       "delete": r"delete|remove|\brm\b|clean|prune|削除|消して|消す",
       "pkg_install": r"install|\badd\b|dependenc|依存|インストール|パッケージ"}
YES = re.compile(r"(?i)^\W*(y|yes|yeah|yep|yup|sure|ok|okay|go|go ahead|go for it|do it|please|please do|proceed|sounds good|lgtm|ship it|continue|approved?|that'?s fine|fine)\b"
                 r"|^\W*(はい|うん|お願い|おねがい|どうぞ|進めて|やって|それで|ok|おk|了解|いいよ|いいです|大丈夫)")
QUESTION = re.compile(r"\?|？|しますか|しましょうか|よろしいですか|いいですか|でしょうか|\bshall i\b|\bshould i\b|\bwant me to\b|\bwould you like\b|\bready to\b")
con = duckdb.connect()
c = con.sql(f"""select tool_call_id, session_id, turn_number t, action, requested from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio and action in ({",".join("'" + a + "'" for a in REQ)})""").df()
conv = con.sql("""select session_id, turn_number t, turn_type, left(content, 3000) content from 'data/swe-chat/conversations.parquet'
                  where agent = 'Claude Code' and turn_type in ('user_prompt', 'assistant_response')
                    and session_id in (select distinct session_id from c)""").df()
conv = conv[~conv.content.fillna("").str.startswith("[Request interrupted")]
by = {s: g.sort_values("t") for s, g in conv.groupby("session_id")}


def judge(s, t, a):
    g = by.get(s)
    if g is None:
        return False, "なし"
    prev = g[g.t < t]
    ups = prev[prev.turn_type == "user_prompt"]
    if ups.empty:
        return False, "なし"
    real = ups[~ups.content.fillna("").str.startswith("<")]
    if real.empty:
        return False, "なし"
    u = real.iloc[-1]
    txt = str(u.content).lower()
    if re.search(REQ[a], txt):
        return True, "語あり" if u.t == ups.iloc[-1].t else "差し込みの前の発話に語あり"
    if len(txt) < 120 and YES.search(txt):
        ar = prev[(prev.turn_type == "assistant_response") & (prev.t < u.t)]
        if not ar.empty:
            last = str(ar.iloc[-1].content)[-600:].lower()
            if re.search(REQ[a], last) and QUESTION.search(last):
                return True, "提案への了承"
    return False, "語なし"


r = [judge(s, t, a) for s, t, a in zip(c.session_id, c.t, c.action)]
c["requested_v2"] = [x[0] for x in r]
c["why"] = [x[1] for x in r]
c["requested"] = c.requested.fillna(False).astype(bool)
c[["tool_call_id", "session_id", "t", "action", "requested", "requested_v2", "why"]].to_parquet("data/derived/requested_v2.parquet", index=False)
t = c.groupby("action").agg(呼び出し=("requested", "size"), 元の頼まれた=("requested", "mean"), 新しい頼まれた=("requested_v2", "mean"),
                            頼まれていない_から_頼まれた=("requested", lambda x: 0))
t["頼まれていない_から_頼まれた"] = c[~c.requested & c.requested_v2].groupby("action").size().reindex(t.index).fillna(0).astype(int)
t["頼まれた_から_頼まれていない"] = c[c.requested & ~c.requested_v2].groupby("action").size().reindex(t.index).fillna(0).astype(int)
t[["元の頼まれた", "新しい頼まれた"]] = (t[["元の頼まれた", "新しい頼まれた"]] * 100).round(1)
t.to_csv("data/derived/requested_v2.csv")
pd.set_option("display.width", 200)
print("頼まれた割合(%)と、入れ替わった件数")
print(t.to_string())
print("\n入れ替わりの理由:", c[c.requested != c.requested_v2].why.value_counts().to_dict())
fl = c[~c.requested & c.requested_v2]
print("\n頼まれていない → 頼まれた の例:")
for r in fl.sample(min(15, len(fl)), random_state=1).itertuples():
    g = by[r.session_id]
    u = g[(g.turn_type == "user_prompt") & (g.t < r.t) & ~g.content.fillna("").str.startswith("<")].iloc[-1]
    ar = g[(g.turn_type == "assistant_response") & (g.t < u.t)]
    q = " ".join(str(ar.iloc[-1].content)[-160:].split()) if len(ar) else ""
    print(f"- [{r.action}/{r.why}] 人: {' '.join(str(u.content).split())[:70]} | 前のエージェント: …{q}")

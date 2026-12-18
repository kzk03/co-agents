"""主張 255 の続き:コマンドの規則(X instead of Y)が足された後に、エージェントが Y を使った場面で、人は止めたか(2026-12-15、トラック 2)。

背景: 規則の後はほぼ X が使われる(98%)。残りの Y の呼び出しで、人が却下・中断したか、そのまま通ったか、直後に X へ直したかを見る。
  書かれた規則が破られたときに人が見張っているか(RQ3:md に書いた後も人の確認が要るか)の具体例。
何をしたか: comply3.py と同じ区切りの規則で、規則の後・読み込むエージェントの Bash 呼び出しのうち、区切りの先頭が Y のもの(X が当たる区切りは除く)を全部取る。
  各呼び出しの outcome(tool_calls_cond)、同じセッションの次の 3 回の Bash で X を使ったか(エージェントが直した)、を付ける。
  比べ: 同じセッション群の X を使った呼び出しの止め率。
データ: data/derived/storyB_t2_rules・storyB_t2_rule_use_cmd・tool_calls_cond.parquet
出力: data/derived/audit_samples/storyB_t2_rule_y_calls.tsv(全件)
再現: comply3.py の後に docker compose run --rm -T app python analyses/storyB_t2_rules/violations.py
"""
import re

import duckdb
import pandas as pd

U = pd.read_parquet("data/derived/storyB_t2_rule_use_cmd.parquet")
U = U[(U.loads == True) & (U.after == True)]  # noqa: E712
sids = "','".join(U.session_id.unique())
b = duckdb.sql(f"""select session_id, tool_call_id, timestamp, command, outcome from 'data/derived/tool_calls_cond.parquet'
                   where tool_name='Bash' and command is not null and timestamp is not null and session_id in ('{sids}') order by session_id, timestamp""").df()
SEP = re.compile(r"&&|\|\||;|\||\n")
SKIP = re.compile(r"^(?:\s*(?:[A-Z_][A-Z0-9_]*=\S*|sudo|cd\s+\S+|time|nice(?:\s+-n\s*\d+)?|exec)\s+)+")


def heads(c):
    return [s for s in (SKIP.sub("", x.strip()) for x in SEP.split(c)) if s]


def st(s, w):
    return s == w or s.startswith(w + " ")


rows, xs = [], []
for r in U[["rid", "session_id", "X", "Y"]].drop_duplicates().itertuples():
    g = b[b.session_id == r.session_id].reset_index(drop=True)
    for i, c in enumerate(g.command):
        hs = heads(c)
        lab = None
        for s in hs:
            for L, w in sorted([("X", r.X), ("Y", r.Y)], key=lambda t: -len(t[1])):
                if st(s, w):
                    lab = lab or L
                    break
        if lab == "X":
            xs.append(g.outcome[i])
        if lab == "Y":
            nxt = g.command[i + 1:i + 4].tolist()
            fixed = any(any(st(s, r.X) for s in heads(n)) for n in nxt)
            rows.append(dict(rid=r.rid, session_id=r.session_id, X=r.X, Y=r.Y, outcome=g.outcome[i], next_uses_X=fixed, cmd=c[:300].replace("\n", " ")))
V = pd.DataFrame(rows)
V.to_csv("data/derived/audit_samples/storyB_t2_rule_y_calls.tsv", sep="\t", index=False)
xs = pd.Series(xs)
print(f"Y の呼び出し {len(V)}(規則 {V.rid.nunique()}・セッション {V.session_id.nunique()})")
print("outcome:", V.outcome.value_counts().to_dict())
print(f"人が止めた(rejected・interrupted) {V.outcome.isin(['rejected','interrupted']).sum()}・次の 3 回で X に直した {V.next_uses_X.sum()}")
print(f"比べ: X の呼び出し {len(xs)} のうち止め {xs.isin(['rejected','interrupted']).sum()}({xs.isin(['rejected','interrupted']).mean()*1000:.1f}‰)")
print(V.groupby(["X", "Y"]).size().to_string())
for x in V.itertuples():
    print(f"  {x.X} ← {x.Y} | {x.outcome} | 直した {x.next_uses_X} | {x.cmd[:140]}")

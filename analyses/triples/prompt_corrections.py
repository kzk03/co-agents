"""却下を伴わない直し(2026-12-14): エージェントの呼び出しが通った後に人が打った発話で、次の呼び出しが変わった場面を、
言葉と差の突き合わせで取り出す。計画 v3「定義を固める」の確かめ用データ(2)。

なぜ
  止めた場面(却下)だけでは、3 時点の比べ(retention_aba.py)が 25 判断しかない。人は却下せずに、通した後で
  「いや uv で」「release じゃなくて debug」と言うことも多いはず。ただ、発話の前後の呼び出しは作業が進めば必ず違うので、
  差だけでは直しかどうか分からない。**差の要素の名前が人の言葉に出ているもの**(word_diff_anchor2.py の段 1・2)だけを直しとみなす。

定義
  発話: conversations の user_prompt。人が打っていないものを落とす(< # / ``` で始まる・teammate-message・
        [Request interrupted・Caveat・1,000 文字超)。
  前の呼び出し = 同じセッションで発話より前の最後の Bash(エージェント、通ったもの = veto_labels に無い)。
  次の呼び出し = 発話より後の最初の Bash。前後の間に別の発話があれば落とす(merge_asof で最も近いもの同士)。
  対 = 前を「旧の案」、次を「新しい案」とみなし、judgment_sort.py と同じ C(両方の P/S/T、汎用を除く)・R・A を作る。
  条件 C が空、または R も A も空なら落とす。
  直し = R か A の要素の名前(または区切った部分)が発話に単語として出る(word_diff_anchor2.py と同じ規則)。
  セッションのコピーは (user_id, ts, command) で 1 つにまとめる。

出力
  data/derived/prompt_corrections.parquet(judgment_sort の厳しい版と同じ列: session_id・tool_call_id・user_id・repo_id・ts・
  C・R・A・norm_reason・rej_cmd・acc_cmd・anchor)
  data/derived/audit_samples/prompt_corrections.tsv(20 件読む用)

再現手順
  docker compose run --rm -T app python analyses/triples/prompt_corrections.py   (約 10 分)
"""
import re
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "analyses/triples")
from elements import cmd_elements  # noqa: E402

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
GENERIC = {"sleep", "ls", "cat", "echo", "cd", "find", "ps", "seq", "which", "test", "true", "mkdir", "rm", "cp", "mv",
           "kill", "pgrep", "pkill", "open", "date", "touch", "chmod", "export", "source", "printf", "pwd", "env",
           "timeout", "bash", "sh", "zsh", "set", "read", "wait", "exit", "[", "eval", "time", "head", "tail", "grep",
           "lsof", "du", "df", "stat", "file", "diff", "tree", "realpath", "basename", "dirname", "perl", "awk", "sed"}
STOP = {"test", "tests", "run", "build", "file", "files", "main", "this", "that", "with", "from", "into", "only", "just", "should",
        "check", "make", "true", "false", "none", "data", "json", "yaml", "src", "lib", "bin", "tmp", "users", "home", "help",
        "list", "show", "push", "pull", "commit", "status", "update", "name", "path", "type", "code", "user", "config", "output",
        "format", "verbose", "quiet", "force", "all", "dir", "new", "old", "the", "and", "for", "not", "you", "can", "use"}


def els(cmd):
    return {x for x in cmd_elements(cmd) if not (x.startswith("P:") and x[2:] in GENERIC)}


def name(v):
    p = v[2:].split()
    return p[-1].lstrip("-").rstrip("/").split("/")[-1].lower() if p else ""


def word_in(w, txt):
    return re.search(r"(?<![\w.-])" + re.escape(w) + r"(?![\w-])", txt) is not None


def anchor(txt, R, A):
    txt = txt.lower()
    out = []
    for side, S in (("旧", R), ("新", A)):
        for v in S:
            n = name(v)
            parts = [n] if len(n) >= 3 else []
            parts += [p for p in re.split(r"[-_./=:@]+", n) if len(p) >= 4 and not p.isdigit() and p not in STOP]
            if any(word_in(p, txt) for p in parts):
                out.append(side + v)
    return out


c = con.sql("""select session_id, user_id, repo_id, timestamp as ts, tool_call_id, command
               from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and timestamp is not null and tool_name='Bash' and command is not null""").df()
c["ts"] = pd.to_datetime(c.ts, utc=True).dt.tz_localize(None)
c = c.sort_values("session_id").drop_duplicates(["user_id", "ts", "command"])
rej = con.sql("select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'").df()
c["rejected"] = pd.Series(list(zip(c.session_id, c.tool_call_id)), index=c.index).isin(set(zip(rej.session_id, rej.tool_call_id)))
p = con.sql("""select session_id, timestamp as ts, content from 'data/swe-chat/conversations.parquet'
               where turn_type='user_prompt' and timestamp is not null and content is not null""").df()
p["ts"] = pd.to_datetime(p.ts, utc=True).dt.tz_localize(None)
bad = re.compile(r"^\s*(<|#|/|```|\[Request interrupted|Caveat)")
p = p[~p.content.str.match(bad) & ~p.content.str.contains("teammate-message", regex=False) & (p.content.str.len() <= 1000)]
p = p[p.session_id.isin(set(c.session_id))].drop_duplicates(["session_id", "ts"])
print(f"人が打った発話 {len(p)}・Bash 呼び出し {len(c)}")

c = c.sort_values("ts")
p = p.sort_values("ts").reset_index(drop=True)
p["pid"] = p.index
prev = pd.merge_asof(p, c.rename(columns={"ts": "ts_prev"}), left_on="ts", right_on="ts_prev", by="session_id", direction="backward")
nxt = pd.merge_asof(p[["pid", "session_id", "ts"]], c.rename(columns={"ts": "ts_next"})[["session_id", "ts_next", "tool_call_id", "command"]],
                    left_on="ts", right_on="ts_next", by="session_id", direction="forward", allow_exact_matches=False)
d = prev.merge(nxt.rename(columns={"tool_call_id": "tool_call_id_next", "command": "command_next"}), on=["pid", "session_id", "ts"])
d = d.dropna(subset=["command", "command_next"])
d = d[~d.rejected.astype(bool)]
# 前後の間に別の発話がない(次の呼び出しの直前の発話がこの発話)
pp = pd.merge_asof(d[["pid", "session_id", "ts_next"]].sort_values("ts_next"), p[["session_id", "ts", "pid"]].rename(columns={"pid": "pid_last"}),
                   left_on="ts_next", right_on="ts", by="session_id", direction="backward", allow_exact_matches=False)
d = d.merge(pp[["pid", "pid_last"]], on="pid")
d = d[d.pid == d.pid_last]
print(f"前後の呼び出しがそろう発話 {len(d)}")
rows = []
for r in d.itertuples():
    a, b = els(r.command), els(r.command_next)
    C = {x for x in a & b if x[:2] in ("P:", "S:", "T:")}
    R, A = a - b, b - a
    if not C or not (R or A):
        continue
    an = anchor(r.content, R, A)
    rows.append({"session_id": r.session_id, "tool_call_id": r.tool_call_id_next, "user_id": r.user_id, "repo_id": r.repo_id,
                 "ts": r.ts, "C": sorted(C), "R": sorted(R), "A": sorted(A), "norm_reason": r.content,
                 "rej_cmd": r.command, "acc_cmd": r.command_next, "anchor": an})
x = pd.DataFrame(rows)
print(f"同じ目的で前後が違う {len(x)}・うち言葉と差が突き合う(直し){(x.anchor.map(len) > 0).sum()}")
x = x[x.anchor.map(len) > 0].reset_index(drop=True)
print(f"直し {len(x)}・人 {x.user_id.nunique()}・旧に言葉が当たる {x.anchor.map(lambda L: any(a.startswith('旧') for a in L)).sum()}")
x.to_parquet(f"{OUT}/prompt_corrections.parquet", index=False)
z = x.sample(min(20, len(x)), random_state=0)
pd.DataFrame({"発話": z.norm_reason.map(lambda s: " ".join(s.split())[:180]), "当たった": z.anchor.map(lambda L: " ".join(L)[:100]),
              "前": z.rej_cmd.map(lambda s: " ".join(str(s).split())[:110]), "次": z.acc_cmd.map(lambda s: " ".join(str(s).split())[:110]),
              "判定": ""}).to_csv(f"{OUT}/audit_samples/prompt_corrections.tsv", sep="\t", index=False)

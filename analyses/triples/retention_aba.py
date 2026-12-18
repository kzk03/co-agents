"""人の選んだやり方の保持を「前 → 同じセッションの残り → 後のセッション」の 3 時点で見る(2026-12-14)。

なぜ
  主張 191 は「同じセッション < 後のセッション」だけで、止める前の水準と比べていない。
  前の水準まで戻るなら「人の直しは会話の中でだけ効き、セッションの境目で消える」と言える。
  止めた呼び出しの直前は旧を選んだ場面に偏る(平均への回帰)ので、**前のセッション**の最後の 3 場面を主な基準にする。

定義
  対象: judgment_sort.py の厳しい版(triples_judgment_sort_strict.parquet)。同じ目的の場面・旧の定義も同じ。
  前(前のセッション)= 止めより前に始まった別のセッションの、同じ目的の場面の最後の 3 つ
  前(同じセッション)= 同じセッションで止めより前の最後の 3 つ(回帰の偏りがある参考値)
  同じセッションの残り・後のセッション = judgment_sort.py の最初の 3 場面
  区間は人を単位の bootstrap 2,000 回・seed 0。

再現手順
  docker compose run --rm -T app python analyses/triples/judgment_sort.py   (前提)
  docker compose run --rm -T app python analyses/triples/retention_aba.py
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
from elements import cmd_elements  # noqa: E402

GENERIC = {"sleep", "ls", "cat", "echo", "cd", "find", "ps", "seq", "which", "test", "true", "mkdir", "rm", "cp", "mv",
           "kill", "pgrep", "pkill", "open", "date", "touch", "chmod", "export", "source", "printf", "pwd", "env",
           "timeout", "bash", "sh", "zsh", "set", "read", "wait", "exit", "[", "eval", "time", "head", "tail", "grep",
           "lsof", "du", "df", "stat", "file", "diff", "tree", "realpath", "basename", "dirname", "perl", "awk", "sed"}
WIDE = {"S:git commit", "S:git add", "S:git log", "S:git status", "S:git diff", "S:git push", "F:git -m", "F:git --oneline",
        "F:git -v", "F:gh --json", "F:gh --jq", "F:python -c", "F:python -m"}


def els(cmd):
    return {x for x in cmd_elements(cmd) if not (x.startswith("P:") and x[2:] in GENERIC)}


st = pd.read_parquet("data/derived/triples_judgment_sort_strict.parquet")
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
c = con.sql("""select session_id, user_id, repo_id, timestamp as ts, tool_call_id, command from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and timestamp is not null and tool_name='Bash'""").df()
c["ts"] = pd.to_datetime(c.ts, utc=True).dt.tz_localize(None)
c = c[pd.Series(list(zip(c.user_id, c.repo_id)), index=c.index).isin(set(zip(st.user_id, st.repo_id)))]
c = c.sort_values("session_id").drop_duplicates(["user_id", "ts", "command"]).sort_values("ts")
c["E"] = c.command.map(els)
B = {k: g for k, g in c.groupby(["user_id", "repo_id"])}
pre_s, pre_o = [], []
for r in st.itertuples():
    C, R, A = set(r.C), {x for x in r.R if x not in WIDE}, set(r.A)
    g = B[(r.user_id, r.repo_id)]
    m = g[g.E.map(lambda x: C <= x and bool(x & (R | A))) & (g.ts < r.ts)]
    f = lambda w: float(w.E.map(lambda x: bool(x & R) and not (x & A)).mean()) if len(w) else np.nan  # noqa: E731
    pre_s.append(f(m[m.session_id == r.session_id].tail(3)))
    pre_o.append(f(m[m.session_id != r.session_id].tail(3)))
st["pre_same"], st["pre_other"] = pre_s, pre_o
st.to_parquet("data/derived/triples_retention_aba.parquet", index=False)
rng = np.random.default_rng(0)


def boot(b, f):
    us = b.user_id.unique()
    IX = {u: np.flatnonzero(b.user_id.values == u) for u in us}
    v = [f(b.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])]) for _ in range(2000)]
    return f"{f(b)*100:+.1f}pt [{np.percentile(v, 2.5)*100:+.1f}, {np.percentile(v, 97.5)*100:+.1f}]・MDE {2.8*np.std(v)*100:.1f}pt"


for nm, col in [("前のセッション", "pre_other"), ("同じセッションで止めより前(回帰の偏りあり)", "pre_same")]:
    b = st.dropna(subset=[col, "same_oldshare", "later_oldshare"]).reset_index(drop=True)
    print(f"[3 時点すべて・基準 {nm}] {len(b)} 判断・人 {b.user_id.nunique()}: 前 {b[col].mean():.1%} → 同じセッションの残り {b.same_oldshare.mean():.1%} → 後のセッション {b.later_oldshare.mean():.1%}")
    print(f"   同じ − 前 {boot(b, lambda z: z.same_oldshare.mean() - z[col].mean())}・後 − 前 {boot(b, lambda z: z.later_oldshare.mean() - z[col].mean())}")
for nm, a, bb in [("前のセッション → 後のセッション", "pre_other", "later_oldshare"), ("同じセッションの前 → 残り", "pre_same", "same_oldshare")]:
    b = st.dropna(subset=[a, bb]).reset_index(drop=True)
    print(f"[2 時点 {nm}] {len(b)}・人 {b.user_id.nunique()}: {b[a].mean():.1%} → {b[bb].mean():.1%}・{boot(b, lambda z: z[bb].mean() - z[a].mean())}")

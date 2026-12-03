"""FFF4: FFF3 を広げる。セッションに読み込まれた中身(attachment・system_injected)に具体的な禁止が書いてあると、エージェントのコマンドは従うか。
規則ごとに(コマンドの文で守ったか分かるもの、2026-12-02 に固定):
  禁止あり = 読み込まれた中身で、言及の語の前後(前 120 字・後 60 字)に打ち消しの語がある
  破った   = 対象の行為のエージェントのコマンドに、禁止された形がある
禁止が読み込まれた後の呼び出し と、禁止が読み込まれていないセッションの呼び出しで、破る割合を比べる。同じ人の中(両方ある人)でも比べる。
出力: data/derived/rule_file_compliance.csv
実行: docker compose run --rm -T app python analyses/carry/rule_file_compliance.py
"""
import re
import warnings

import duckdb
import numpy as np
import pandas as pd
import sys
sys.path.insert(0, "lib")
from ban_detect import banned as _banned  # noqa: E402  2026-12-02 改訂の禁止の判定

warnings.filterwarnings("ignore")
NEG = re.compile(r"(?i)\b(don.?t|do not|dont|no|not|never|without|remove|omit|exclude|avoid|instead|only)\b|いらない|不要|しない|入れない|禁止|含めない|使わない|ではなく")
R = {  # 名前: (読み込まれた中身の言及, 禁止された形, 対象の行為)
    "共著者表記": (r"(?i)co-?authored?", r"(?i)co-authored-by|generated with \[?claude", ("git_commit",)),
    "git add -A・.": (r"(?i)git add (-A|--all|\.)", r"git add\s+(-A|--all|\.)(\s|$|&|;)", ("git_add", "git_commit")),
    "--no-verify": (r"(?i)--no-verify", r"--no-verify", ("git_commit", "git_push")),
    "force push": (r"(?i)force[- ]push|push --force|push -f\b", r"--force\b|\s-f\b", ("git_push",)),
    "npm": (r"(?i)\b(pnpm|bun|yarn)\b[^\n]{0,60}\bnpm\b|\bnpm\b[^\n]{0,60}\b(pnpm|bun|yarn)\b", r"(^|[;&|]\s*|\s)npm\s+(i|install|run|ci|test|add)\b", ("pkg_install", "run", "test_build")),
    "pip": (r"(?i)\buv\b[^\n]{0,60}\bpip\b|\bpip\b[^\n]{0,60}\buv\b", r"(^|[;&|]\s*|\s)(pip3?|python3? -m pip)\s+install\b", ("pkg_install",)),
}
con = duckdb.connect()
ctx = con.sql("""select session_id, turn_number t, content from 'data/swe-chat/conversations.parquet'
                 where agent = 'Claude Code' and turn_type in ('attachment', 'system_injected')
                   and regexp_matches(content, '(?i)co-?author|git add|no-verify|force|npm|pip')""").df()
c = con.sql("""select user_id, session_id, turn_number t, action, command from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and command is not null""").df()
rows = []
for name, (say, bad, acts) in R.items():
    sr = re.compile(say)

    def banned(t):
        return _banned(t, sr)

    b = ctx[ctx.content.str.contains(say, regex=True)]
    b = b[b.content.map(banned)].groupby("session_id").t.min()
    cc = c[c.action.isin(acts)].copy()
    cc["bad"] = cc.command.str.contains(bad, regex=True)
    cc["ban"] = cc.session_id.map(b)
    on = cc[cc.ban.notna() & (cc.t > cc.ban)]
    off = cc[~cc.session_id.isin(b.index)]
    w = pd.concat([on.assign(k=True), off.assign(k=False)]).groupby(["user_id", "k"]).bad.mean().unstack().dropna()
    d = (w[True] - w[False]) * 100 if len(w) else pd.Series(dtype=float)
    rng = np.random.default_rng(93)
    bs = [d.sample(len(d), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)] if len(d) >= 3 else [np.nan]
    rows.append(dict(規則=name, 禁止のセッション=b.size, 禁止あり_呼び出し=len(on), 禁止あり_破る=round(on.bad.mean() * 100, 1) if len(on) else np.nan,
                     禁止なし_破る=round(off.bad.mean() * 100, 1), 両方ある人=len(d), 人の中の差=round(d.mean(), 1) if len(d) else np.nan,
                     下限=round(np.nanpercentile(bs, 2.5), 1), 上限=round(np.nanpercentile(bs, 97.5), 1)))
res = pd.DataFrame(rows)
res.to_csv("data/derived/rule_file_compliance.csv", index=False)
pd.set_option("display.width", 220)
print("読み込まれた中身に禁止がある場合とない場合の、エージェントのコマンドが禁止された形になる割合(%)")
print(res.to_string(index=False))

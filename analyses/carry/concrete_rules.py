"""FFF2: 具体的な規則(コマンドの文で守ったか分かるもの)は、言われた後のセッションまで持ち越されるか。FFF1 を広げる。
規則ごとに:
  言った  = 人の発話か止めの理由の文に、言及の語 と 打ち消し・指定の語 の両方がある(2026-12-02 に固定)
  守れていない = エージェントのコマンドの文に、禁止された形がある(対象の行為の呼び出しの中での割合)
人ごとに最初に言った時刻で分け、前と後のセッション(言ったセッション自体は除く)の「守れていない」割合を比べる。
対照: 言っていない人を、その人のセッションの真ん中で前後に分けたときの変化。
出力: data/derived/concrete_rules.csv
実行: docker compose run --rm -T app python analyses/carry/concrete_rules.py
"""
import warnings

import duckdb
import numpy as np
import pandas as pd

NEG = r"(?i)\b(don.?t|do not|dont|no|not|never|stop|avoid|instead|without|remove)\b|いらない|不要|しないで|使わない|使うな|やめて|ではなく|じゃなくて|代わりに"
R = {  # 名前: (言及, 禁止された形, 対象の行為)
    "共著者表記": (r"(?i)co-?author|coauthored|共著|generated with claude", r"(?i)co-authored-by|generated with \[?claude", ("git_commit",)),
    "git add -A・.": (r"(?i)git add (-a|--all|\.)|add -a\b|add all|全部.*add|add\s*\.", r"git add\s+(-A|--all|\.)(\s|$|&|;)", ("git_add", "git_commit")),
    "--no-verify": (r"(?i)no-verify|skip (the )?hooks?|pre-commit hook", r"--no-verify|\s-n\s", ("git_commit", "git_push")),
    "npm(ほかのパッケージ管理を使え)": (r"(?i)\b(pnpm|bun|yarn)\b", r"(^|[;&|]\s*|\s)npm\s+(i|install|run|ci|test|add)\b", ("pkg_install", "run", "test_build")),
    "pip(uv を使え)": (r"(?i)\buv\b", r"(^|[;&|]\s*|\s)(pip3?|python3? -m pip)\s+install\b", ("pkg_install",)),
    "force push": (r"(?i)force[- ]?push|push (-f|--force)", r"--force\b|\s-f\b", ("git_push",)),
}
warnings.filterwarnings("ignore")
con = duckdb.connect()
c = con.sql("""select user_id, session_id, timestamp ts, action, command from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and command is not null""").df()
up = con.sql("""select c.session_id, c.timestamp ts, s.user_id, c.content from 'data/swe-chat/conversations.parquet' c
                join (select distinct session_id, user_id from 'data/derived/tool_calls_cond.parquet' where not is_entireio) s using (session_id)
                where c.agent = 'Claude Code' and c.turn_type = 'user_prompt' and c.content not like '<%' and length(c.content) < 3000""").df()
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & v.reason_text.notna()][["session_id", "ts", "user_id", "reason_text"]].rename(columns={"reason_text": "content"})
txt = pd.concat([up, v], ignore_index=True)
neg = txt.content.str.contains(NEG, regex=True)
rows = []
for name, (say, bad, acts) in R.items():
    cc = c[c.action.isin(acts)].copy()
    cc["bad"] = cc.command.str.contains(bad, regex=True)
    sd = txt[neg & txt.content.str.contains(say, regex=True)].sort_values("ts")
    first = sd.groupby("user_id").agg(s0=("session_id", "first"), t0=("ts", "first"))
    diffs = []
    for u, (s0, t0) in first.iterrows():
        cu = cc[(cc.user_id == u) & (cc.session_id != s0)]
        b, a = cu[cu.ts < t0], cu[cu.ts > t0]
        if len(b) >= 2 and len(a) >= 2 and b.bad.mean() > 0:  # 前に 1 回以上破っていた人(下がる余地がある人)
            diffs.append((b.bad.mean() * 100, a.bad.mean() * 100))
    ctl = []
    for u, cu in cc[~cc.user_id.isin(first.index)].groupby("user_id"):
        ss = cu.groupby("session_id").ts.min().sort_values()
        if len(ss) < 4:
            continue
        cut = ss.iloc[len(ss) // 2]
        b, a = cu[cu.ts < cut], cu[cu.ts >= cut]
        if len(b) >= 2 and len(a) >= 2 and b.bad.mean() > 0:
            ctl.append((a.bad.mean() - b.bad.mean()) * 100)
    d = pd.DataFrame(diffs, columns=["前", "後"])
    rng = np.random.default_rng(81)
    dd = d.後 - d.前
    bs = [dd.sample(len(dd), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)] if len(dd) >= 3 else [np.nan]
    ctl = pd.Series(ctl, dtype=float)
    rows.append(dict(規則=name, 言った人=len(first), 比べた人=len(d), 前=round(d.前.mean(), 1), 後=round(d.後.mean(), 1), 差=round(dd.mean(), 1),
                     下限=round(np.nanpercentile(bs, 2.5), 1), 上限=round(np.nanpercentile(bs, 97.5), 1),
                     対照の人=len(ctl), 対照の差=round(ctl.mean(), 1), 全体で破る割合=round(cc.bad.mean() * 100, 1)))
res = pd.DataFrame(rows)
res.to_csv("data/derived/concrete_rules.csv", index=False)
pd.set_option("display.width", 220)
print("具体的な規則を言った前と後のセッションで、エージェントのコマンドが規則を破る割合(%、前に 1 回以上破っていた人、前後とも 2 回以上)")
print(res.to_string(index=False))

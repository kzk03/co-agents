"""J1: commit・push のコマンドの中身(特徴)ごとの止められる率と、繰り返し止める人の止めたコマンドの特徴がそろっているか。

特徴(コマンドの文字列から機械的に):
  commit: 共著者表記(Co-Authored-By・Generated with)/ --no-verify / --amend / -a(全部を自動で含める)/ git add -A・. と一緒
  push  : main・master 宛て / force(--force・-f・--force-with-lease)/ -u(新しいブランチを上げる)/ --no-verify / tag
1. 特徴があるとき・ないときの止められる率(‰)
2. 同じ人が別のセッションで同じ行為を繰り返し止めた場合、止めたコマンドの特徴の組が同じ割合(別の人と組ませた場合と比べる)
出力: data/derived/cmd_features.csv
実行: docker compose run --rm -T app python analyses/repeat/cmd_features.py
"""
import itertools
import re

import duckdb
import numpy as np
import pandas as pd

F = {
    "git_commit": {"共著者表記": r"co-authored-by|generated with", "--no-verify": r"--no-verify", "--amend": r"--amend",
                   "-a(全部含める)": r"commit\s+(-\w*a\w*|--all)\b", "add -A・. と一緒": r"git add\s+(-A|--all|\.)(\s|$|&)"},
    "git_push": {"main・master 宛て": r"\b(main|master)\b", "force": r"--force|\s-f\b|\+\w", "-u(新しいブランチ)": r"\s-u\b|--set-upstream",
                 "--no-verify": r"--no-verify", "tag": r"--tags|\btag\b"},
}
c = duckdb.sql("""select user_id, session_id, action, outcome, command from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and action in ('git_commit','git_push') and command is not null""").df()
c["veto"] = c.outcome.isin(["rejected", "interrupted"]).astype(int)
rows = []
pd.set_option("display.width", 200)
for act, feats in F.items():
    d = c[c.action == act].copy()
    for name, pat in feats.items():
        d[name] = d.command.str.contains(pat, case=False, regex=True)
        on, off = d[d[name]], d[~d[name]]
        rows.append(dict(行為=act.replace("git_", ""), 特徴=name, ありの呼び出し=len(on), あり=1000 * on.veto.mean(),
                         なし=1000 * off.veto.mean(), 倍率=(on.veto.mean() / off.veto.mean()) if off.veto.mean() else np.nan))
    c.loc[d.index, list(feats)] = d[list(feats)]
res = pd.DataFrame(rows).round(2)
res.to_csv("data/derived/cmd_features.csv", index=False)
print("== 1. 特徴ごとの止められる率(‰)")
print(res.to_string(index=False))

# 2. 繰り返し止めた人の、止めたコマンドの特徴の組
rng = np.random.default_rng(7)
for act, feats in F.items():
    v = c[(c.action == act) & (c.veto == 1)].copy()
    v["sig"] = v[list(feats)].fillna(False).astype(bool).apply(lambda r: tuple(r), axis=1)
    same, other = [], []
    for u, g in v.groupby("user_id"):
        ses = g.groupby("session_id").sig.first()
        if len(ses) < 2:
            continue
        pool = v[v.user_id != u].sig.tolist()
        for a, b in itertools.combinations(ses.tolist(), 2):
            same.append(a == b)
            other.append(a == pool[rng.integers(len(pool))])
    print(f"\n== 2. {act}: 繰り返し止めた組 {len(same)}、止めたコマンドの特徴の組が同じ割合: 同じ人 {np.mean(same):.0%}、別の人 {np.mean(other):.0%}")

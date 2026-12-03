"""K1・K2・K3: commit・push の特徴ごとの止められる率を、同じ人の中で比べ直す(人の違いによる混ざりを除く)。

同じ人の、特徴のある呼び出しと無い呼び出しの両方がある人だけを使い、人ごとに「無い」側の率を基準にして
「ある」側の期待値を出す(間接標準化、層 = 人)。倍率 = 実際の止めた件数 ÷ 期待値。区間は人単位のブートストラップ。
K3: 特徴があるとき、エージェントが自分から聞く割合(ask_units の厳しい版)。
出力: data/derived/cmd_features_within.csv
実行: docker compose run --rm -T app python analyses/repeat/cmd_features_within.py
"""
import duckdb
import numpy as np
import pandas as pd

F = {
    "git_commit": {"共著者表記": r"(?i)co-authored-by|generated with", "add -A・. と一緒": r"git add\s+(-A|--all|\.)(\s|$|&)",
                   "--amend": r"--amend"},
    "git_push": {"main・master 宛て": r"\b(main|master)\b", "force": r"--force|\s-f\b|\+\w", "-u(新しいブランチ)": r"\s-u\b|--set-upstream"},
}
c = duckdb.sql("""select user_id, action, outcome, command from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and action in ('git_commit','git_push') and command is not null""").df()
c["veto"] = c.outcome.isin(["rejected", "interrupted"]).astype(int)
rng = np.random.default_rng(8)


def within_ratio(d, f):
    g = d.groupby(["user_id", f]).veto.agg(["sum", "size"]).unstack(f)
    g = g.dropna()  # 両方ある人だけ
    if g.empty:
        return np.nan, 0
    rate_off = g[("sum", False)] / g[("size", False)]
    exp = (g[("size", True)] * rate_off).sum()
    return (g[("sum", True)].sum() / exp if exp > 0 else np.nan), len(g)


rows = []
for act, feats in F.items():
    d = c[c.action == act].copy()
    for name, pat in feats.items():
        d[name] = d.command.str.contains(pat, regex=True)
        r0, nu = within_ratio(d, name)
        users = d.user_id.unique()
        idx = {x: g for x, g in d.groupby("user_id")}
        bs = [within_ratio(pd.concat([idx[x] for x in rng.choice(users, len(users))]), name)[0] for _ in range(300)]
        raw = d[d[name]].veto.mean() / d[~d[name]].veto.mean()
        rows.append(dict(行為=act.replace("git_", ""), 特徴=name, 全体での倍率=round(raw, 2), 同じ人の中での倍率=round(r0, 2),
                         下限=round(np.nanpercentile(bs, 2.5), 2), 上限=round(np.nanpercentile(bs, 97.5), 2), 両方ある人=nu))
res = pd.DataFrame(rows)

# K3: 特徴があるとき、エージェントは聞くか(聞いた場面には呼び出しのコマンドが無いので、聞いた後に実行されたコマンドで代用)
u = pd.read_parquet("data/derived/ask_units.parquet")
u = u[u.strict.astype(bool) & (u.cell != "除外") & u.act.isin(F)]
calls = duckdb.sql("select tool_call_id, command from 'data/derived/tool_calls_cond.parquet'").df()
# 聞かずに実行した場面: その呼び出しのコマンド。聞いた場面: ask の文に特徴の語があるか(粗い)
nu_ = u[~u.asked.astype(bool)].merge(calls, on="tool_call_id", how="left")
k3 = []
for act, feats in F.items():
    a = u[u.asked.astype(bool) & (u.act == act)]
    s = nu_[nu_.act == act]
    for name, pat in feats.items():
        k3.append(dict(行為=act.replace("git_", ""), 特徴=name,
                       聞いた問いの文に特徴の語=round(100 * a.ask.fillna("").str.contains(pat, regex=True).mean(), 1),
                       聞かずに実行した呼び出しに特徴=round(100 * s.command.fillna("").str.contains(pat, regex=True).mean(), 1)))
res = res.merge(pd.DataFrame(k3), on=["行為", "特徴"])
res.to_csv("data/derived/cmd_features_within.csv", index=False)
pd.set_option("display.width", 220)
print(res.to_string(index=False))

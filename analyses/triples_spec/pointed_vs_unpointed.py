"""人が言葉で指した旧要素は、同じ対の指さなかった旧要素より後で戻りにくいか(2026-12-14 深夜、A)。

なぜ
  主張 193 は「人が指した要素」を取り出せることを参照(Claude が読んだ)で確かめた。行動の側からも、取り出したものが
  判断として効いているかを見たい。同じ止めの対の中で、指された旧要素と指されなかった旧要素を比べれば、人・リポジトリ・作業・
  止めた時刻がそろう(対の中の比べ)。指されなかった旧要素は、エージェントがたまたま書き換えた部分(対照)。
定義
  対象: triples_anchor_final.parquet(却下のコマンドの対 485)。旧要素 = R のうち汎用の道具と WIDE(retention_aba.py)を除くもの。
  指した = anchor_old に入る(段 1・2・2b・コード片)。
  後の場面 = 同じ人 × リポジトリの Bash で、止めより後、C をすべて含む(同じ目的)。
    同じセッションの残り と 後のセッション(止めのセッション以外で止めより後に始まった呼び出し)に分け、それぞれ最初の 5 場面。
  結果 = その旧要素が後の場面に出た割合(場面の中の割合、要素ごと)。
  主な比べ: 指した旧と指さなかった旧の両方を持つ対の中の差(対ごとに平均を取り、対の差を人単位 bootstrap 2,000・seed 0)。
  負の対照: 新要素(A)で同じ比べ(指した新 vs 指さなかった新)。指した新は「人が求めたもの」なので出やすくなるはず(正の対照)。
出力
  data/derived/triples_pointed_return.parquet(要素ごと)
再現
  docker compose run --rm -T app python analyses/triples/anchor_final.py   (前提)
  docker compose run --rm -T app python analyses/triples_spec/pointed_vs_unpointed.py
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
from prompt_corrections_lib import els  # noqa: E402

WIDE = {"S:git commit", "S:git add", "S:git log", "S:git status", "S:git diff", "S:git push", "F:git -m", "F:git --oneline",
        "F:git -v", "F:gh --json", "F:gh --jq", "F:python -c", "F:python -m"}
import os
K = int(os.environ.get("K", "5"))
a = pd.read_parquet("data/derived/triples_anchor_final.parquet")
a["ts"] = pd.to_datetime(a.ts, utc=True).dt.tz_localize(None) if a.ts.dt.tz is not None else a.ts
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
c = con.sql("""select session_id, user_id, repo_id, timestamp as ts, command from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and timestamp is not null and tool_name='Bash' and command is not null""").df()
c["ts"] = pd.to_datetime(c.ts, utc=True).dt.tz_localize(None)
c = c[pd.Series(list(zip(c.user_id, c.repo_id)), index=c.index).isin(set(zip(a.user_id, a.repo_id)))]
n0 = len(c)
c = c.sort_values("session_id").drop_duplicates(["user_id", "ts", "command"]).sort_values("ts")
c["E"] = c.command.map(els)
print(f"呼び出し {n0} → 重複除き {len(c)}")
B = {k: g for k, g in c.groupby(["user_id", "repo_id"])}
rows = []
for i, r in a.iterrows():
    C = set(r.C)
    g = B.get((r.user_id, r.repo_id))
    if g is None or not C:
        continue
    m = g[(g.ts > r.ts) & g.E.map(lambda x: C <= x)]
    first = g[g.session_id != r.session_id].groupby("session_id").ts.min()
    later_s = set(first[first > r.ts].index)
    W = {"same": m[m.session_id == r.session_id].head(K), "later": m[m.session_id.isin(later_s)].head(K)}
    for side, S, AN in (("old", r.R, set(r.anchor_old)), ("new", r.A, set(r.anchor_new))):
        for v in S:
            if v in WIDE or v.startswith("P:") and v not in els(v[2:]) and False:
                continue
            if v in WIDE:
                continue
            d = {"pair": i, "user_id": r.user_id, "side": side, "v": v, "pointed": v in AN}
            for w, sc in W.items():
                d[f"{w}_n"] = len(sc)
                d[f"{w}_rate"] = float(sc.E.map(lambda x: v in x).mean()) if len(sc) else np.nan
            rows.append(d)
e = pd.DataFrame(rows)
e.to_parquet("data/derived/triples_pointed_return.parquet", index=False)
rng = np.random.default_rng(0)


def paired(side, w):
    d = e[(e.side == side)].dropna(subset=[f"{w}_rate"])
    t = d.groupby(["pair", "pointed"])[f"{w}_rate"].mean().unstack()
    t = t.dropna()
    if t.empty or True not in t.columns:
        return f"{side}/{w}: 両方を持つ対なし"
    t["user_id"] = e.groupby("pair").user_id.first().loc[t.index]
    t["diff"] = t[True] - t[False]
    us = t.user_id.unique()
    IX = {u: np.flatnonzero(t.user_id.values == u) for u in us}
    v = [t.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])]["diff"].mean() for _ in range(2000)]
    return (f"{side}/{w}: 対 {len(t)}・人 {len(us)}・指した {t[True].mean():.1%} vs 指さない {t[False].mean():.1%}・"
            f"差 {t['diff'].mean()*100:+.1f}pt [{np.percentile(v, 2.5)*100:+.1f}, {np.percentile(v, 97.5)*100:+.1f}]・MDE {2.8*np.std(v)*100:.1f}pt")


print(f"要素 {len(e)}(旧 {(e.side=='old').sum()}・うち指した {((e.side=='old')&e.pointed).sum()}、新 {(e.side=='new').sum()}・うち指した {((e.side=='new')&e.pointed).sum()})")
for side in ["old", "new"]:
    for w in ["same", "later"]:
        print(paired(side, w))
for side in ["old", "new"]:
    for w in ["same", "later"]:
        d = e[(e.side == side)].dropna(subset=[f"{w}_rate"])
        print(f"  [対をそろえない] {side}/{w}: 指した {d[d.pointed][f'{w}_rate'].mean():.1%}(n={d.pointed.sum()}) vs 指さない {d[~d.pointed][f'{w}_rate'].mean():.1%}(n={(~d.pointed).sum()})")

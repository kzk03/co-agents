"""置き換えの判断を「条件 → 選択」として測る(2026-12-14)。対の共通部分が条件、差が選択。

なぜ
  置き換え(substitution_return.py)でも、旧の道具(gh・python・git)は別の用途で使われるので、
  「旧がまた出た」は判断を破ったことにならない。判断は「この目的のときは、こちらの道具」という条件つきの選択。
  却下案と通った案の **共通部分(目的)** を条件、**違う部分(道具)** を選択とみなすと、
  後で同じ目的の場面だけを取り出して、エージェントが旧と新のどちらを選んだかを数えられる。
  例: pnpm exec tsc --noEmit → bun x tsc --noEmit。共通は tsc(型チェックという目的)、選択は pnpm → bun。
  共通部分が無い置き換え(gh pr view → git fetch)は条件が決まらない(その場の判断)として分ける。

定義
  対象: substitution_return.py の置き換えの止め(コマンド)。
  語: コマンドの要素から、サブコマンドと対象(S: の 2 語目・T:)を取り出したもの。フラグは汎用なので使わない。
  条件 = 却下案と通った案の両方にある語(旧・新の道具名そのものは除く)。
  同じ目的の場面 = 同じ人 × リポジトリのエージェントのコマンドで、条件の語をすべて含み、旧か新の道具を使うもの。
  選択が旧 = その場面のプログラムに旧が入る。窓は 前(止めより前)・同じセッションの残り・後のセッション。
  旧を選んだ場面のうち、人がまた止めたもの(veto_labels)も数える。

出力
  data/derived/triples_substitution_cond.parquet

再現手順
  docker compose run --rm -T app python analyses/triples/substitution_conditional.py   (substitution_return.py の後、約 5 分)
"""
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "analyses/triples")
from elements import cmd_elements  # noqa: E402

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")


def words(cmd):
    w = set()
    for x in cmd_elements(cmd):
        if x.startswith("S:"):
            w.add(x.split()[-1])
        elif x.startswith("T:"):
            w.add(x[2:])
    return w


def progs(cmd):
    return {x[2:] for x in cmd_elements(cmd) if x.startswith("P:")}


s = pd.read_parquet(f"{OUT}/triples_substitution.parquet")
s = s[s.kind == "command"]
t = pd.read_parquet(f"{OUT}/triples.parquet").drop_duplicates(["session_id", "tool_call_id"]).set_index(["session_id", "tool_call_id"])
c = con.sql("""select session_id, user_id, repo_id, timestamp as ts, tool_call_id, command
               from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and timestamp is not null and tool_name = 'Bash'""").df()
c["ts"] = pd.to_datetime(c.ts, utc=True).dt.tz_localize(None)
c = c[pd.Series(list(zip(c.user_id, c.repo_id)), index=c.index).isin(set(zip(s.user_id, s.repo_id)))].copy()
c["w"], c["p"] = c.command.map(words), c.command.map(progs)
rej = con.sql("select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'").df()
c["rejected"] = pd.Series(list(zip(c.session_id, c.tool_call_id)), index=c.index).isin(set(zip(rej.session_id, rej.tool_call_id)))
BYU = {k: g for k, g in c.groupby(["user_id", "repo_id"])}

rows = []
for r in s.itertuples():
    tr = t.loc[(r.session_id, r.tool_call_id)]
    old, new = set(r.old), set(r.new)
    cond = (words(tr.rej_cmd) & words(tr.acc_cmd)) - old - new
    d = {"session_id": r.session_id, "user_id": r.user_id, "pair": "/".join(r.old) + "→" + "/".join(r.new),
         "cond": sorted(cond), "reason": r.reason}
    g = BYU.get((r.user_id, r.repo_id))
    if cond and g is not None:
        m = g[g.w.map(lambda w: cond <= w) & g.p.map(lambda p: bool(p & (old | new))) & (g.tool_call_id != r.tool_call_id)]
        first = g.groupby("session_id").ts.min()
        wins = {"pre": m[m.ts < r.ts], "same": m[(m.session_id == r.session_id) & (m.ts > r.ts)],
                "later": m[m.session_id.isin(first[first > r.ts].index)]}
        for k, w in wins.items():
            isold = w.p.map(lambda p: bool(p & old))
            d[f"{k}_n"], d[f"{k}_old"], d[f"{k}_old_rej"] = len(w), int(isold.sum()), int((isold & w.rejected).sum())
    rows.append(d)
a = pd.DataFrame(rows)
a.to_parquet(f"{OUT}/triples_substitution_cond.parquet", index=False)
has = a[a.cond.map(len) > 0]
print(f"置き換え(コマンド){len(a)}・条件(共通の目的)が決まる {len(has)}・決まらない(その場の判断){len(a)-len(has)}")
for k, lab in [("pre", "止めより前"), ("same", "同じセッションの残り"), ("later", "後のセッション")]:
    x = has[has[f"{k}_n"] > 0]
    print(f"  {lab}: 同じ目的の場面がある止め {len(x)}・場面 {int(x[f'{k}_n'].sum())}・旧を選んだ {int(x[f'{k}_old'].sum())}"
          f"({x[f'{k}_old'].sum()/max(x[f'{k}_n'].sum(),1):.1%})・うち人がまた止めた {int(x[f'{k}_old_rej'].sum())}")
print("\n条件が決まった置き換え(同じ目的の場面がどこかにあるもの):")
cols = ["pair", "cond", "reason", "pre_n", "pre_old", "same_n", "same_old", "later_n", "later_old", "later_old_rej"]
y = has[(has[["pre_n", "same_n", "later_n"]].fillna(0).sum(axis=1)) > 0]
print(y[cols].assign(cond=y.cond.map(lambda L: " ".join(L[:3])), reason=y.reason.str[:60]).to_string(max_colwidth=60))

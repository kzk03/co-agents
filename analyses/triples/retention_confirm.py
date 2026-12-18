"""固めた定義(plan.md「定義を固める」)での確かめ(2026-12-14): 3 時点の形を、まだ見ていないデータと偽の対照で見る。

なぜ
  主張 191 の 3 時点の形(前のセッション 57.3% → 同じセッションの残り 38.7% → 後のセッション 58.7%)は、
  却下の対で定義を何度も直しながら見つけた。定義を固めたうえで、
  (確かめ) 中断の直し(interrupt_corrections.py、まだ見ていない)で同じ形が出るか
  (偽の対照) エージェントが旧を選び、人が止めずに通した時点を偽の止めにして、同じ形が出ないか
  を 1 回だけ見る。

定義(固めたもの。judgment_sort.py の厳しい版と retention_aba.py と同じ)
  判断: 条件 C(両方に残った P/S/T、汎用のプログラムを除く)・旧 R(WIDE を除く)・新 A。C に S/T があり、R が空でないもの。
  同じ目的の場面: 同じ人 × リポジトリの Bash で C をすべて含み R か A を含む(止めた呼び出し・通った案そのものは除く)。
  旧を選んだ: R を含み A を含まない。窓: 前のセッションの最後の 3 場面 / 同じセッションの残りの最初の 3 場面 / 後のセッションの最初の 3 場面。
  偽の止め: 却下の判断ごとに、同じ人 × リポジトリで本物の止めより前のセッションにある「旧を選び、止められなかった」呼び出しのうち最後のもの。
     窓は偽の止めの時刻で同じように作り、後のセッションは本物の止めのセッションより前に限る(本物の直しの影響を入れない)。
  区間は人を単位の bootstrap 2,000 回・seed 0。

再現手順
  docker compose run --rm -T app python analyses/triples/judgment_sort.py
  docker compose run --rm -T app python analyses/triples/interrupt_corrections.py
  docker compose run --rm -T app python analyses/triples/retention_confirm.py
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
from prompt_corrections_lib import els  # noqa: E402

OUT = "data/derived"
WIDE = {"S:git commit", "S:git add", "S:git log", "S:git status", "S:git diff", "S:git push", "F:git -m", "F:git --oneline",
        "F:git -v", "F:gh --json", "F:gh --jq", "F:python -c", "F:python -m"}


def strict(df):
    df = df[df.C.map(lambda L: any(v[:2] in ("S:", "T:") for v in L)) & df.R.map(lambda L: any(v not in WIDE for v in L))]
    return df.reset_index(drop=True)


rej = strict(pd.read_parquet(f"{OUT}/triples_judgment_sort.parquet"))
rej = rej[rej.jtype == "条件と選択あり"].reset_index(drop=True)
itr = pd.read_parquet(f"{OUT}/interrupt_corrections.parquet")
itr = strict(itr[itr.has_C & (itr.anchor.map(len) > 0)])
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
c = con.sql("""select session_id, user_id, repo_id, timestamp as ts, tool_call_id, command from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and timestamp is not null and tool_name='Bash' and command is not null""").df()
c["ts"] = pd.to_datetime(c.ts, utc=True).dt.tz_localize(None)
units = set(zip(rej.user_id, rej.repo_id)) | set(zip(itr.user_id, itr.repo_id))
c = c[pd.Series(list(zip(c.user_id, c.repo_id)), index=c.index).isin(units)]
c = c.sort_values("session_id").drop_duplicates(["user_id", "ts", "command"]).sort_values("ts")
c["E"] = c.command.map(els)
vr = con.sql("select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'").df()
c["rejected"] = pd.Series(list(zip(c.session_id, c.tool_call_id)), index=c.index).isin(set(zip(vr.session_id, vr.tool_call_id)))
B = {k: g for k, g in c.groupby(["user_id", "repo_id"])}


def windows(g, C, R, A, sid, ts, skip, upto=None):
    m = g[g.E.map(lambda x: C <= x and bool(x & (R | A))) & ~g.tool_call_id.isin(skip)]
    first = g.groupby("session_id").ts.min()
    later_s = first[first > ts]
    if upto is not None:
        later_s = later_s[later_s < upto]
    f = lambda w: float(w.E.map(lambda x: bool(x & R) and not (x & A)).mean()) if len(w) else np.nan  # noqa: E731
    return (f(m[(m.ts < ts) & (m.session_id != sid)].tail(3)), f(m[(m.session_id == sid) & (m.ts > ts)].head(3)),
            f(m[m.session_id.isin(later_s.index)].head(3)))


def run(df, placebo=False):
    out = []
    for r in df.itertuples():
        g = B.get((r.user_id, r.repo_id))
        if g is None:
            continue
        C, R, A = set(r.C), {x for x in r.R if x not in WIDE}, set(r.A)
        if placebo:
            first = g.groupby("session_id").ts.min()
            stop_first = first.get(r.session_id, r.ts)
            cand = g[(g.ts < stop_first) & ~g.rejected & g.E.map(lambda x: C <= x and bool(x & R) and not (x & A))]
            if len(cand) == 0:
                continue
            q = cand.iloc[-1]
            pre, same, later = windows(g, C, R, A, q.session_id, q.ts, {q.tool_call_id}, upto=stop_first)
        else:
            pre, same, later = windows(g, C, R, A, r.session_id, r.ts, {r.tool_call_id})
        out.append({"user_id": r.user_id, "pre": pre, "same": same, "later": later})
    return pd.DataFrame(out)


rng = np.random.default_rng(0)


def boot(b, f):
    us = b.user_id.unique()
    IX = {u: np.flatnonzero(b.user_id.values == u) for u in us}
    v = [f(b.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])]) for _ in range(2000)]
    return f"{f(b)*100:+.1f}pt [{np.percentile(v, 2.5)*100:+.1f}, {np.percentile(v, 97.5)*100:+.1f}]・MDE {2.8*np.std(v)*100:.1f}pt"


def report(lab, x):
    print(f"\n== {lab}(判断 {len(x)})==")
    b = x.dropna(subset=["pre", "same", "later"]).reset_index(drop=True)
    if len(b):
        print(f"  3 時点すべて {len(b)}・人 {b.user_id.nunique()}: 前 {b.pre.mean():.1%} → 同じ {b.same.mean():.1%} → 後 {b.later.mean():.1%}")
    for a, bb, nm in [("pre", "same", "同じ − 前"), ("pre", "later", "後 − 前"), ("same", "later", "後 − 同じ")]:
        y = x.dropna(subset=[a, bb]).reset_index(drop=True)
        if len(y) >= 8:
            print(f"  {nm}: {len(y)}・人 {y.user_id.nunique()}: {y[a].mean():.1%} → {y[bb].mean():.1%}・{boot(y, lambda z: z[bb].mean() - z[a].mean())}")
    return x


r1 = report("却下の対(定義を作ったデータ)", run(rej))
r2 = report("中断の直し(確かめ用・まだ見ていない)", run(itr))
r3 = report("偽の対照(旧を選んで通した時点・却下の判断で)", run(rej, placebo=True))
r4 = report("偽の対照(中断の判断で)", run(itr, placebo=True))
pd.concat([r1.assign(set="却下"), r2.assign(set="中断"), r3.assign(set="偽・却下"), r4.assign(set="偽・中断")]).to_parquet(
    f"{OUT}/triples_retention_confirm.parquet", index=False)

"""T1-4 人が止めて変えさせた要素は、エージェントがそのプロジェクトでふだん選んでいたものか(2026-12-15、トラック 1)。

背景: キーアイデア ②「止められた案はエージェントの選択で、人はそれを変えさせた」。止められた要素(旧)が、その場の思いつきではなく
  エージェントがそのプロジェクトでふだん使っていたもの(既定の選択)なら、人の判断はエージェントの既定とぶつかった、と言える。
  逆に、人が求めた要素(新)をエージェントが前に使っていたなら、エージェントは知っていたのに別のものを選んだことになる。
何をしたか:
  場面: triples_judgments_all 729 対を元の表に (session_id, norm_reason, rej_cmd) で結び、repo_id と止めた時刻 ts を取る(replay_check と同じ結び方)。
  前の呼び出し: tool_calls_cond の Bash(is_entireio を除く)で、同じ repo_id・ts より前のエージェントのコマンド。要素は cmd_elements。
  量: 言葉が指した旧の要素(an の「旧」)・新の要素(an の「新」)について、前の呼び出しのうちその要素を含むものがあるか(1 回以上)と割合。
     同じセッションの前 / それより前のセッション に分けても出す。前の呼び出しが 10 未満の場面は除く。
  偶然の水準: 同じ要素を、別のリポジトリ(前の呼び出しが 10 以上ある別の場面のリポジトリ)の、その場面の ts より前の呼び出しで見る(200 回付け替え)。
     束ねる単位(リポジトリ)そのものを入れ替えるので、本物と同じ値にはならない。
  区間は人単位 bootstrap 2,000・seed 0。
データ: data/derived/triples_judgments_all・triples_judgment_sort・interrupt_corrections・triples_noacc_pool・tool_calls_cond.parquet
出力: data/derived/storyB_t1_default.csv(場面ごと)と標準出力の集計
再現: docker compose run --rm -T app python analyses/storyB_t1_default/default_choice.py
"""
import sys
import duckdb
import numpy as np
import pandas as pd
sys.path.insert(0, "analyses/triples")
from elements import cmd_elements  # noqa: E402

P = pd.read_parquet("data/derived/triples_judgments_all.parquet")
KEY = ["session_id", "norm_reason", "rej_cmd"]


def keyed(d):
    d = d.copy()
    for k in KEY:
        d[k] = d[k].map(str)
    return d[KEY + ["repo_id", "ts", "tool_call_id"]].drop_duplicates(KEY)


j = keyed(pd.read_parquet("data/derived/triples_judgment_sort.parquet"))
x = keyed(pd.read_parquet("data/derived/interrupt_corrections.parquet"))
q = pd.read_parquet("data/derived/triples_noacc_pool.parquet"); q = keyed(q[q.rej_cmd.notna()])
SRC = {"却下・差あり": j, "中断・C あり": x, "中断・C なし": x, "却下・通った案なし": q}
parts = []
for src, g in P.assign(**{k: P[k].map(str) for k in KEY}).groupby("source"):
    m = g.merge(SRC[src], on=KEY, how="left"); assert len(m) == len(g); parts.append(m)
S = pd.concat(parts).reset_index(drop=True)
assert len(S) == 729 and S.repo_id.notna().all() and S.ts.notna().all()
S["ts"] = pd.to_datetime(S.ts, utc=True)

repos = list(S.repo_id.unique())
C = duckdb.sql(f"""select session_id, repo_id, timestamp, tool_call_id, command from 'data/derived/tool_calls_cond.parquet'
                   where tool_name = 'Bash' and not is_entireio and command is not null and timestamp is not null
                   and repo_id in ({",".join("'" + r.replace("'", "''") + "'" for r in repos)})""").df()
C["timestamp"] = pd.to_datetime(C.timestamp, utc=True)
C = C.drop_duplicates("tool_call_id").sort_values("timestamp")
C["E"] = C.command.map(lambda c: frozenset(cmd_elements(c)))
BY = {r: g for r, g in C.groupby("repo_id")}
print("Bash 呼び出し", len(C), "リポジトリ", len(BY))


def prior(repo, ts, sid, stop_id):
    g = BY.get(repo)
    if g is None:
        return g
    g = g[(g.timestamp < ts) & (g.tool_call_id != stop_id)]
    return g


def side_els(an, side):
    return {a[1:] for a in an if a.startswith(side)}


rows = []
for r in S.itertuples():
    g = prior(r.repo_id, r.ts, r.session_id, r.tool_call_id)
    n = 0 if g is None else len(g)
    d = dict(source=r.source, user_id=r.user_id, repo_id=r.repo_id, session_id=r.session_id, n_prior=n)
    for side, nm in (("旧", "old"), ("新", "new")):
        E = side_els(r.an, side)
        d[f"has_{nm}"] = bool(E)
        if E and n:
            hit = g.E.map(lambda s: bool(s & E))
            d[f"{nm}_ever"] = bool(hit.any()); d[f"{nm}_share"] = hit.mean()
            same = g.session_id == r.session_id
            d[f"{nm}_ever_same"] = bool(hit[same].any()) if same.any() else np.nan
            d[f"{nm}_ever_earlier"] = bool(hit[~same].any()) if (~same).any() else np.nan
    rows.append(d)
D = pd.DataFrame(rows)
D.to_csv("data/derived/storyB_t1_default.csv", index=False)
U = D[D.n_prior >= 10].reset_index(drop=True)
print("前の呼び出しが 10 以上の場面", len(U), "/", len(D), "人", U.user_id.nunique())

# 偶然の水準: 別のリポジトリの前の呼び出しで同じ要素を見る
rng = np.random.default_rng(0)
Sx = S.set_index(["session_id", "norm_reason"]) if False else S
pool = [(r.repo_id, r.ts) for r, dd in zip(S.itertuples(), D.itertuples()) if dd.n_prior >= 10]
elsU = []
for r, dd in zip(S.itertuples(), D.itertuples()):
    if dd.n_prior >= 10:
        elsU.append((r.repo_id, side_els(r.an, "旧"), side_els(r.an, "新")))


def placebo(nm_idx):
    vals = []
    for _ in range(200):
        hits = []
        for repo, Eo, En in elsU:
            E = (Eo, En)[nm_idx]
            if not E:
                continue
            while True:
                orepo, ots = pool[rng.integers(len(pool))]
                if orepo != repo:
                    break
            g = BY[orepo]; g = g[g.timestamp < ots]
            hits.append(bool(g.E.map(lambda s: bool(s & E)).any()) if len(g) else False)
        vals.append(np.mean(hits))
    return np.mean(vals), np.percentile(vals, [2.5, 97.5])


us = U.user_id.unique(); IX = {u: np.flatnonzero(U.user_id.values == u) for u in us}
BS = [np.concatenate([IX[u] for u in rng.choice(us, len(us))]) for _ in range(2000)]


def ci(col, mask):
    v = U[col].where(mask).astype(float).values
    pt = np.nanmean(v)
    bs = [np.nanmean(v[ix]) for ix in BS]
    return f"{100*pt:.1f}% [{np.nanpercentile(bs, 2.5)*100:.1f}, {np.nanpercentile(bs, 97.5)*100:.1f}] (n={int(np.sum(~np.isnan(v)))})"


for nm, idx in (("old", 0), ("new", 1)):
    m = U[f"has_{nm}"]
    pm, pci = placebo(idx)
    print(f"{'旧(止められた)' if nm == 'old' else '新(人が求めた)'}の指した要素:")
    print(f"  前に 1 回以上使っていた {ci(f'{nm}_ever', m)}  偶然の水準(別リポジトリ) {100*pm:.1f}% [{pci[0]*100:.1f}, {pci[1]*100:.1f}]")
    print(f"    同じセッションの前で {ci(f'{nm}_ever_same', m)} / それより前のセッションで {ci(f'{nm}_ever_earlier', m)}")
    print(f"  前の呼び出しのうち含む割合の中央値 {100*U.loc[m, f'{nm}_share'].median():.1f}%")
for src, g in U.groupby("source"):
    print(src, "旧を前に使用", round(100 * g.loc[g.has_old, "old_ever"].astype(float).mean(), 1) if g.has_old.any() else "-", f"(n={int(g.has_old.sum())})",
          "新を前に使用", round(100 * g.loc[g.has_new, "new_ever"].astype(float).mean(), 1) if g.has_new.any() else "-", f"(n={int(g.has_new.sum())})")

# 頑健性: 同じセッションの直前 5 呼び出し(止めた場面のやり直しや同じ作業の続き)を除いて数え直す
rows2 = []
for r, dd in zip(S.itertuples(), D.itertuples()):
    if dd.n_prior < 10:
        continue
    g = prior(r.repo_id, r.ts, r.session_id, r.tool_call_id)
    same = g[g.session_id == r.session_id]
    drop = set(same.tail(5).tool_call_id)
    g2 = g[~g.tool_call_id.isin(drop)]
    d = dict(user_id=r.user_id)
    for side, nm in (("旧", "old"), ("新", "new")):
        E = side_els(r.an, side)
        if E:
            d[nm] = bool(g2.E.map(lambda s: bool(s & E)).any())
    rows2.append(d)
R2 = pd.DataFrame(rows2)
print("直前 5 呼び出しを除く: 旧を前に使用", round(100 * R2.old.dropna().astype(float).mean(), 1), f"(n={R2.old.notna().sum()})",
      "新を前に使用", round(100 * R2.new.dropna().astype(float).mean(), 1), f"(n={R2.new.notna().sum()})")

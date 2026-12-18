"""T1-8 旧と新は同じプロジェクトでどう使い分けられていたか(2026-12-15、トラック 1)。

背景: 止められた要素(旧)も人が求めた要素(新)も、プロジェクトで前に使われていた(主張 235)。
  時期で入れ替わっていた(古いやり方 → 新しいやり方)なら、エージェントは古い習慣に戻っただけで、判断は「今の決まり」を思い出させること(md に書ける)。
  入り混じっていたなら、場面ごとに選び分ける判断(その場の判断)に近い。
何をしたか: 言葉が旧と新の両方の要素を指した対(an に旧と新の両方)で、同じリポジトリの止めより前の Bash 呼び出し(同じセッションの直前 5 呼び出しを除く)に
  旧の要素・新の要素がそれぞれ 1 回以上出た場面に絞る。
  量: ① 最後に使われたのが新のほう(新の最後 > 旧の最後)の割合(偶然なら 50%) ② きれいな入れ替わり(旧の最後 < 新の最初)の割合
      ③ 逆の入れ替わり(新の最後 < 旧の最初)④ 入り混じり(どちらでもない)。
  区間は人単位 bootstrap 2,000・seed 0。
データ: T1-4 と同じ(default_choice.py の結び方)、data/derived/tool_calls_cond.parquet
出力: data/derived/storyB_t1_switch.csv
再現: docker compose run --rm -T app python analyses/storyB_t1_switch/switch.py
"""
import sys
import numpy as np
import pandas as pd
sys.argv = ["x"]
src = open("analyses/storyB_t1_default/default_choice.py").read()
exec(src.split("rows = []")[0])  # S(729 対と repo_id・ts)・BY(リポジトリごとの呼び出し)・prior・side_els を作る
rows = []
for r in S.itertuples():
    Eo, En = side_els(r.an, "旧"), side_els(r.an, "新")
    if not (Eo and En):
        continue
    g = prior(r.repo_id, r.ts, r.session_id, r.tool_call_id)
    if g is None or len(g) < 10:
        continue
    same = g[g.session_id == r.session_id]
    g = g[~g.tool_call_id.isin(set(same.tail(5).tool_call_id))]
    to = g[g.E.map(lambda s: bool(s & Eo))].timestamp; tn = g[g.E.map(lambda s: bool(s & En))].timestamp
    if to.empty or tn.empty:
        continue
    rows.append(dict(user_id=r.user_id, repo_id=r.repo_id, source=r.source, old=sorted(Eo), new=sorted(En),
                     new_last=tn.max() > to.max(), clean=to.max() < tn.min(), reverse=tn.max() < to.min(), n_old=len(to), n_new=len(tn)))
W = pd.DataFrame(rows)
W["mixed"] = ~(W.clean | W.reverse)
W.to_csv("data/derived/storyB_t1_switch.csv", index=False)
print("両方を指し、両方が前に使われていた場面", len(W), "人", W.user_id.nunique(), "repo", W.repo_id.nunique())
rng = np.random.default_rng(0)
us = W.user_id.unique(); IX = {u: np.flatnonzero(W.user_id.values == u) for u in us}
BS = [np.concatenate([IX[u] for u in rng.choice(us, len(us))]) for _ in range(2000)]
for c, lab in (("new_last", "最後に使われたのが新"), ("clean", "旧 → 新 のきれいな入れ替わり"), ("reverse", "新 → 旧 の入れ替わり"), ("mixed", "入り混じり")):
    v = W[c].astype(float).values
    print(f"{lab}: {int(v.sum())}/{len(v)} = {100*v.mean():.1f}% [{np.percentile([v[i].mean() for i in BS], 2.5)*100:.1f}, {np.percentile([v[i].mean() for i in BS], 97.5)*100:.1f}]")
print(W[["old", "new", "new_last", "clean", "reverse", "n_old", "n_new"]].head(25).to_string(index=False))

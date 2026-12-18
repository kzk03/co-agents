"""止めの後、旧と新はプロジェクトでどう使われ続けるか(2026-12-16、トラック 1)。

背景: 人が止めて替えさせた旧と新は、どちらもプロジェクトになじみの選択肢だった(主張 235)。ユーザーの見方は
  「判断はプロジェクトが持ち続けるもの」。その持ち方に 2 つの形があるかを見る:
  規則型 = 止めの後は新だけが使われ旧は消える(「今は uv」をずっと守る)
  選び分け型 = 止めの後も旧と新の両方が使われ続ける(場面で選ぶ)
何をしたか:
  対象: 止めの判断の対 729 のうち、言葉が旧と新の両方を指した対(an に旧・新)。
  止めの後 = 同じリポジトリの、止めより後の「別のセッション」の Bash 呼び出し(同じセッションの続きを除く)。10 以上ある対に絞る。
  分類: 後に旧が出るか・新が出るかの 4 通り(規則型・選び分け型・旧だけ・どちらも無し)。
  偶然の水準: 同じ対の要素で、止めの時刻を同じリポジトリの別の時刻(止めのセッション以外の呼び出しの時刻から 20 回くじ、
    その後に別セッションの呼び出しが 10 以上あるもの)に置き換えて、同じ分類をする。止めが使われ方の変わり目なら、規則型は本物で多くなる。
  区間は人単位 bootstrap 2,000・seed 0。
データ: default_choice.py の前半(S・BY・side_els)
出力: data/derived/storyB_t1_after.csv
再現: docker compose run --rm -T app python analyses/storyB_t1_after/after.py
"""
import sys
import numpy as np
import pandas as pd
sys.argv = ["x"]
exec(open("analyses/storyB_t1_default/default_choice.py").read().split("rows = []")[0])


def classify(g, Eo, En):
    o = bool(g.E.map(lambda s: bool(s & Eo)).any()); n = bool(g.E.map(lambda s: bool(s & En)).any())
    return {(False, True): "規則型", (True, True): "選び分け型", (True, False): "旧だけ", (False, False): "どちらも無し"}[(o, n)]


rng = np.random.default_rng(0)
rows = []
for r in S.itertuples():
    Eo, En = side_els(r.an, "旧"), side_els(r.an, "新")
    if not (Eo and En) or r.repo_id not in BY:
        continue
    g = BY[r.repo_id]; other = g[g.session_id != r.session_id]
    aft = other[other.timestamp > r.ts]
    if len(aft) < 10:
        continue
    bef = other[other.timestamp < r.ts]
    d = dict(user_id=r.user_id, repo_id=r.repo_id, source=r.source, old=sorted(Eo), new=sorted(En), n_after=len(aft),
             real=classify(aft, Eo, En),
             old_before=bool(bef.E.map(lambda s: bool(s & Eo)).any()), new_before=bool(bef.E.map(lambda s: bool(s & En)).any()))
    ot = other.sort_values("timestamp")
    npos = len(ot) - 10  # 後に 10 以上残る位置
    fk = []
    for pp in (rng.choice(npos, min(20, npos), replace=False) if npos > 0 else []):
        a2 = ot.iloc[pp + 1:]
        a2 = a2[a2.timestamp > ot.timestamp.iloc[pp]]
        if len(a2) >= 10:
            fk.append(classify(a2, Eo, En))
    for c in ("規則型", "選び分け型", "旧だけ", "どちらも無し"):
        d[f"fake_{c}"] = np.mean([f == c for f in fk]) if fk else np.nan
    rows.append(d)
W = pd.DataFrame(rows)
W.to_csv("data/derived/storyB_t1_after.csv", index=False)
print("旧と新の両方を指し、止めの後に別セッションの呼び出しが 10 以上:", len(W), "対 人", W.user_id.nunique(), "repo", W.repo_id.nunique())
us = W.user_id.unique(); IX = {u: np.flatnonzero(W.user_id.values == u) for u in us}
BS = [np.concatenate([IX[u] for u in rng.choice(us, len(us))]) for _ in range(2000)]
for c in ("規則型", "選び分け型", "旧だけ", "どちらも無し"):
    v = (W.real == c).astype(float).values; f = W[f"fake_{c}"].values
    dd = [v[i].mean() - np.nanmean(f[i]) for i in BS]
    print(f"{c}: 本物 {int(v.sum())} = {100*v.mean():.1f}%  くじの時刻 {100*np.nanmean(f):.1f}%  差 {100*(v.mean()-np.nanmean(f)):+.1f}pt "
          f"[{100*np.percentile(dd, 2.5):+.1f}, {100*np.percentile(dd, 97.5):+.1f}]")
print("\n止めの前に旧も新も使われていた対に絞る:")
Z = W[W.old_before & W.new_before]
print(len(Z), "対", Z.real.value_counts().to_dict())
print(W[["old", "new", "real"]].head(30).to_string(index=False))

"""2026-12-17 確かめ 2: 一般的な部品を除いて、プロジェクト固有の判断が同じリポジトリで繰り返すかを数える。

組は count_pairs.py と同じ(却下コマンド・中断の直し、差あり)。部品は新の側(A: 直した後の案に足された部品)。
- 一般的な部品: データ全体で 3 つ以上のリポジトリに出る新の部品(git・npm など)。走らせる前に 3 と決めた
- 固有の部品: 1〜2 リポジトリにしか出ない新の部品。さらに 4 文字以下と P:(プログラム名)を外す
- 繰り返し: 同じリポジトリで、同じ固有の部品が 2 つ以上の別のセッションの止めに出る
- 偽の対照: 組のリポジトリの札を全体で並べ替え(リポジトリごとの組の数は保つ、200 回、seed 0)、同じ数え方をする(偶然の重なり)
出力 data/derived/tuning_repeat_specific.csv、各組に前の繰り返しがあるかの札 data/derived/tuning_pairs_prior.parquet
再現 docker compose run --rm -T app python analyses/tuning_scope/repeat_specific.py
"""
import numpy as np
import pandas as pd

D = "data/derived"
t = pd.read_parquet(f"{D}/triples_judgment_sort.parquet")
t = t[t.has_rej & t.has_acc & ~t.dup].copy()
t["src"] = "reject"; t["words"] = t.norm_reason
it = pd.read_parquet(f"{D}/interrupt_corrections.parquet")
it["src"] = "interrupt"; it["words"] = it.norm_reason.where(it.has_C, None)
cols = ["src", "session_id", "tool_call_id", "user_id", "repo_id", "ts", "rej_cmd", "acc_cmd", "words", "R", "A"]
p = pd.concat([t[cols], it[cols]], ignore_index=True)
n = lambda x: 0 if x is None else len(x)
p = p[(p.R.map(n) + p.A.map(n)) > 0].reset_index(drop=True)
p["ts"] = pd.to_datetime(p.ts, utc=True)
e = p[["repo_id", "session_id", "A"]].reset_index().explode("A").dropna(subset=["A"])
nrepo = e.groupby("A").repo_id.nunique()
spec = set(nrepo[nrepo <= 2].index)
e["specific"] = e.A.isin(spec) & (e.A.str.len() > 4) & ~e.A.str.startswith("P:")

def count(df):
    g = df[df.specific].groupby(["repo_id", "A"]).session_id.nunique()
    rep = g[g >= 2]
    return len(rep), rep.index.get_level_values(0).nunique()

obs_el, obs_repo = count(e)
rng = np.random.default_rng(0)
null = []
for _ in range(200):
    lab = np.array(p.repo_id.tolist(), dtype=object); rng.shuffle(lab)
    e2 = e.copy(); e2["repo_id"] = lab[e2["index"].values]
    null.append(count(e2)[0])
rows = [dict(what="pairs", n=len(p)), dict(what="new_elements_total", n=e.A.nunique()),
        dict(what="generic_elements(>=3 repos)", n=int((nrepo >= 3).sum())),
        dict(what="specific_elements", n=e[e.specific].A.nunique()),
        dict(what="pairs_with_specific_element", n=e[e.specific]["index"].nunique()),
        dict(what="repeat_specific_elements_same_repo(>=2 sessions)", n=obs_el),
        dict(what="repos_with_repeat", n=obs_repo),
        dict(what="null_repeat_mean", n=float(np.mean(null))), dict(what="null_repeat_p95", n=float(np.percentile(null, 95)))]
# 各組: その組の固有の部品が、同じリポジトリの前の別セッションの止めにも出ていたか
e = e.merge(p[["ts"]], left_on="index", right_index=True)
prior = set()
for (r, a), g in e[e.specific].groupby(["repo_id", "A"]):
    g = g.sort_values("ts")
    seen = set()
    for idx, s in zip(g["index"], g.session_id):
        if seen - {s}: prior.add(idx)
        seen.add(s)
p["has_specific"] = p.index.isin(set(e[e.specific]["index"]))
p["prior_repeat"] = p.index.isin(prior)
rows.append(dict(what="pairs_with_prior_repeat", n=int(p.prior_repeat.sum())))
out = pd.DataFrame(rows); out.to_csv(f"{D}/tuning_repeat_specific.csv", index=False); print(out.to_string())
p.drop(columns=["R", "A"]).to_parquet(f"{D}/tuning_pairs_prior.parquet")
ex = e[e.specific].groupby(["repo_id", "A"]).session_id.nunique()
print(ex[ex >= 2].sort_values(ascending=False).head(30).to_string())

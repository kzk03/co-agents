"""2026-12-17 調整の試し: 学習と評価に分ける(走らせる前に決めた分け方と、上がったと言う基準)。

入力 tuning_rank_input.parquet(found の組、rej_cmd != acc_cmd)。部品(A)は repeat_specific.py と同じ作り方で付け直す。
分け方:
  - リポジトリの 20% を評価だけに回す(seed 0)→ eval_unseen
  - 残りのリポジトリで、組を時刻で並べ、セッションの最初の時刻が早い 70% のセッションを train、残りを評価
    評価のうち、train に組のあるリポジトリ → eval_seen、無いリポジトリ → eval_unseen に足す
  - 札: train_repeat = その組の固有の部品が、同じリポジトリの train の組にも出る / generic_only = 新の部品が全部一般的(3 リポジトリ以上)か無い
基準(走らせる前に決めた): 調整後、eval_seen と eval_unseen それぞれで「止めの前の文脈で通った案が上」の割合の 95% 区間(人を単位の bootstrap)が 50% を超えれば「上がった」。
  あわせて同じ組・同じ 4bit で調整前と比べる(差の区間)。
出力 data/derived/tuning_split.parquet
再現 docker compose run --rm -T app python analyses/tuning_scope/split.py
"""
import numpy as np
import pandas as pd

D = "data/derived"
d = pd.read_parquet(f"{D}/tuning_rank_input.parquet")
# repeat_specific.py と同じ順で組を作り直して A を付ける(pid = その行番号)
t = pd.read_parquet(f"{D}/triples_judgment_sort.parquet"); t = t[t.has_rej & t.has_acc & ~t.dup]
it = pd.read_parquet(f"{D}/interrupt_corrections.parquet")
p = pd.concat([t[["R", "A"]], it[["R", "A"]]], ignore_index=True)
n = lambda x: 0 if x is None else len(x)
p = p[(p.R.map(n) + p.A.map(n)) > 0].reset_index(drop=True)
assert len(p) == len(d)
d["Aels"] = [list(x) if x is not None else [] for x in p.A]
d = d[d.found & (d.rej_cmd != d.acc_cmd)].copy()

e = d[["pid", "repo_id", "Aels"]].explode("Aels").dropna(subset=["Aels"])
nrepo = e.groupby("Aels").repo_id.nunique()
generic = set(nrepo[nrepo >= 3].index)
is_spec = lambda a: a not in generic and len(a) > 4 and not a.startswith("P:")
d["generic_only"] = d.Aels.map(lambda xs: all(a in generic for a in xs))

rng = np.random.default_rng(0)
repos = np.array(sorted(d.repo_id.unique()), dtype=object)
held = set(rng.choice(repos, size=int(len(repos) * 0.2), replace=False))
d["ts"] = pd.to_datetime(d.ts, utc=True)
rest = d[~d.repo_id.isin(held)]
s0 = rest.groupby("session_id").ts.min().sort_values()
train_s = set(s0.index[: int(len(s0) * 0.7)])
d["split"] = "eval_unseen"
d.loc[d.session_id.isin(train_s), "split"] = "train"
train_repos = set(d[d.split == "train"].repo_id)
d.loc[(d.split != "train") & ~d.repo_id.isin(held) & d.repo_id.isin(train_repos), "split"] = "eval_seen"

tr = d[d.split == "train"].explode("Aels").dropna(subset=["Aels"])
tr_set = set(zip(tr.repo_id, tr.Aels))
d["train_repeat"] = [any(is_spec(a) and (r, a) in tr_set for a in xs) for r, xs in zip(d.repo_id, d.Aels)]
d.drop(columns=["Aels"]).to_parquet(f"{D}/tuning_split.parquet")
print(d.groupby("split").agg(pairs=("pid", "size"), users=("user_id", "nunique"), repos=("repo_id", "nunique"),
                             train_repeat=("train_repeat", "sum"), generic_only=("generic_only", "sum")))
print("train/eval で重なる session:", len(set(d[d.split == "train"].session_id) & set(d[d.split != "train"].session_id)))

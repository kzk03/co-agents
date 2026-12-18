"""判断を渡しても 3 回とも人の向きに動かなかった対を書き出す(主張 271 の後)。

背景: 判断を渡すと人の向きに動くのは約半分(主張 262・265・271)。残りの半分はなぜ動かないのかを読み、取り出しの直しどころを探す。
何をしたか: 条件 a(判断のメモ)で sonnet 1 回目・2 回目・haiku の 3 回とも human が False(形が崩れたものは除く)の対を選び、
  止めの言葉・渡したメモ・止められた操作・人がやり直させた操作・3 回の出力・条件 c(なし)の出力を並べる。
  比べのため、3 回とも True の対の数も出す。読みの札は Claude 1 人が付け、label_never.py に書く(暫定)。
使ったデータ: data/derived/rq1eval_rerun/manifest.parquet・judged_{sonnet,sonnet2,haiku}.parquet
出力: data/derived/audit_samples/rq1eval_never.tsv
再現: docker compose run --rm -T app python analyses/rq1eval_rerun/dump_never.py
"""
import pandas as pd

D = "data/derived/rq1eval_rerun"
man = pd.read_parquet(f"{D}/manifest.parquet").drop_duplicates("pid").set_index("pid")
runs = {}
for r in ["sonnet", "sonnet2", "haiku"]:
    j = pd.read_parquet(f"{D}/judged_{r}.parquet")
    assert not j.duplicated(["pid", "cond"]).any()
    runs[r] = j.set_index(["pid", "cond"])

ok = pd.concat({r: (~j.broken) for r, j in runs.items()}, axis=1).all(axis=1)
H = pd.concat({r: j.human.astype(float) for r, j in runs.items()}, axis=1)[ok]
a = H.xs("a", level="cond")
n_all = len(a)
never = a[(a == 0).all(axis=1)].index
always = a[(a == 1).all(axis=1)].index
print(f"条件 a で 3 回とも形が崩れていない対 {n_all}:3 回とも動いた {len(always)}・3 回とも動かない {len(never)}・割れた {n_all - len(always) - len(never)}")
c = H.xs("c", level="cond")
print(f"3 回とも動かない対のうち、なしでも一度も動かない {int((c.reindex(never).fillna(0) == 0).all(axis=1).sum())}")


def one(x, n=200):
    x = " ".join(str(x).split())
    return x if len(x) <= n else x[:n] + " …"


rows = []
for pid in never:
    m = man.loc[pid]
    rows.append({"pid": pid, "user_id": m.user_id, "理由": one(m.norm_reason, 300),
                 "メモ": " / ".join(("旧 " if x[0] == "旧" else "新 ") + x[3:] for x in m.anchor),
                 "旧": one(m.rej_cmd), "人がやり直させた": one(m.acc_cmd),
                 **{f"a_{r}": one(runs[r].loc[(pid, "a")].out_cmd, 160) for r in runs},
                 "c_sonnet": one(runs["sonnet"].loc[(pid, "c")].out_cmd, 160),
                 "札": ""})
pd.DataFrame(rows).to_csv("data/derived/audit_samples/rq1eval_never.tsv", sep="\t", index=False)
print(f"書き出し {len(rows)} 対・人 {pd.DataFrame(rows).user_id.nunique()}")

"""T2-3 判断の型を広げる:前の 100 件(judgment_kinds.py、seed 0)と重ならない 100 件を読むための書き出し(2026-12-15、トラック 2)。

何をしたか: triples_judgments_all 729 対から、前の 100(P.sample(100, random_state=0))・T2-2 で読んだ 79(audit_samples/storyB_t2_elsewhere_*.tsv の pid)・
  トラック 1 の holdout のセッション(storyB_t1_holdout_pairs.csv)を除き、seed 202 で 100 を取る。
  T2-4 のために、前の 100 も同じ形で書き出す(前の判定を添える)。
出力: data/derived/audit_samples/storyB_t2_kinds_new100.tsv・storyB_t2_kinds_old100.tsv
再現: docker compose run --rm -T app python analyses/storyB_t2_kinds/dump.py
"""
import pandas as pd

OUT = "data/derived"
P = pd.read_parquet(f"{OUT}/triples_judgments_all.parquet")
P["pid"] = range(len(P))
old = P.sample(100, random_state=0)
read = set(pd.read_csv(f"{OUT}/audit_samples/storyB_t2_elsewhere_skill.tsv", sep="\t").pid) | set(pd.read_csv(f"{OUT}/audit_samples/storyB_t2_elsewhere_doc.tsv", sep="\t").pid)
hold = set(pd.read_csv(f"{OUT}/storyB_t1_holdout_pairs.csv").session_id)
pool = P[~P.pid.isin(old.pid) & ~P.pid.isin(read) & ~P.session_id.isin(hold)]
print(f"残り {len(pool)}(前の 100・T2-2 の {len(read)}・holdout を除く)")
new = pool.sample(100, random_state=202)


def out(d, fn):
    d = d.assign(言葉=d.norm_reason.map(lambda s: " ".join(str(s).split())[:400]), 要素=d.an.map(" ".join),
                 止めた案=d.rej_cmd.map(lambda s: str(s)[:220]), 通った案=d.acc_cmd.map(lambda s: str(s)[:220]))
    d[["pid", "source", "user_id", "session_id", "言葉", "要素", "止めた案", "通った案"]].to_csv(f"{OUT}/audit_samples/{fn}", sep="\t", index=False)
    print(fn, len(d), "人", d.user_id.nunique(), d.source.value_counts().to_dict())


out(new, "storyB_t2_kinds_new100.tsv")
out(old, "storyB_t2_kinds_old100.tsv")

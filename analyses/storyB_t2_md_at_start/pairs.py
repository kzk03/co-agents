"""取れた判断 729 対(triples_judgments_all)に、元の表から tool_call_id・repo_id・止めた時刻 ts を付ける(トラック 2 の共通の道具)。

結び方は storyB_t1_default/default_choice.py・replay_check と同じ:(session_id, norm_reason, rej_cmd)で、出どころの表ごとに結ぶ。
"""
import pandas as pd

OUT = "data/derived"
K3 = ["session_id", "norm_reason", "rej_cmd"]


def _keyed(d):
    d = d.copy()
    for k in K3:
        d[k] = d[k].map(str)
    return d[K3 + ["tool_call_id", "repo_id", "ts"]].drop_duplicates(K3)


def load_pairs():
    P = pd.read_parquet(f"{OUT}/triples_judgments_all.parquet")
    P["pid"] = range(len(P))
    x = _keyed(pd.read_parquet(f"{OUT}/interrupt_corrections.parquet"))
    q = pd.read_parquet(f"{OUT}/triples_noacc_pool.parquet")
    SRC = {"却下・差あり": _keyed(pd.read_parquet(f"{OUT}/triples_judgment_sort.parquet")), "中断・C あり": x, "中断・C なし": x,
           "却下・通った案なし": _keyed(q[q.rej_cmd.notna()])}
    parts = []
    for src, g in P.groupby("source"):
        g2 = g.assign(**{f"_{k}": g[k].map(str) for k in K3})
        m = g2.merge(SRC[src].rename(columns={k: f"_{k}" for k in K3}), on=[f"_{k}" for k in K3], how="left")
        assert len(m) == len(g) and m.tool_call_id.notna().all()
        parts.append(m.drop(columns=[f"_{k}" for k in K3]))
    out = pd.concat(parts).sort_values("pid").reset_index(drop=True)
    assert len(out) == 729
    return out

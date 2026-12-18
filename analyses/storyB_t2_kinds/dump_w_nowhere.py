"""主張 249 の再現率の確かめ:前もって書けそう(W)なのに名前がどこにも出ない判断が、md に言い換えで書かれていないかを読む(2026-12-15、トラック 2)。

背景: 主張 249 は「W のうち書かれていたのは 15%」とした。名前の一致で探したので、言い換え(名前を出さずに同じ規則を書く)を取りこぼしているかもしれない。
何をしたか: storyB_t2_kinds.csv の W=True・ok=1・level=どこにも出ない の判断を全部取り、
  止めた時点の commit の md(storyB_t2_tree_files・blobs の md と、取り込み・リンク先)の全文を判断の横に書き出す。判定は Claude が読んで付ける(read_w_nowhere.py)。
データ: data/derived/storyB_t2_kinds.csv・storyB_t2_defs_at_stop.parquet・storyB_t2_tree_files.parquet・storyB_t2_blobs.parquet
出力: data/derived/audit_samples/storyB_t2_w_nowhere.tsv・storyB_t2_w_nowhere_md/<pid>.txt(md の全文)
再現: docker compose run --rm -T app python analyses/storyB_t2_kinds/dump_w_nowhere.py
"""
import os

import pandas as pd

k = pd.read_csv("data/derived/storyB_t2_kinds.csv")
w = k[(k.W == True) & (k.ok == 1) & (k.level == "どこにも出ない")]  # noqa: E712
tf = pd.read_parquet("data/derived/storyB_t2_tree_files.parquet")
bl = pd.read_parquet("data/derived/storyB_t2_blobs.parquet")
print(tf.columns.tolist(), bl.columns.tolist())
import sys  # noqa: E402

sys.path.insert(0, "analyses/storyB_t2_md_at_start")
from pairs import load_pairs  # noqa: E402

P = load_pairs()[["pid", "tool_call_id"]]
w = w.merge(P, on="pid", how="left")
ds = pd.read_parquet("data/derived/storyB_t2_defs_at_stop.parquet")[["session_id", "tool_call_id", "commit"]].drop_duplicates(["session_id", "tool_call_id"])
n0 = len(w)
w = w.merge(ds, on=["session_id", "tool_call_id"], how="left")
assert len(w) == n0
md = tf[tf.cat == "md"].merge(bl[bl.state == "ok"][["repo_id", "sha", "text"]], on=["repo_id", "sha"])
D = "data/derived/audit_samples/storyB_t2_w_nowhere_md"
os.makedirs(D, exist_ok=True)
nmd = []
for r in w.itertuples():
    m = md[(md.repo_id == r.repo_id) & (md.commit == r.commit)]
    nmd.append(len(m))
    with open(f"{D}/{r.pid}.txt", "w") as f:
        f.write(f"# pid {r.pid} {r.repo_id} 要素={r.要素}\n# 言葉: {r.言葉}\n# 止めた案: {str(r.止めた案)[:400]}\n\n")
        for x in m.itertuples():
            f.write(f"\n===== {x.path} =====\n{x.text}\n")
w["n_md"] = nmd
w[["pid", "repo_id", "commit", "要素", "K", "SUB", "言葉", "止めた案", "n_md"]].to_csv("data/derived/audit_samples/storyB_t2_w_nowhere.tsv", sep="\t", index=False)
print(f"W・どこにも出ない {len(w)}・md がある {(w.n_md > 0).sum()}・md の行数の中央 ", end="")
print(w.n_md.describe().to_dict())
for r in w.itertuples():
    print(r.pid, r.repo_id[:25], r.K, r.SUB, "md", r.n_md, "|", r.要素, "|", str(r.言葉)[:150].replace("\n", " "))

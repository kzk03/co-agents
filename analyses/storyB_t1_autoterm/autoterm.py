"""差の外の判断を機械で取れるか: 言葉から機械で選んだ語が、止めた後のエージェントの 5 回の呼び出しに出るか(2026-12-15、トラック 1、自分で選んだ案 A)。

背景: 差に無い物について言った判断も、Claude が決めた対象の語なら、止めた後の 5 呼び出しに 65% 出た(偶然 6%、主張 239)。
  語を人の読みでなく機械で選んでも結べるなら、RQ1 の範囲を差の外へ広げる方法になる。
何をしたか:
  対象: T1-3 の 40 対(差の外の判断 12・判断なし 26・付け漏れ 2)と、新しい標本 115 対のうち参照が空の 68 対(差の外の判断と読んだ 11、それ以外 57)。
  語の選び方: 言葉を語に切り(rivals_lib.toks)、4 文字以上・STOP でない語のうち、止めの言葉全体(却下 485・中断の全対の norm_reason)で
             出る割合が q 以下の語(珍しい語)。q = 1%・2%・5% で見る(調整に使う開発用は無いので、3 つ全部を並べる)。
  結ぶ: 止めた後のエージェントの 5 回の道具呼び出しの入力に、語のどれかが出るか。
  比べ: 正の対照 = 差の外の判断の対、負の対照 = 判断なしの対(続けて・質問・報告など)。偶然の水準 = 語を同じ群の中で別の対に付け替えた全組。
データ: storyB_t1_negatives_read.csv・storyB_t1_holdout.parquet・storyB_t1_combo/ref.py・heldout.frames()・conversations.parquet
出力: data/derived/storyB_t1_autoterm.csv
再現: docker compose run --rm -T app python analyses/storyB_t1_autoterm/autoterm.py
"""
import contextlib, io, sys
import duckdb
import numpy as np
import pandas as pd
sys.path.insert(0, "analyses/triples_spec"); sys.path.insert(0, "analyses/storyB_t1_combo"); sys.path.insert(0, "analyses/triples")
with contextlib.redirect_stdout(io.StringIO()):
    from heldout import frames  # noqa: E402
from rivals_lib import toks  # noqa: E402
from prompt_corrections_lib import STOP  # noqa: E402
from ref import REF  # noqa: E402

F, s, x = frames()
order = [(kind, ix) for kind, nm, z, _ in F for ix in z.index]
OUT_NEW = {("却下", 3), ("却下", 12), ("却下", 16), ("却下", 17), ("却下", 48), ("却下", 55), ("中断", 42), ("中断", 47), ("中断", 56), ("中断", 4), ("中断", 12)}
neg = pd.read_csv("data/derived/storyB_t1_negatives_read.csv")
rows = []
for r in neg.itertuples():
    kind, ix = order[int(r.index)]
    lab = {"差の外の判断": "差の外の判断", "判断なし": "判断なし"}.get(r.読み)
    if lab:
        rows.append(dict(grp="T1-3", kind=kind, ix=ix, lab=lab))
h = pd.read_parquet("data/derived/storyB_t1_holdout.parquet")
for r in h.itertuples():
    if (r.kind, r.pos) in REF:
        continue
    rows.append(dict(grp="新しい標本", kind=r.kind, ix=r.src_index, lab="差の外の判断" if (r.kind, r.pos) in OUT_NEW else "それ以外"))
D = pd.DataFrame(rows)
D = D.assign(**{c: [((s if k == "却下" else x).loc[i])[c] for k, i in zip(D.kind, D.ix)] for c in ["session_id", "user_id", "tool_call_id", "ts", "norm_reason"]})
D["ts"] = pd.to_datetime(D.ts, utc=True)
allmsg = pd.concat([s.norm_reason, x.norm_reason]).astype(str)
DF = pd.Series([w for m in allmsg for w in set(toks(m))]).value_counts() / len(allmsg)
sids = list(D.session_id.unique())
C = duckdb.sql(f"""select session_id, timestamp, tool_call_id, tool_input_json, turn_number, content_block_index from 'data/swe-chat/conversations.parquet'
                   where session_id in ({",".join("'" + v + "'" for v in sids)}) and role = 'tool_use'""").df()
C["timestamp"] = pd.to_datetime(C.timestamp, utc=True)
C = C.dropna(subset=["timestamp"]).drop_duplicates("tool_call_id").sort_values(["timestamp", "turn_number", "content_block_index"])
AFTER = []
for r in D.itertuples():
    g = C[(C.session_id == r.session_id) & (C.timestamp > r.ts) & (C.tool_call_id != r.tool_call_id)].head(5)
    AFTER.append(" ".join(g.tool_input_json.astype(str)).lower())
D["after"] = AFTER


def terms(msg, q):
    return {w for w in toks(msg) if len(w) >= 4 and w not in STOP and DF.get(w, 0) <= q}


res = []
for q in (0.01, 0.02, 0.05):
    T = [terms(m, q) for m in D.norm_reason]
    D[f"n_terms_{q}"] = [len(t) for t in T]
    D[f"link_{q}"] = [bool(t) and any(w in a for w in t) for t, a in zip(T, D.after)]
    for lab, g in D.groupby("lab"):
        ix = list(g.index)
        real = np.mean([D.at[i, f"link_{q}"] for i in ix])
        fake = np.mean([bool(T[i]) and any(w in D.at[j, "after"] for w in T[i]) for i in ix for j in ix if j != i])
        has = np.mean([bool(T[i]) for i in ix])
        res.append(dict(q=q, lab=lab, 対=len(ix), 人=g.user_id.nunique(), 語がある=round(has, 2), 結べた=round(real, 2), 付け替え=round(fake, 3)))
R = pd.DataFrame(res)
print(R.to_string(index=False))
D.drop(columns=["after"]).to_csv("data/derived/storyB_t1_autoterm.csv", index=False)

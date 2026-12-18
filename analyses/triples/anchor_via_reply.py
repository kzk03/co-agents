"""A2(tasks_overnight.md): エージェントの返事を仲立ちにして、突き合わせの取りこぼしを拾う(2026-12-14 夜)。

なぜ
  突き合わせ(anchor_eval.py)は精度 82% だが再現率 35%。取りこぼしの多くは、人が名前ではなく意味で指している
  (「use the venv for python」→ .venv/bin/activate、「いやいや、レビュー」→ gh api graphql)。止められた直後のエージェントの返事は、
  人の言葉を受けて「venv を有効にしてから実行します」のように名前を言い直すことが多いはず。
  ただし返事は次にやることを全部書くので、返事に名前が出ただけでは精度が落ちる。そこで
  **返事の中で、人の言葉と同じ内容の語(3 文字以上・よくある語を除く)が出る文** に限り、その文に名前が出た差の要素を足す(段 4)。

定義
  返事 = 止めた時刻より後・次の tool_use より前の assistant_response(同じセッション)。
  文 = 返事を . ! ? 改行 で区切ったもの。
  つなぐ文 = 人の言葉の内容語(英数 3 文字以上・STOP と英語のよくある語を除く・小文字)を 1 つ以上含む文。
  段 4 = つなぐ文に名前(または区切った部分)が出る差の要素で、段 1・2 に無いもの。
  比べ: anchor_eval.py の 60 件・同じ参照(REF)で、段 1・2 だけ / 段 1・2 + 段 4 / 返事全体(つなぐ文に限らない)を比べる。

再現手順
  docker compose run --rm -T app python analyses/triples/anchor_eval.py   (前提)
  docker compose run --rm -T app python analyses/triples/anchor_via_reply.py
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
from anchor_eval import REF, e as base, z  # noqa: E402
from prompt_corrections_lib import GENERIC, STOP, anchor  # noqa: E402

COMMON = {"the", "and", "for", "you", "this", "that", "with", "have", "not", "are", "was", "but", "can", "will", "just", "now",
          "let", "lets", "please", "what", "why", "how", "then", "there", "here", "they", "them", "your", "from", "should", "would",
          "could", "want", "need", "use", "using", "also", "still", "again", "first", "make", "sure", "it's", "i'm", "don't", "dont",
          "one", "all", "any", "some", "more", "like", "get", "got", "see", "look", "think", "know", "right", "okay", "yes", "wait"}
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
sids = tuple(z.session_id.unique())
cv = con.sql(f"""select session_id, timestamp as ts, turn_type, content from 'data/swe-chat/conversations.parquet'
                 where session_id in {sids} and turn_type in ('assistant_response','tool_use') and timestamp is not null""").df()
cv["ts"] = pd.to_datetime(cv.ts, utc=True).dt.tz_localize(None)
cv = cv.sort_values("ts")


def reply(r):
    g = cv[(cv.session_id == r.session_id) & (cv.ts > pd.Timestamp(r.ts))]
    tu = g[g.turn_type == "tool_use"]
    if len(tu):
        g = g[g.ts < tu.ts.iloc[0]]
    return " ".join(g[g.turn_type == "assistant_response"].content.fillna("").tolist())


def content_words(t):
    return {w for w in re.findall(r"[a-z0-9][a-z0-9_.-]{2,}", str(t).lower()) if w not in STOP and w not in COMMON}


rows = []
for i, r in z.iterrows():
    acc = set(REF[i])
    rp = reply(r)
    cw = content_words(r.norm_reason)
    sents = [x for x in re.split(r"[.!?\n]+", rp) if x.strip()]
    link = " ".join(x for x in sents if content_words(x) & cw)
    s12 = {a[1:] for a in anchor(str(r.norm_reason), set(r.R), set(r.A))}
    s4 = {a[1:] for a in anchor(link, set(r.R), set(r.A))} - s12 if link else set()
    sall = {a[1:] for a in anchor(rp, set(r.R), set(r.A))} - s12 if rp else set()
    rows.append({"user_id": r.user_id, "has_ref": bool(acc), "has_reply": bool(rp.strip()),
                 "a_n": len(s12), "a_ok": len(s12 & acc), "a_hit": bool(s12 & acc),
                 "b_n": len(s12 | s4), "b_ok": len((s12 | s4) & acc), "b_hit": bool((s12 | s4) & acc),
                 "c_n": len(s12 | sall), "c_ok": len((s12 | sall) & acc), "c_hit": bool((s12 | sall) & acc),
                 "reason": " ".join(str(r.norm_reason).split())[:80], "s4": " | ".join(sorted(s4)), "ok4": " | ".join(sorted(s4 & acc))})
e = pd.DataFrame(rows)
rng = np.random.default_rng(0)


def boot(f):
    us = e.user_id.unique()
    IX = {u: np.flatnonzero(e.user_id.values == u) for u in us}
    v = [f(e.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])]) for _ in range(2000)]
    return f"{f(e):.0%} [{np.nanpercentile(v, 2.5):.0%}, {np.nanpercentile(v, 97.5):.0%}]"


print(f"60 件のうち返事がある {e.has_reply.sum()}")
for k, lab in [("a", "突き合わせ(段 1・2)"), ("b", "+ 返事のつなぐ文(段 4)"), ("c", "+ 返事全体(比べ)")]:
    print(f"  {lab}: 出力 {int(e[f'{k}_n'].sum())}・精度 {boot(lambda d, k=k: d[f'{k}_ok'].sum() / max(d[f'{k}_n'].sum(), 1))}・"
          f"再現率 {boot(lambda d, k=k: d[d.has_ref][f'{k}_hit'].mean())}・空振り {boot(lambda d, k=k: (d[~d.has_ref][f'{k}_n'] > 0).mean())}")
print("\n段 4 で足された要素:")
print(e[e.s4 != ""][["reason", "s4", "ok4"]].to_string(max_colwidth=70))

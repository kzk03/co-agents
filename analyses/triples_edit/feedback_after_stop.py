"""止めた直後に、エージェントはメモリへ「feedback」を書きやすいか(2026-12-14 夜、B)。

なぜ
  主張 209 で、止めの判断が後で書かれた例の多くは、人が頼まずにエージェントがメモリへ「feedback」として書いたものだった。
  止めがその書き込みのきっかけになっているなら、止めの直後は、同じセッションのふつうの発話の直後より feedback の書き込みが多いはず。

定義
  止め: record_request.parquet の止めの発話 3,648(却下の理由文・中断の後の発話)と、その位置(turn)。
  ふつうの発話: 止めと同じセッションの人の発話(user_prompt、< # / ``` [Request interrupted Caveat で始まるもの・teammate-message を除く)のうち、
        止めの発話でないもの。
  feedback の書き込み: md_writes のうち kind が メモリ で、文に「type: feedback」か「name: feedback」か「feedback_」を含むもの。
        md・メモリへの書き込み全体も併記する。
  窓: 発話の turn の後 K ターン以内(K = 10・30)。
  比べ: 同じセッションの中で、止めの後に書いた割合 − ふつうの発話の後に書いた割合(セッションごとの差を人で束ねる)。
  ※ 自分で頼んだ書き込み(発話にメモリ・md の依頼の語がある)は両方から除く(主張 206 の ASKW)。
  偽の対照: 発話の前 30 ターン(K = −30)。止めの後の差が止めによるなら、前の窓では差が出ないはず。
  (結果: 前の窓では止めの方が少ない。止めは作業の途中に起きやすい。そこで (後 − 前) の差の差も出す)
  区間は人を単位の bootstrap 2,000 回・seed 0。
再現手順
  docker compose run --rm -T app python analyses/triples_edit/feedback_after_stop.py
"""
import re

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
ASKW = re.compile(r"(?i)claude\.md|agents\.md|memory|remember|memorize|note (this|that) (down|for)|add (this |that |it )?to (the )?(rules|instructions|docs)"
                  r"|覚えて|記憶|メモして|書いておいて|書き残|ルールに|追記して")
rr = pd.read_parquet(f"{OUT}/record_request.parquet")
rr = rr[~rr.req]
sess = set(rr.session_id)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
up = con.sql("""select session_id, turn_number as turn, content from 'data/swe-chat/conversations.parquet'
                where turn_type='user_prompt' and content is not null""").df()
up = up[up.session_id.isin(sess)]
bad = re.compile(r"^\s*(<|#|/|```|\[Request interrupted|Caveat)")
up = up[~up.content.str.match(bad) & ~up.content.str.contains("teammate-message", regex=False) & ~up.content.str.contains(ASKW)]
stop_keys = set(zip(rr.session_id, rr.say))
up = up[~pd.Series(list(zip(up.session_id, up.content)), index=up.index).isin(stop_keys)]
uid = rr.drop_duplicates("session_id").set_index("session_id").user_id
w = pd.read_parquet(f"{OUT}/md_writes.parquet")
w = w[w.session_id.isin(sess)]
w["fb"] = (w.kind == "メモリ") & w.text.fillna("").str.contains(r"type: feedback|name: feedback|feedback_", regex=True)
WA = {s: g.t.to_numpy() for s, g in w.groupby("session_id")}
WF = {s: g[g.fb].t.to_numpy() for s, g in w.groupby("session_id")}
print(f"止め {len(rr)}(依頼なし)・ふつうの発話 {len(up)}・セッション {len(sess)}・feedback の書き込み {w.fb.sum()}・書き込み全体 {len(w)}")


def after(D, s, t, K):
    a = D.get(s)
    if K < 0:   # 偽の対照: 発話の前 |K| ターン(止めが原因なら、前には差が出ないはず)
        return bool(a is not None and ((a > t + K) & (a <= t)).any())
    return bool(a is not None and ((a > t) & (a <= t + K)).any())


rng = np.random.default_rng(0)
for K in [10, 30, -30]:
    for lab, D in [("feedback", WF), ("書き込み全体", WA)]:
        st = pd.DataFrame({"session_id": rr.session_id, "y": [after(D, s, t, K) for s, t in zip(rr.session_id, rr.turn)]})
        pl = pd.DataFrame({"session_id": up.session_id, "y": [after(D, s, t, K) for s, t in zip(up.session_id, up.turn)]})
        g = st.groupby("session_id").y.mean().rename("stop").to_frame().join(pl.groupby("session_id").y.mean().rename("plain"), how="inner")
        g["diff"] = g.stop - g.plain
        g["user_id"] = uid.reindex(g.index).values
        us = g.user_id.unique()
        U = {u: g[g.user_id == u] for u in us}
        bs = []
        for _ in range(2000):
            b = pd.concat([U[u] for u in rng.choice(us, len(us))])
            bs.append(b["diff"].mean())
        print(f"K={K} {lab}: 止めの後 {st.y.mean()*100:.2f}%・ふつうの発話の後 {pl.y.mean()*100:.2f}%"
              f"(両方あるセッション {len(g)}・人 {len(us)})  セッション内の差 {g['diff'].mean()*100:+.2f}pt "
              f"[{np.percentile(bs, 2.5)*100:+.2f}, {np.percentile(bs, 97.5)*100:+.2f}]")

# 差の差: (後 30 − 前 30) の 止め − ふつう(セッション内で取って人で束ねる)
for lab, D in [("feedback", WF), ("書き込み全体", WA)]:
    st = pd.DataFrame({"session_id": rr.session_id,
                       "y": [after(D, s, t, 30) - after(D, s, t, -30) for s, t in zip(rr.session_id, rr.turn)]})
    pl = pd.DataFrame({"session_id": up.session_id,
                       "y": [after(D, s, t, 30) - after(D, s, t, -30) for s, t in zip(up.session_id, up.turn)]})
    g = st.groupby("session_id").y.mean().rename("stop").to_frame().join(pl.groupby("session_id").y.mean().rename("plain"), how="inner")
    g["diff"] = g.stop - g.plain
    g["user_id"] = uid.reindex(g.index).values
    us = g.user_id.unique()
    U = {u: g[g.user_id == u] for u in us}
    bs = [pd.concat([U[u] for u in rng.choice(us, len(us))])["diff"].mean() for _ in range(2000)]
    print(f"差の差 {lab}: {g['diff'].mean()*100:+.2f}pt [{np.percentile(bs, 2.5)*100:+.2f}, {np.percentile(bs, 97.5)*100:+.2f}]")

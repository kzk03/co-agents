"""止めた場面で、人が判断を md・メモリに残させたか(2026-12-14 夜、B)。

なぜ
  主張 195・200・202 で、人が名前で指した判断は止めた時点の md にほとんど無かった。では止めた場面で人は「これを残して」と言うのか、
  言ったときエージェントは実際に md・メモリに書いたのか。人が判断を残させる場面がどれだけあるか(人の役割の 1 つ)を数える。

定義
  止めの発話: 却下の理由文(triples の has_reason・重複除く)と、中断の後の最初の人の発話(interrupt_corrections・interrupt_edits)。
     同じセッション・同じ文は 1 つに寄せる。
  残させる依頼: 発話に、定義ファイル・メモリに書くよう頼む言い回しがある(analyses/humanmd/md_writes.py の ASKW をコピー:
     claude.md・agents.md・memory・remember・memorize・note this down・add this to the rules・覚えて・記憶・メモして・書いておいて・ルールに・追記して)。
  止めの位置: 却下は止められた呼び出し(tool_use)の turn_number、中断は発話(user_prompt、同じ文)の turn_number。
  書いた: 同じセッションで、止めの位置より後に md_writes(CLAUDE.md・AGENTS.md・メモリへのエージェントの書き込み)がある。
     依頼の直後(10 ターン以内)と、セッションの残り全体の 2 通り。依頼の無い止めでも同じ割合を出す(比べ)。
  突き合わせで取れた判断(主張 195・200 の 542)の中での依頼の割合も出す。
  区間は人を単位の bootstrap 2,000 回・seed 0。

出力
  data/derived/record_request.parquet・audit_samples/record_request.tsv(依頼のあった止め、判定 列)
再現手順
  docker compose run --rm -T app python analyses/triples_edit/record_request.py
"""
import re

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
ASKW = re.compile(r"(?i)claude\.md|agents\.md|memory|remember|memorize|note (this|that) (down|for)|add (this |that |it )?to (the )?(rules|instructions|docs)"
                  r"|覚えて|記憶|メモして|書いておいて|書き残|ルールに|追記して")
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

t = pd.read_parquet(f"{OUT}/triples.parquet")
t = t[t.has_reason & ~t.dup].drop_duplicates(["session_id", "tool_call_id"])
tu = con.sql("""select session_id, tool_call_id, min(turn_number) as turn from 'data/swe-chat/conversations.parquet'
                where turn_type='tool_use' group by all""").df()
a = t[["session_id", "tool_call_id", "user_id", "norm_reason"]].merge(tu, on=["session_id", "tool_call_id"], how="left",
                                                                      validate="one_to_one").rename(columns={"norm_reason": "say"})
a["src"] = "却下"
ic = pd.read_parquet(f"{OUT}/interrupt_corrections.parquet")[["session_id", "user_id", "norm_reason"]].rename(columns={"norm_reason": "say"})
ie = pd.read_parquet(f"{OUT}/interrupt_edits.parquet")[["session_id", "user_id", "reason"]].rename(columns={"reason": "say"})
b = pd.concat([ic, ie]).drop_duplicates(["session_id", "say"])
up = con.sql("""select session_id, content as say, min(turn_number) as turn from 'data/swe-chat/conversations.parquet'
                where turn_type='user_prompt' and content is not null group by all""").df()
n0 = len(b)
b = b.merge(up, on=["session_id", "say"], how="left", validate="many_to_one")
assert len(b) == n0
b["src"] = "中断"
d = pd.concat([a.drop(columns="tool_call_id"), b], ignore_index=True)
d = d.drop_duplicates(["session_id", "say"])
print(f"止めの発話 {len(d)}(却下 {(d.src == '却下').sum()}・中断 {(d.src == '中断').sum()})・人 {d.user_id.nunique()}・位置が分からない {d.turn.isna().sum()}")
d = d.dropna(subset=["turn"])
d["req"] = d.say.fillna("").str.contains(ASKW)

w = pd.read_parquet(f"{OUT}/md_writes.parquet")[["session_id", "t", "kind", "text"]]
W = {s: g.t.to_numpy() for s, g in w.groupby("session_id")}
d["w10"] = [bool(((W.get(s, np.array([])) > tn) & (W.get(s, np.array([])) <= tn + 10)).any()) for s, tn in zip(d.session_id, d.turn)]
d["wall"] = [bool((W.get(s, np.array([])) > tn).any()) for s, tn in zip(d.session_id, d.turn)]
rng = np.random.default_rng(0)


def ci(df, col, B=2000):
    us = df.user_id.unique()
    G = {u: df.loc[df.user_id == u, col].values.astype(float) for u in us}
    v = [np.concatenate([G[u] for u in rng.choice(us, len(us))]).mean() for _ in range(B)]
    return f"{df[col].mean()*100:.1f}% [{np.percentile(v, 2.5)*100:.1f}, {np.percentile(v, 97.5)*100:.1f}]"


print(f"\n残させる依頼: {d.req.sum()}({ci(d, 'req')})・人 {d[d.req].user_id.nunique()}")
for k in ["却下", "中断"]:
    z = d[d.src == k]
    print(f"  {k}: {z.req.sum()}/{len(z)}")
for r_, lab in [(True, "依頼あり"), (False, "依頼なし")]:
    z = d[d.req == r_]
    print(f"  {lab}: 10 ターン以内に md・メモリへ書いた {ci(z, 'w10')}・セッションの残りで {ci(z, 'wall')}(n={len(z)})")
# 突き合わせで取れた判断の中
j = pd.concat([pd.read_parquet(f"{OUT}/triples_judgment_map.parquet")[["session_id", "norm_reason"]].rename(columns={"norm_reason": "say"}),
               pd.read_parquet(f"{OUT}/interrupt_judgment_map.parquet")[["session_id", "reason"]].rename(columns={"reason": "say"})])
jj = j.merge(d[["session_id", "say", "req", "w10", "user_id"]], on=["session_id", "say"], how="inner").drop_duplicates(["session_id", "say"])
print(f"\n突き合わせで取れた判断(発話で寄せて {len(jj)}): 依頼 {jj.req.sum()}({jj.req.mean()*100:.1f}%)")
d.to_parquet(f"{OUT}/record_request.parquet", index=False)
q = d[d.req]
q.assign(say=q.say.map(lambda s: " ".join(str(s).split())[:300]), 判定="")[["src", "session_id", "user_id", "say", "w10", "wall", "判定"]].to_csv(
    f"{OUT}/audit_samples/record_request.tsv", sep="\t", index=False)
print(f"読む用 {len(q)}")

"""人の発話での語の出やすさ(文書頻度)の表(2026-12-14 夜、A)。

なぜ
  中断の対では突き合わせの精度が 50%(主張 193)。「branch」「origin」のように人がふだんよく書く語が、
  汎用の要素にも当たるのが空振りの主因だった。手で除外語を足す代わりに、人の発話全体での出やすさから語の特定性を測る。
何をしたか
  data/swe-chat/conversations.parquet の user_prompt のうち、人が打ったもの(interrupt_corrections.py と同じ除外:
  < # / ``` [Request interrupted Caveat で始まるもの・teammate-message・1,000 字超を落とす)を 1 発話 1 文書として、
  anchor2 と同じ切り方の語(英数小文字・複数形を外した形も)が何割の発話に出るかを数える。人(user_id)単位の割合も出す。
出力
  data/derived/prompt_word_df.parquet(word, n_prompt, df_prompt, n_user, df_user)
再現
  docker compose run --rm -T app python analyses/triples_spec/word_df.py
"""
import re
from collections import Counter

import duckdb
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
p = con.sql("""select c.session_id, c.content, s.user_id from 'data/swe-chat/conversations.parquet' c
               left join (select distinct session_id, user_id from 'data/derived/tool_calls_cond.parquet') s using(session_id)
               where c.turn_type='user_prompt' and c.content is not null""").df()
p = p.drop_duplicates(["session_id", "content"])
bad = re.compile(r"^\s*(<|#|/|```|\[Request interrupted|Caveat)")
p = p[~p.content.str.match(bad) & ~p.content.str.contains("teammate-message", regex=False) & (p.content.str.len() <= 1000)]


def words(t):
    w = set(re.findall(r"[a-z0-9][a-z0-9_.-]*", t.lower()))
    w |= {x[:-2] for x in w if x.endswith("es") and len(x) > 5} | {x[:-1] for x in w if x.endswith("s") and len(x) > 4}
    w |= {x.strip(".") for x in w}
    return w


cp, cu = Counter(), Counter()
peruser = {}
for t, u in zip(p.content, p.user_id):
    W = words(t)
    cp.update(W)
    if isinstance(u, str) and u:
        peruser.setdefault(u, set()).update(W)
for W in peruser.values():
    cu.update(W)
N, U = len(p), len(peruser)
d = pd.DataFrame({"word": list(cp)})
d["n_prompt"] = d.word.map(cp)
d["df_prompt"] = d.n_prompt / N
d["n_user"] = d.word.map(cu).fillna(0).astype(int)
d["df_user"] = d.n_user / U
d.sort_values("n_prompt", ascending=False).to_parquet("data/derived/prompt_word_df.parquet", index=False)
print(f"発話 {N}・人 {U}・語 {len(d)}")
for w in ["branch", "origin", "commit", "push", "main", "dev", "docs", "list", "checkout", "stash", "pnpm", "bun", "uv", "pytest", "no-verify", "gh"]:
    r = d[d.word == w]
    print(w, *(f"{r.df_prompt.iloc[0]:.4f} {r.df_user.iloc[0]:.3f}",) if len(r) else ("-",))

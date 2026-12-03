"""JJ3: 止めた後に、人が「CLAUDE.md・メモリに書いて / 覚えて」と頼んだ場合、同じ人が同じものをまた止める率は下がるか。

書かせた = 止めた後の会話 3 往復の中の人の発話に、書き残しを頼む言い回しがある
  (CLAUDE.md / AGENTS.md / memory / remember / note this / 覚えて / 記録して / メモして)
同じもの = (行為の大分類, 細かい対象)(lib/fine_keys.py)
後の別のセッションで、同じものを止めた割合(後のセッションに同じものが出てくる場合)を、書かせた / 書かせていない で比べる。
出力: data/derived/write_down.csv
実行: docker compose run --rm -T app python analyses/repeat/write_down.py
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from fine_keys import cmd_key, file_key  # noqa: E402
from plotstyle import group  # noqa: E402

C = "'data/swe-chat/conversations.parquet'"
WRITE = re.compile(r"(?i)claude\.md|agents\.md|\bmemory\b|\bremember\b|note (this|that) (down|for)|add (this|that|it) to (your|the) (rules|instructions)|"
                   r"覚えて|記録して|メモして|書いておいて|書き残")
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外")].copy()


def key(a, cmd, fp):
    g = group(a)
    if a == "file_edit":
        return g + ":" + file_key(fp)
    if a in ("run", "bash_other", "test_build", "network"):
        return g + ":" + cmd_key(cmd)
    return g


v["key"] = [key(a, c, f) for a, c, f in zip(v.act, v.command, v.file_path)]
con = duckdb.connect()
con.register("vs", v[["session_id"]].drop_duplicates())
up = con.sql(f"""select session_id, turn_number t, left(content, 2000) content from {C} join vs using (session_id)
                 where agent = 'Claude Code' and turn_type = 'user_prompt'
                   and content not like '[Request interrupted%' and content not like '<%'""").df()
by = {s: g.sort_values("t") for s, g in up.groupby("session_id")}


def wrote(s, t, fb):
    if isinstance(fb, str) and WRITE.search(fb):
        return True
    g = by.get(s)
    if g is None:
        return False
    nxt = g[g.t > t].head(3)
    return bool(nxt.content.map(lambda x: bool(WRITE.search(x))).any())


v["wrote"] = [wrote(s, t, fb) for s, t, fb in zip(v.session_id, v.t, v.feedback)]
print(f"止めた後に書き残しを頼んだ場面: {int(v.wrote.sum())} 件({v.wrote.mean():.1%})")
# 後の別のセッションで同じものをまた止めたか(同じ人の、後のセッションに同じ key の呼び出しがある場合)
calls = duckdb.sql("""select user_id, session_id, timestamp ts, action, command, file_path, outcome from 'data/derived/tool_calls_cond.parquet'
                      where not is_entireio and timestamp is not null""").df()
calls["key"] = [key(a, c, f) for a, c, f in zip(calls.action, calls.command, calls.file_path)]
calls["veto"] = calls.outcome.isin(["rejected", "interrupted"])
st = calls.groupby("session_id").ts.min()
sk = calls.groupby(["user_id", "session_id", "key"]).veto.any().reset_index()
sk["start"] = sk.session_id.map(st)
v["start"] = v.session_id.map(st)
# (人, key) の最初に止めたセッションと、その場面で書かせたか
first = v.sort_values("ts").groupby(["user_id", "key"]).agg(s0=("session_id", "first"), st0=("start", "first"),
                                                            wrote=("wrote", "any")).reset_index()
m = first.merge(sk, on=["user_id", "key"])
m = m[m.start > m.st0]
r = m.groupby(["user_id", "key", "wrote"]).veto.any().reset_index()
res = r.groupby("wrote").agg(組=("veto", "size"), 人=("user_id", "nunique"), 後でまた止めた=("veto", "mean"))
res["後でまた止めた"] = (100 * res.後でまた止めた).round(1)
res.index = res.index.map({True: "書き残しを頼んだ", False: "頼んでいない"})
res.to_csv("data/derived/write_down.csv")
pd.set_option("display.width", 200)
print("\n最初に止めた (人, 対象) について、後の別のセッションで同じ対象をまた止めた割合(%)")
print(res.to_string())
ex = v[v.wrote].reason_text.dropna().astype(str)
for t in ex[ex.str.len() < 160].sample(min(6, len(ex)), random_state=1):
    print("  ", repr(re.sub(r"\s+", " ", t))[:140])

"""HHH14: repeat_interrupts.py(GG1)を、待ちのない中断(直前の呼び出しから 60 秒未満)だけで流し直す(主張 8 の確かめ)。
以下は GG1 の説明。ターンの途中の中断も、同じ人が同じ行為の後で繰り返すか。
中断の直前の呼び出しの (行為の大分類, プログラム名 / ファイルの種類) を key とし、
各セッションの各 key について、そのセッションで key の後に中断があったか(0/1)を数える。
後のセッションでの「key の後に中断があったセッションの割合」を、
  前に同じ key の後で中断した / 前に別の key の後でだけ中断した / 前に中断したことがない
で比べる(key の出てくるセッションだけ)。
出力: data/derived/repeat_interrupts_quick.csv
実行: docker compose run --rm -T app python analyses/repeat/repeat_interrupts_quick.py
"""
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from fine_keys import cmd_key, file_key  # noqa: E402
from plotstyle import group  # noqa: E402

it = pd.read_parquet("data/derived/turn_interrupts.parquet", columns=["session_id", "t", "ts", "t_call", "action"])
it = it[it.t_call.notna()]
c = duckdb.sql("""select session_id, user_id, turn_number t, timestamp ts, action, command, file_path
                  from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()


def key(a, cmd, fp):
    g = group(a)
    if a == "file_edit":
        return g + ":" + file_key(fp)
    if a in ("run", "bash_other", "test_build", "network"):
        return g + ":" + cmd_key(cmd)
    return g


c["key"] = [key(a, m, f) for a, m, f in zip(c.action, c.command, c.file_path)]
hit = it.merge(c[["session_id", "t", "key", "ts"]], left_on=["session_id", "t_call"], right_on=["session_id", "t"], suffixes=("", "_c"))
hit["wait"] = (pd.to_datetime(hit.ts, utc=True) - pd.to_datetime(hit.ts_c, utc=True)).dt.total_seconds()
print(f"中断 {len(hit)} 件のうち、待ちのない(60 秒未満)もの {(hit.wait < 60).sum()} 件")
hit = hit[(hit.wait >= 0) & (hit.wait < 60)]
inter = set(zip(hit.session_id, hit.key))
sk = c.groupby(["user_id", "session_id", "key"]).ts.min().reset_index()
sk["start"] = sk.session_id.map(c.groupby("session_id").ts.min())
sk["intr"] = [(s, k) in inter for s, k in zip(sk.session_id, sk.key)]
rows = []
for u, g in sk.groupby("user_id"):
    seen, anyb = set(), False
    for s, cur in g.sort_values("start").groupby("session_id", sort=False):
        for r in cur.itertuples():
            st = "前に同じ key の後で中断した" if r.key in seen else "前に別の key の後でだけ中断した" if anyb else "前に中断したことがない"
            rows.append((u, r.key, st, r.intr))
        ks = set(cur[cur.intr].key)
        seen |= ks
        anyb = anyb or bool(ks)
d = pd.DataFrame(rows, columns=["user_id", "key", "state", "intr"])
t = d.groupby("state").agg(人=("user_id", "nunique"), 組=("intr", "size"), 中断あり=("intr", "mean"))
t["中断あり"] = (100 * t.中断あり).round(2)
t.to_csv("data/derived/repeat_interrupts_quick.csv")
pd.set_option("display.width", 200)
print("後のセッションで、その key の後に中断があった割合(%)")
print(t.to_string())

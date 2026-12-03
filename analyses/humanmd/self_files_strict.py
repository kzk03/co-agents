"""DDD6: DDD3 の判定を厳しくする。human_only のファイルのうち、結びつくどのセッションでも
エージェントのツール呼び出し(コマンド・ファイルの道)にそのファイル名が一度も出てこないものだけを「人が書いた」とする。
エージェントが働いた commit(agent_only・mixed が 1 つ以上)だけを見る。種類ごとの割合と、(人, 種類) で 80% 以上を人が書く組を出す。
出力: data/derived/self_files_strict.csv, self_files_strict_users.csv
実行: docker compose run --rm -T app python analyses/humanmd/self_files_strict.py
"""
import os
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from fine_keys import file_key  # noqa: E402

GEN = r"(?i)(\.lock|-lock\.json|-lock\.yaml|\.sum|\.min\.(js|css)|\.map|\.snap|\.pyc|\.(png|jpe?g|gif|ico|svg|pdf|woff2?|ttf))$|/dist/|/build/|node_modules/|__pycache__"
con = duckdb.connect()
d = con.sql(f"""with a as (select * from 'data/derived/file_attr.parquet' where attr is not null and not regexp_matches(path, '{GEN}')),
                     w as (select distinct commit_sha from a where attr in ('agent_only', 'mixed'))
                select a.* from a join w using (commit_sha)""").df()
d = d[~d.repo_id.fillna("").str.contains("entireio/cli")]
cp = con.sql("""select checkpoint_pk, unnest(from_json(session_pks, '["VARCHAR"]')) session_id from 'data/swe-chat/checkpoints.parquet'""").df()
cp = cp[cp.checkpoint_pk.isin(d.checkpoint_pk)]
txt = con.sql("""select session_id, string_agg(coalesce(command, '') || ' ' || coalesce(file_path, ''), ' ') t
                 from 'data/derived/tool_calls_cond.parquet' where session_id in (select session_id from cp) group by 1""").df()
st = dict(zip(txt.session_id, txt.t.str.lower()))
ct = cp.groupby("checkpoint_pk").session_id.apply(lambda x: " ".join(st.get(s, "") for s in x))
known = cp.groupby("checkpoint_pk").session_id.apply(lambda x: all(s in st for s in x))
d = d[d.checkpoint_pk.map(known).fillna(False).astype(bool)].copy()
d["base"] = d.path.str.lower().map(os.path.basename)
d["mentioned"] = [b in ct.get(c, "") for b, c in zip(d.base, d.checkpoint_pk)]
d["human"] = (d.attr == "human_only") & ~d.mentioned
d["kind"] = d.path.map(file_key).str.replace(r"^ソース\..*", "ソース", regex=True)
t = d.groupby("kind").agg(ファイル=("human", "size"), 人数=("user_id", "nunique"), 人だけ_元=("attr", lambda x: (x == "human_only").mean()), 人が書いた=("human", "mean"))
t[["人だけ_元", "人が書いた"]] = (t[["人だけ_元", "人が書いた"]] * 100).round(1)
t = t[t.ファイル >= 200].sort_values("人が書いた", ascending=False)
t.to_csv("data/derived/self_files_strict.csv")
pd.set_option("display.width", 200)
print(f"エージェントが働いた commit {d.commit_sha.nunique()} 件のファイル {len(d)} 行(結びつくセッションがすべて分かるもの)")
print("種類ごとの、人だけ(元の判定)と、エージェントの呼び出しに名前が一度も出ない人だけ(厳しい判定)の割合(%)")
print(t.to_string())
u = d.groupby(["user_id", "kind"]).agg(n=("human", "size"), h=("human", "mean")).reset_index()
u = u[u.n >= 5]
uu = u.assign(持つ=u.h >= 0.8).groupby("kind").agg(人数=("n", "size"), 自分で持つ人=("持つ", "sum")).query("人数 >= 10")
uu["割合"] = (100 * uu.自分で持つ人 / uu.人数).round(1)
uu.sort_values("割合", ascending=False).to_csv("data/derived/self_files_strict_users.csv")
print("\n(人, 種類) で 5 回以上 commit した組のうち、80% 以上を人が書いた組(厳しい判定)")
print(uu.sort_values("割合", ascending=False).to_string())

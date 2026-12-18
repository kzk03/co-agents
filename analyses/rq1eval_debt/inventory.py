"""E3(docs/plan/2026-12-17_rq1_eval/plan.md): RQ1 の評価 案 2(後の負債・手戻りと結びつける)のための印の棚卸し。

背景(なぜ)
  案 2 は「人が止めて直させた判断が、後の負債・手戻りと結びつくか」を見る。過去の比べ(主張 34・37・83・84)は
  印の件数と検出力が足りず「決められない」だった。今回の対(E0 の言葉が指す部品がある 122 対)に、どの印がどれだけ結べるかを先に数える。

何をしたか(印ごとに、対に結べる件数を数える。新しい印は作らない)
  1 ファイルの手戻り(analyses/outcome/file_rework.py の file_rework_sessions.csv): 対のセッションが観測窓に入り、
    後のセッションがあるか(手戻りが起こりうるか)、手戻りを受けたか。
  2 次のセッションの最初のテストの失敗(testfail_outcomes.py の testfail_outcomes_pairs.csv): 対のセッションに次のセッションがあり、
    そこにテストがあるか。
  3 自己申告の負債 SATD(storyB_t2_satd.parquet): 対のセッションで、止めの後に SATD の行を書いたか。
  4 人の指示での取り消し(undo.py の定義を対のセッションに当てる。undo.csv は集計だけなので、ここでは対のセッションの止めの後の人の発話に
    取り消しの言い回しがあるかだけを数える)。
  5 旧に戻った(新しく作れる印): 言葉が指す旧の部品が、止めの後に同じ人 × リポジトリのエージェントの Bash 呼び出しにまた出たか
    (同じセッション・後のセッション)。そのうち人がまた止めたか。
  各印について「対の数・人」「結べる対・人」「印が立った対」を表にし、MDE の見込み(率 p・人 n で 2.8 × sqrt(p(1−p)/n))を付ける。

使ったデータ
  data/derived/rq1eval_parts_pairs.parquet(E0)、file_rework_sessions.csv、testfail_outcomes_pairs.csv、storyB_t2_satd.parquet、
  tool_calls_cond.parquet、veto_labels.parquet、data/swe-chat/conversations.parquet

出力
  data/derived/rq1eval_debt_inventory.csv

再現手順
  docker compose run --rm -T app python analyses/rq1eval_debt/inventory.py
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/rq1eval_parts")
from parts import cmd_parts  # noqa: E402

D = "data/derived"
p = pd.read_parquet(f"{D}/rq1eval_parts_pairs.parquet")
p = p[p.stage > 0].reset_index(drop=True)
p["repo_l"] = p.repo_id.str.lower()
print(f"対 {len(p)}・人 {p.user_id.nunique()}・セッション {p.session_id.nunique()}")
rows = []


def add(name, unit, ok, hit, note=""):
    ok = pd.Series(ok, index=p.index).fillna(False).astype(bool)
    hit = pd.Series(hit, index=p.index).fillna(False).astype(bool) & ok
    n, u = ok.sum(), p[ok].user_id.nunique()
    rate = hit[ok].mean() if n else np.nan
    mde = 2.8 * np.sqrt(rate * (1 - rate) / u) if u and 0 < rate < 1 else np.nan
    rows.append({"印": name, "結ぶ単位": unit, "結べる対": n, "人": u, "印が立った対": hit.sum(),
                 "率": round(rate, 3) if n else None, "MDE の見込み(人で粗く)": round(mde, 3) if mde == mde else None, "注": note})


# 1 ファイルの手戻り
fr = pd.read_csv(f"{D}/file_rework_sessions.csv")
fr = fr.drop_duplicates("session_id").set_index("session_id")
okfr = fr.window_ok.astype(bool) & fr.has_next.astype(bool) & (fr.n_surv > 0)
ok1 = p.session_id.map(okfr).fillna(False)
hit1 = p.session_id.map(fr.any_rw).fillna(0) > 0
add("ファイルの手戻り", "セッション(対のセッション)", ok1, hit1,
    "file_rework.py。セッション単位で、止めの判断とは別のファイルの手戻りも混ざる")

# 2 次のセッションの最初のテスト
tf = pd.read_csv(f"{D}/testfail_outcomes_pairs.csv")
tfs = tf.drop_duplicates("s").set_index("s")
add("次のセッションの最初のテストの失敗", "セッション → 次のセッション", p.session_id.isin(tfs.index), p.session_id.map(tfs.y) == 1,
    "testfail_outcomes.py。止めの判断と関係のないテストも含む")

# 3 SATD
st = pd.read_parquet(f"{D}/storyB_t2_satd.parquet")
print("satd の列:", list(st.columns)[:20])
satd_col = "n_satd"
st = st.merge(p[["session_id", "ts"]].groupby("session_id").ts.min().rename("t0").reset_index(), on="session_id")
tcol = [c for c in st.columns if c in ("ts", "timestamp")][0]
st[tcol] = pd.to_datetime(st[tcol], utc=True).dt.tz_localize(None)
after = st[st[tcol] > st.t0]
ok3 = p.session_id.isin(after.session_id)
hit3 = p.session_id.isin(after[after[satd_col] > 0].session_id)
add("SATD(止めの後の編集で TODO・FIXME)", "セッションの中の編集", ok3, hit3, "storyB_t2_satd。止めの後に編集のあるセッションだけ")

c = duckdb.connect()
c.sql("set enable_progress_bar=false")
c.register("pp", p[["session_id", "ts"]])
# 4 人の指示での取り消し(止めの後の人の発話)
UNDO = re.compile(r"\b(revert|undo|roll ?back|reset)\b|元に戻|戻して|取り消", re.I)
up = c.sql("""select v.session_id, v.timestamp as t, v.content from 'data/swe-chat/conversations.parquet' v
              where v.turn_type='user_prompt' and v.session_id in (select session_id from pp)""").df()
up["t"] = pd.to_datetime(up.t, utc=True).dt.tz_localize(None)
up = up.merge(p[["session_id", "ts"]].rename(columns={"ts": "t0"}), on="session_id")
up = up[(up.t > up.t0)]
up["undo"] = up.content.fillna("").str.slice(0, 2000).map(lambda s: bool(UNDO.search(s)))
key = up.groupby(["session_id", "t0"]).undo.any()
hit4 = [key.get((r.session_id, r.ts), False) for r in p.itertuples()]
ok4 = [(r.session_id, r.ts) in key.index for r in p.itertuples()]
add("人の発話の取り消しの言い回し(止めの後、同じセッション)", "セッションの中の発話", ok4, hit4,
    "undo.py の言い回しだけ。git の取り消し操作は見ていない。止めの直しそのものへの言及が混ざる")

# 5 旧に戻った
tc = c.sql("""select session_id, user_id, lower(repo_id) as repo_l, timestamp as t, tool_call_id, command
              from 'data/derived/tool_calls_cond.parquet'
              where not is_entireio and tool_name='Bash' and timestamp is not null""").df()
tc["t"] = pd.to_datetime(tc.t, utc=True).dt.tz_localize(None)
tc = tc[pd.Series(list(zip(tc.user_id, tc.repo_l)), index=tc.index).isin(set(zip(p.user_id, p.repo_l)))].copy()
tc = tc.drop_duplicates(["session_id", "tool_call_id"])
tc["P"] = tc.command.map(cmd_parts)
rej = c.sql("select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'").df()
tc["rejected"] = pd.Series(list(zip(tc.session_id, tc.tool_call_id)), index=tc.index).isin(set(zip(rej.session_id, rej.tool_call_id)))
ok5s, hit5s, ok5l, hit5l, again = [], [], [], [], []
for r in p.itertuples():
    old = {x[1:] for x in r.anchor if x[0] == "旧"}
    g = tc[(tc.user_id == r.user_id) & (tc.repo_l == r.repo_l) & (tc.t > r.ts)]
    same, later = g[g.session_id == r.session_id], g[g.session_id != r.session_id]
    ok5s.append(bool(old) and len(same) >= 3)
    ok5l.append(bool(old) and len(later) >= 10)
    hs = same[same.P.map(lambda P: bool(P & old))] if old else same.iloc[:0]
    hl = later[later.P.map(lambda P: bool(P & old))] if old else later.iloc[:0]
    hit5s.append(len(hs) > 0)
    hit5l.append(len(hl) > 0)
    again.append(bool(pd.concat([hs, hl]).rejected.any()) if len(hs) + len(hl) else False)
add("旧に戻った(同じセッションの残り、3 回以上ある対)", "部品(言葉が指す旧)", ok5s, hit5s, "言葉が旧を指す対だけ")
add("旧に戻った(後のセッション、10 回以上ある対)", "部品(言葉が指す旧)", ok5l, hit5l, "言葉が旧を指す対だけ")
add("旧に戻って人がまた止めた", "部品(言葉が指す旧)", [a or b for a, b in zip(ok5s, ok5l)], again, "")

o = pd.DataFrame(rows)
o.to_csv(f"{D}/rq1eval_debt_inventory.csv", index=False)
print(o.to_string())

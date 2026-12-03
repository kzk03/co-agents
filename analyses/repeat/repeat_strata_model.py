"""Q5: repeat_strata.py にモデル(セッションで最も多い model)の層を足した版。
H1: 繰り返しの倍率(前に同じ行為を止めた人 ÷ 別の行為だけ止めた人)が、月や権限モードの違いで説明されないか。

層(月、セッションの主な権限モード、行為の大分類)ごとに「前に別の行為だけ止めた」側の止める率を出し、
「前に同じ行為を止めた」側が同じ層でその率だったら何件止めるか(期待値)と比べる(間接標準化)。
倍率 = 実際に止めた件数 ÷ 期待値。拒否だけ(中断を除く)の版も出す。区間は人単位のブートストラップ。
出力: data/derived/repeat_strata_model.csv
実行: docker compose run --rm -T app python analyses/repeat/repeat_strata.py
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import group  # noqa: E402

c = duckdb.sql("""select user_id, session_id, timestamp ts, action, outcome, perm_mode from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and action not in ('plan_approval','question') and timestamp is not null""").df()
c["grp"] = c.action.map(group)
c["veto"] = c.outcome.isin(["rejected", "interrupted"]).astype(int)
c["rej"] = (c.outcome == "rejected").astype(int)
st = c.groupby("session_id").ts.min()
mode = c.dropna(subset=["perm_mode"]).groupby("session_id").perm_mode.agg(lambda s: s.mode().iloc[0])
sg = c.groupby(["user_id", "session_id", "grp"]).agg(n=("veto", "size"), v=("veto", "sum"), rj=("rej", "sum")).reset_index()
sg["start"] = sg.session_id.map(st)
sg["month"] = sg.start.dt.strftime("%Y-%m")
sg["mode"] = sg.session_id.map(mode).map(lambda m: "default" if m == "default" else "記録なし" if pd.isna(m) else "auto 系・plan")
sm = duckdb.sql("""select session_id, mode() within group (order by model) model from 'data/swe-chat/conversations.parquet' where agent = 'Claude Code' and turn_type = 'assistant_response' and model is not null group by 1""").df().set_index("session_id").model
sg["model"] = sg.session_id.map(sm).fillna("不明")
sg = sg.sort_values(["user_id", "start"])

rows = []
for u, g in sg.groupby("user_id"):
    before, anyb = set(), False
    for s in g.drop_duplicates("session_id").sort_values("start").session_id:
        cur = g[g.session_id == s]
        for r in cur.itertuples():
            rows.append((u, r.grp, r.month, r.mode, r.model, "same" if r.grp in before else "other" if anyb else "none", r.n, r.v, r.rj))
        vg = set(cur[cur.v > 0].grp)
        before |= vg
        anyb = anyb or bool(vg)
d = pd.DataFrame(rows, columns=["user_id", "grp", "month", "mode", "model", "state", "n", "v", "rj"])
d = d[d.state != "none"]


def ratio(x, strata, col):
    ref = x[x.state == "other"].groupby(strata)[[col, "n"]].sum()
    rate = (ref[col] / ref.n).rename("rate")
    s = x[x.state == "same"].join(rate, on=strata)
    s = s.dropna(subset=["rate"])
    exp = (s.n * s.rate).sum()
    return s[col].sum() / exp if exp > 0 else np.nan


rng = np.random.default_rng(5)
users = d.user_id.unique()
idx = {x: g for x, g in d.groupby("user_id")}
out = []
for col, cname in [("v", "拒否 + 中断")]:
    for strata, sname in [(["grp"], "行為だけそろえる"), (["grp", "month"], "行為 × 月"), (["grp", "mode"], "行為 × モード"),
                          (["grp", "month", "mode"], "行為 × 月 × モード"), (["grp", "model"], "行為 × モデル"), (["grp", "model", "mode"], "行為 × モデル × モード")]:
        r0 = ratio(d, strata, col)
        bs = [ratio(pd.concat([idx[x] for x in rng.choice(users, len(users))]), strata, col) for _ in range(300)]
        out.append(dict(数え方=cname, そろえるもの=sname, 倍率=round(r0, 2), 下限=round(np.nanpercentile(bs, 2.5), 2),
                        上限=round(np.nanpercentile(bs, 97.5), 2)))
res = pd.DataFrame(out)
res.to_csv("data/derived/repeat_strata_model.csv", index=False)
pd.set_option("display.width", 200)
print(res.to_string(index=False))

# 行為ごと(層 = 月 × モデル)
print("\n== 行為ごとの倍率(層 = 行為 × モデル、区間は人単位のブートストラップ)")
for g in ["commit", "push", "テスト・ビルド", "ファイル編集", "サブエージェントの起動", "実行", "読み取り"]:
    x = d[d.grp == g]
    r0 = ratio(x, ["grp", "model"], "v")
    us = x.user_id.unique()
    ix = {k: gg for k, gg in x.groupby("user_id")}
    bs = [ratio(pd.concat([ix[k] for k in rng.choice(us, len(us))]), ["grp", "model"], "v") for _ in range(300)]
    print(f"  {g}: {r0:.2f} [{np.nanpercentile(bs, 2.5):.2f}, {np.nanpercentile(bs, 97.5):.2f}]")

# 図のために、行為ごとの倍率(行為だけそろえる / 行為 × モデル)を保存する
out2 = []
for g in ["commit", "push", "テスト・ビルド", "ファイル編集", "サブエージェントの起動", "実行", "読み取り"]:
    x = d[d.grp == g]
    us = x.user_id.unique()
    ix = {k: gg for k, gg in x.groupby("user_id")}
    for strata, sname in [(["grp"], "行為だけ"), (["grp", "model"], "行為 × モデル")]:
        r0 = ratio(x, strata, "v")
        bs = [ratio(pd.concat([ix[k] for k in rng.choice(us, len(us))]), strata, "v") for _ in range(300)]
        out2.append(dict(行為=g, そろえるもの=sname, 倍率=r0, 下限=np.nanpercentile(bs, 2.5), 上限=np.nanpercentile(bs, 97.5)))
pd.DataFrame(out2).round(3).to_csv("data/derived/repeat_by_action_model.csv", index=False)
print("保存: data/derived/repeat_by_action_model.csv")

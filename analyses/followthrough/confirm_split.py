"""止めた後に「そのまま実行」された場面(確認)の中を分ける。比べるために「変えて実行」も同じ指標で出す。

入力: data/derived/followthrough.parquet(followthrough.py の出力)の C(止められた)。窓は K=3。
各場面で、止めた呼び出し(t_unit)と、後で実行した呼び出し(t_follow = t_ans + lag_k3)の間を見る:
  same_raw   : 止めたコマンドと実行したコマンドが、引用符の中(コミットメッセージなど)まで同じか
  n_edit     : 間のファイル編集(file_edit)の数
  n_work     : 間のその他の作業(テスト・実行など、読むだけと待つを除く)の数
  n_prompt   : 間の人の発話の数
  secs       : 止めてから実行までの秒数
  reply_ok   : 止めた直後の人の返事(理由の文、無ければ次の発話)が短い了承か(ok / yes / go ahead / 続けて など)
確認の下位区分(上から順に当てる):
  先に直した     : 間にファイル編集がある(コードを直した後、メッセージも書き直すことが多いので先に見る)
  文面を直した   : same_raw でない(骨格は同じで、引用符の中だけ違う)
  先に別の作業   : 間に編集以外の作業がある
  見てから通した : 上のどれでもない(同じコマンドを、間に作業なしで実行)
出力: data/derived/confirm_split.parquet、confirm_split_samples.csv(確認用)
実行: docker compose run --rm -T app python analyses/followthrough/confirm_split.py
"""
import re

import duckdb
import pandas as pd

K = 3
SEED = 42
OK = re.compile(r"(?i)^\W*(ok(ay)?|yes|yep|yeah|sure|go( ahead)?|proceed|continue|do it|lgtm|approved?|fine|"
                r"はい|うん|いいよ|ok です|お願い|続けて|進めて|どうぞ)\W*$")
READ_LIKE = {"read", "read_only", "git_read", "wait", "web", "mcp"}

u = pd.read_parquet("data/derived/followthrough.parquet")
u = u[u.kind.str.startswith("C") & u.result_k3.isin(["そのまま実行", "変えて実行"]) & ~u.is_entireio].copy()
u["t_follow"] = u.t_ans + u[f"lag_k{K}"]

con = duckdb.connect()
con.register("u", u[["session_id"]].drop_duplicates())
calls = con.sql("""select c.session_id, c.turn_number t, c.timestamp ts, c.action, c.command, c.outcome
                   from 'data/derived/tool_calls_cond.parquet' c join u using (session_id)""").df()
up = con.sql("""select p.session_id, p.turn_number t, left(p.content, 300) content
                from 'data/swe-chat/conversations.parquet' p join u using (session_id)
                where p.agent = 'Claude Code' and p.turn_type = 'user_prompt'
                  and p.content not like '[Request interrupted%' and p.content not like '<%'""").df()
cg = {s: g.set_index("t").sort_index() for s, g in calls.groupby("session_id")}
ug = {s: g.set_index("t").sort_index() for s, g in up.groupby("session_id")}


def norm(s):
    return " ".join((s or "").split())


rows = []
for r in u.itertuples():
    g = cg[r.session_id]
    stop, fol = g.loc[r.t_unit], g.loc[r.t_follow]
    mid = g[(g.index > r.t_unit) & (g.index < r.t_follow)]
    p = ug.get(r.session_id)
    n_prompt = 0 if p is None else int(((p.index > r.t_unit) & (p.index < r.t_follow)).sum())
    reply = r.answer if isinstance(r.answer, str) and r.answer.strip() else None
    if reply is None and p is not None:
        nxt = p[p.index > r.t_unit]
        reply = nxt.content.iloc[0] if len(nxt) else ""
    rows.append({
        "same_raw": norm(stop.command) == norm(fol.command),
        "n_edit": int((mid.action == "file_edit").sum()),
        "n_work": int((~mid.action.isin(READ_LIKE | {"file_edit"})).sum()),
        "n_prompt": n_prompt,
        "secs": (fol.ts - stop.ts).total_seconds(),
        "reply": (reply or "")[:200],
        "reply_ok": bool(OK.match((reply or "").strip())),
        "stop_cmd": (stop.command or "")[:300],
        "follow_cmd": (fol.command or "")[:300],
    })
u = pd.concat([u.reset_index(drop=True), pd.DataFrame(rows)], axis=1)


def sub(r):
    if r.n_edit > 0:
        return "先に直した"
    if not r.same_raw:
        return "文面を直した"
    if r.n_work > 0:
        return "先に別の作業"
    return "見てから通した"


u["sub"] = u.apply(sub, axis=1)
u.to_parquet("data/derived/confirm_split.parquet", index=False)

pd.set_option("display.width", 220)
pd.set_option("display.max_columns", None)
ORDER = ["見てから通した", "文面を直した", "先に直した", "先に別の作業"]
for res in ["そのまま実行", "変えて実行"]:
    d = u[u.result_k3 == res]
    print(f"\n===== {res}: {len(d)} 場面 / {d.user_id.nunique()} 人 =====")
    t = d["sub"].value_counts().reindex(ORDER).fillna(0).astype(int)
    pu = pd.crosstab(d.user_id, d["sub"], normalize="index").mean().reindex(ORDER).fillna(0) * 100
    print(pd.DataFrame({"場面": t, "%": (t / t.sum() * 100).round(1), "1人1票 %": pu.round(1)}))
    print("指標の中央値(下位区分ごと):")
    print(d.groupby("sub")[["secs", "n_prompt", "n_edit", "n_work"]].median().reindex(ORDER).round(0))
    print("短い了承の返事の割合(%):", (d.groupby("sub").reply_ok.mean().reindex(ORDER) * 100).round(1).to_dict())
    if res == "そのまま実行":
        print("行為ごと(場面):")
        print(pd.crosstab(d.action, d["sub"]).reindex(columns=ORDER, fill_value=0))

smp = (u[u.result_k3 == "そのまま実行"].sample(frac=1, random_state=SEED).groupby("sub").head(6)
       [["sub", "action", "session_id", "t_unit", "t_follow", "secs", "n_prompt", "n_edit", "n_work", "reply_ok",
         "reply", "stop_cmd", "follow_cmd"]])
smp.to_csv("data/derived/confirm_split_samples.csv", index=False)
print("\n保存: data/derived/confirm_split.parquet", len(u), "行 / confirm_split_samples.csv", len(smp), "行")

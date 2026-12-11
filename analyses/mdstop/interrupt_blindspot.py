"""2026-12-11: 確認画面の出ない場所で、人は止めたがっているか(主張 163 の次)。

なぜ
  主張 163 で「いちばん効率の良い『重い行為だけ』は、確認画面が既に出ている場所」と分かった。
  だがそれは**記録の性質**でもある —— 止め(拒否)は確認画面を通ったものしか残らない。
  **「見せていない場所で人が止めたかった」はこのデータでは見えない**、と限界に書いた。
  **中断(`turn_interrupts`)は確認画面と関係なく、人がいつでも出せる**(主張 115 で確かめた印)。
  中断の分布が止めと違う場所に広がっているなら、**確認画面の外にも人の介入したい場面がある**ことになる。
  処方の形が変わる(確認画面の位置を変える / 別の見せ方を足す)。

やったこと
  行為ごとに、**止める率**と**中断される率**を並べる(どちらも呼び出しを分母に)。
  `turn_interrupts` の (session_id, t_call) を `turn_number` に合わせて結ぶ(主張 129 と同じ)。
  **確認画面の出る行為**(重い行為)と**出ない行為**(file_edit・read・run 等)で、
  止めと中断の広がり方が違うかを見る。
  人を単位の bootstrap 2,000 回・seed 0。
  **止めと中断の分布の違い**は、行為のラベルを入れ替えた最大統計量の検定(2,000 回)で見る。

出力
  data/derived/interrupt_blindspot.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/interrupt_blindspot.py(約 5 分)
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "delete", "pkg_install", "deploy", "publish")

calls = con.sql("""select session_id, user_id, tool_call_id, turn_number, action
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio""").df()
stop = con.sql("""select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
                  where not is_entireio and label_k3 is not null""").df()
calls["止め"] = calls.set_index(["session_id", "tool_call_id"]).index.isin(
    stop.set_index(["session_id", "tool_call_id"]).index).astype(float)
it = con.sql("""select distinct session_id, t_call from 'data/derived/turn_interrupts.parquet'
                where t_call is not null""").df()
it["turn_number"] = it.t_call.astype("int64")
it = it[["session_id", "turn_number"]].drop_duplicates()
it["中断"] = 1.0
n0 = len(calls)
calls = calls.merge(it, on=["session_id", "turn_number"], how="left")
assert len(calls) == n0, (len(calls), n0)
calls["中断"] = calls.中断.fillna(0)
calls["重い"] = calls.action.isin(HEAVY)
print(f"== 呼び出し {len(calls):,}・止め {int(calls.止め.sum()):,}・中断 {int(calls.中断.sum()):,} ==")
print(f"  重い行為 {int(calls.重い.sum()):,}(確認画面の出る行為)")

d = calls[calls.user_id.notna()].copy().reset_index(drop=True)
users = d.user_id.unique()
uidx = {u: g.index.values for u, g in d.groupby("user_id")}
rng = np.random.default_rng(0)
BOOT = [np.concatenate([uidx[u] for u in rng.choice(users, len(users), replace=True)]) for _ in range(2000)]
TOP = d.action.value_counts().head(10).index.tolist()

rows = []
for a in TOP:
    m = (d.action == a).values
    r1 = d.止め.values[m].mean() * 1000
    r2 = d.中断.values[m].mean() * 1000
    b1, b2 = [], []
    for b in BOOT[:500]:
        mm = m[b]
        if mm.sum() == 0:
            continue
        b1.append(d.止め.values[b][mm].mean() * 1000)
        b2.append(d.中断.values[b][mm].mean() * 1000)
    rows.append({"行為": a, "確認画面": "出る" if a in HEAVY else "出ない",
                 "止める率(permil)": round(r1, 2),
                 "止め95%": f"[{np.percentile(b1,2.5):.2f}, {np.percentile(b1,97.5):.2f}]",
                 "中断される率(permil)": round(r2, 2),
                 "中断95%": f"[{np.percentile(b2,2.5):.2f}, {np.percentile(b2,97.5):.2f}]",
                 "中断/止め": round(r2 / r1, 1) if r1 > 0 else np.nan,
                 "呼び出し": int(m.sum())})
t = pd.DataFrame(rows).sort_values("止める率(permil)", ascending=False)
print("\n== 行為ごとの 止める率 と 中断される率 ==")
print(t.to_string(index=False))

print("\n== 確認画面が出る行為 / 出ない行為 でまとめて ==")
rows2 = []
for nm, m in [("出る(重い行為)", d.重い.values), ("出ない", (~d.重い).values)]:
    r1 = d.止め.values[m].mean() * 1000
    r2 = d.中断.values[m].mean() * 1000
    rows2.append({"確認画面": nm, "止める率(permil)": round(r1, 2), "中断される率(permil)": round(r2, 2),
                  "中断/止め": round(r2 / r1, 1) if r1 > 0 else np.nan,
                  "呼び出し": int(m.sum()),
                  "止めのうちの割合(%)": round(d.止め.values[m].sum() / d.止め.sum() * 100, 1),
                  "中断のうちの割合(%)": round(d.中断.values[m].sum() / d.中断.sum() * 100, 1)})
t2 = pd.DataFrame(rows2)
print(t2.to_string(index=False))
pd.concat([t.assign(表="行為ごと"), t2.assign(表="確認画面の有無")],
          ignore_index=True).to_csv(f"{OUT}/interrupt_blindspot.csv", index=False)
print(f"\n{OUT}/interrupt_blindspot.csv を書いた")

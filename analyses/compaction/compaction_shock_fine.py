"""AAA5b: 会話の要約(compaction)をまたぐ「前に止めた行為をまたやる」を、細かい対象で作り直す。

背景
  AAA5(compaction_shock.py)は「前に止めた行為」を action_c(commit・push・file_edit 等の粗い種類)でしか
  判定しておらず、要約をまたぐと増えるとは言えなかった(claims #58、+1.9‰ だが要約前の傾きと同じ)。
  一方 claims #6〜8 は、対象を細かくする(プログラム名・ファイルの種類)ほど繰り返しが強く出ることを示した
  (同じプログラムの実行 2.8 倍)。要約という記憶を切る衝撃でも、粗い action_c では見えなかった繰り返しが、
  細かい対象では見えるかを確かめる(AAA5b、worklog の既存 TODO)。

何をしたか
  compaction_events.parquet(AAA5 が既に計算済み。要約の位置・窓・偽の要約、kind=real/placebo)をそのまま
  再利用し、二点走査(要約の位置探し)はやり直さない。
  「前に止めた行為」の判定だけを、action_c から repeat_fine.py と同じ細かい対象の鍵(lib/fine_keys.py の
  file_key・cmd_key: file_edit は拡張子の種類、それ以外はコマンドの最初のプログラム名)に差し替えて計算し直す。
  要約ごとに、窓の前(lo〜k_e)・後(k_e〜hi)で「前にこの細かい対象が止められたことがある呼び出し」の率を比べ、
  本物の要約と偽の要約の差の差を取る(compaction_shock.py の (a) と同じ比べ方)。

使ったデータ
  data/derived/compaction_events.parquet(キャッシュ再利用)、data/derived/tool_calls_cond.parquet、
  data/derived/turn_interrupts.parquet、lib/fine_keys.py

出力
  data/derived/compaction_shock_fine_did.csv

再現手順
  docker compose run --rm -T app python analyses/compaction/compaction_shock_fine.py(数分)
  前提: analyses/compaction/compaction_shock.py が既に compaction_events.parquet を出力済み
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from fine_keys import cmd_key, file_key  # noqa: E402

SEED, B = 0, 2000
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set threads=8")

# ---------------------------------------------------------------- 呼び出しの並びと細かい対象の鍵(compaction_shock.py の (2) を複製)
# key_fine は repeat_fine.py と全く同じ作り方・同じ行為の絞り込み(action in file_edit/run/bash_other/test_build/network)にする。
# 絞らずに全行為へ cmd_key を当てると、command の無い行為(read・subagent・tool:* 等)がすべて cmd_key(nan) の
# 同じ偽の鍵に潰れてしまう(気づいた事故。監査で発覚、下の worklog 参照)。
calls = con.sql("""select session_id, user_id, turn_number t, tool_name, file_path, action_c, outcome, command
  from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
calls = calls.sort_values(["session_id", "t"], kind="stable").reset_index(drop=True)
calls["k"] = calls.groupby("session_id").cumcount()
calls["stop"] = calls.outcome.isin(["rejected", "interrupted"])
FINE_ACTIONS = {"file_edit", "run", "bash_other", "test_build", "network"}
calls["has_fine_target"] = calls.action_c.isin(FINE_ACTIONS)
calls["key_fine"] = np.where(
    calls.has_fine_target,
    [file_key(f) if a == "file_edit" else cmd_key(m) for a, f, m in zip(calls.action_c, calls.file_path, calls.command)],
    None)

ti = con.sql("select session_id, t_call from 'data/derived/turn_interrupts.parquet' where t_call is not null").df()
ti = ti.groupby(["session_id", "t_call"]).size().rename("n_ti").reset_index()
calls = calls.merge(ti, left_on=["session_id", "t"], right_on=["session_id", "t_call"], how="left").drop(columns="t_call")
calls["stop"] = calls.stop | (calls.n_ti.fillna(0) > 0)

# ---------------------------------------------------------------- 前に止めた「細かい対象」(action_c → key_fine に差し替え)
# 分母(機会)も対象の無い行為(read 等)を含めると薄まるので、key_fine が付く行為だけで追う。
FC = calls[calls.has_fine_target].copy()
FC["prior_stopped_fine"] = False
had_any = FC.loc[FC.stop, "session_id"].unique()
for s, g in FC[FC.session_id.isin(had_any)].groupby("session_id"):
    stopped = set()
    ps = []
    for key, st in zip(g.key_fine, g.stop):
        ps.append(key in stopped)
        if st:
            stopped.add(key)
    FC.loc[g.index, "prior_stopped_fine"] = ps
print(f"対象のある行為(file_edit/run/bash_other/test_build/network) {len(FC):,} 件・"
      f"prior_stopped_fine=True {int(FC.prior_stopped_fine.sum()):,}({FC.prior_stopped_fine.mean() * 1000:.2f}‰)", flush=True)

# ---------------------------------------------------------------- 要約の窓(キャッシュ再利用。本物・偽の両方が入っている)
ev = pd.read_parquet("data/derived/compaction_allevents.parquet")
ev["is_placebo"] = ev.kind.str.startswith("偽")
ev["kind2"] = np.where(ev.is_placebo, "placebo", "real")
print(f"要約 {len(ev):,}(real {int((~ev.is_placebo).sum())}・placebo {int(ev.is_placebo.sum())})", flush=True)

cpos = {s: g.set_index("k").prior_stopped_fine for s, g in FC.groupby("session_id")}


def win_rate(session_id, lo, hi):
    s = cpos.get(session_id)
    if s is None:
        return np.nan, 0
    sub = s[(s.index >= lo) & (s.index < hi)]
    return (float(sub.mean()) if len(sub) else np.nan), len(sub)


rows = []
for r in ev.itertuples():
    before, n_b = win_rate(r.session_id, r.lo, r.k_e)
    after, n_a = win_rate(r.session_id, r.k_e, r.hi)
    rows.append(dict(session_id=r.session_id, user_id=r.user_id, kind=r.kind2, before=before, after=after, n_b=n_b, n_a=n_a))
E = pd.DataFrame(rows)
E = E[E.before.notna() & E.after.notna() & (E.n_b >= 5) & (E.n_a >= 5)].copy()
E["diff"] = E.after - E.before
print(f"使える要約(前後とも 5 回以上の窓) {len(E):,}(real {int((E.kind=='real').sum())}・placebo {int((E.kind=='placebo').sum())})", flush=True)

real = E[E.kind == "real"]
plac = E[E.kind == "placebo"]
print(f"real: 前 {real.before.mean()*1000:.2f}‰ → 後 {real.after.mean()*1000:.2f}‰(差 {real['diff'].mean()*1000:+.2f})", flush=True)
print(f"placebo: 前 {plac.before.mean()*1000:.2f}‰ → 後 {plac.after.mean()*1000:.2f}‰(差 {plac['diff'].mean()*1000:+.2f})", flush=True)

pt = real["diff"].mean() - plac["diff"].mean()
users = np.union1d(real.user_id.unique(), plac.user_id.unique())
boots = []
for _ in range(B):
    u = rng.choice(users, size=len(users), replace=True)
    cnt = pd.Series(u).value_counts()
    r2 = real.assign(w=real.user_id.map(cnt).fillna(0))
    p2 = plac.assign(w=plac.user_id.map(cnt).fillna(0))
    rm = (r2["diff"] * r2.w).sum() / r2.w.sum() if r2.w.sum() > 0 else np.nan
    pm = (p2["diff"] * p2.w).sum() / p2.w.sum() if p2.w.sum() > 0 else np.nan
    boots.append(rm - pm)
boots = np.array([b for b in boots if np.isfinite(b)])
lo95, hi95 = np.percentile(boots, [2.5, 97.5])
print(f"\n差の差(細かい対象、人を単位の bootstrap {B}・seed {SEED}): {pt*1000:+.2f}‰ [{lo95*1000:+.2f}, {hi95*1000:+.2f}]"
      f"(人 {len(users)})", flush=True)

pd.DataFrame([dict(指標="前に止めた細かい対象をまたやる率", real_n=len(real), placebo_n=len(plac),
                    real_before=real.before.mean() * 1000, real_after=real.after.mean() * 1000,
                    placebo_before=plac.before.mean() * 1000, placebo_after=plac.after.mean() * 1000,
                    差の差=pt * 1000, lo95=lo95 * 1000, hi95=hi95 * 1000, 人=len(users))]
             ).to_csv("data/derived/compaction_shock_fine_did.csv", index=False)
print("done", flush=True)

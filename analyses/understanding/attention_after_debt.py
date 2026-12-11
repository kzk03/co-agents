"""TTT1: エージェントのコードに負債(後のバグ修正・取り消し)が出た場所で、その後に人の振る舞い(手を入れる)が変わるか。
「問題が起きた場所に人が後から目を向ける」を行動で確かめる。

何をしたか
  1. 負債の出来事: debt_churn.parquet の agent_only かつ debt_strict の書き込み W。出来事の時刻 T = それを直したコミット
     (bug_msg_sha / bug_prompt_sha / revert_prompt_sha / revert_msg_sha の最初のもの)の commit_date。
     場所 = repo × dir1(相対パスの 1 段目。直下は (root))。同じ場所の最初の出来事だけを使う。
  2. 人が手を入れた窓: comprehension_windows.parquet の編集窓(発話 i-1 と i の間のエージェントの編集)ごとに、次のどれかがあれば 1
       中断   turn_interrupts の t_next が発話 i(中断の直後の発話が窓を閉じる)
       拒否   窓の中の file_edit が rejected(確認画面で拒否)
       指摘   review_remarks.parquet の R1 漏れ・R2 余計・R4 置き方(精度 4〜6 割)
       理解   comprehension の hit(理解要求)
     窓の時刻 = その窓を閉じる発話の timestamp。
  3. 比べ方(差の差): 出来事のあった repo の中で、窓を「出来事の場所か / 同じ repo の他の場所か」×「T の前か / 後か」に分け、
     (場所の後 − 場所の前) − (他の後 − 他の前)。repo ごとに出して repo を 1 票とした平均と、repo 単位の bootstrap(2000 回, seed 0)。
     4 つの升すべてに窓が 5 以上ある repo だけ。中断・拒否だけの版(印の精度が高い)も出す。
入力: data/derived/debt_churn.parquet(debt_churn.py), data/swe-chat/commits.parquet, data/swe-chat/conversations.parquet,
      data/derived/comprehension_windows.parquet(comprehension.py), data/derived/review_remarks.parquet(review_remarks.py),
      data/derived/turn_interrupts.parquet, data/derived/tool_calls_cond.parquet
出力: data/derived/attention_after_debt.csv(repo ごとの 4 升の窓数と率)
再現: debt_churn.py・comprehension.py・review_remarks.py の後に
      docker compose run --rm -T app python analyses/understanding/attention_after_debt.py
結果(2026-12-03): 出来事 153 場所・75 repo、4 升そろう 89 場所・46 repo。差の差 any +0.65pt [-0.98, +2.45](上がった repo 19/46)、
  中断・拒否だけ +0.62pt [-0.56, +1.96](16/46)。人が手を入れる率は前後とも約 3% で、負債の後に増えるとは言えない。
"""
import duckdb
import numpy as np
import pandas as pd

INJ = (r"^\s*(<|\[Request interrupted|Caveat:|This session is being continued|# AGENTS\.md|>>>|Planned action JSON"
       r"|Assess the exact|The following is the Codex|The Codex agent has requested|Reviewed Codex session id"
       r"|\[\d+\] |\{|Warning: The maximum|# In app browser|Some conversation entries were omitted)")
con = duckdb.connect()


def d1(p):
    return p.split("/")[0] if "/" in p else "(root)"


# ---- 負債の出来事 ----
D = pd.read_parquet("data/derived/debt_churn.parquet")
D = D[(D.attr == "agent_only") & D.debt_strict].copy()
D["fix"] = D[["bug_msg_sha", "bug_prompt_sha", "revert_prompt_sha", "revert_msg_sha"]].bfill(axis=1).iloc[:, 0]
cd = con.sql("select commit_sha, max(commit_date) d from 'data/swe-chat/commits.parquet' group by 1").df()
cd["d"] = pd.to_datetime(cd.d, utc=True)
D = D.merge(cd.rename(columns={"commit_sha": "fix", "d": "T"}), on="fix", how="left").dropna(subset=["T"])
D["dir1"] = D.path.map(d1)
EV = D.groupby(["repo_id", "dir1"]).T.min().reset_index()
print("負債の出来事(agent_only・debt_strict、場所ごとの最初):", len(EV), "場所 /", EV.repo_id.nunique(), "repo")

# ---- 窓と人が手を入れた印 ----
P = con.sql(f"""select session_id, turn_number t, timestamp ts from 'data/swe-chat/conversations.parquet'
  where agent='Claude Code' and turn_type='user_prompt' and coalesce(repo_id,'')<>'entireio/cli'
    and not regexp_matches(content, '{INJ}')
    and session_id not in (select distinct session_id from 'data/derived/tool_calls_cond.parquet' where is_entireio)""").df()
P = P.sort_values(["session_id", "t"]).reset_index(drop=True)
P["i"] = P.groupby("session_id").cumcount()
P["ts"] = pd.to_datetime(P.ts, utc=True)
W = pd.read_parquet("data/derived/comprehension_windows.parquet")
W = W[W.repo_id.isin(set(EV.repo_id))].merge(P[["session_id", "i", "t", "ts"]], on=["session_id", "i"], how="left")
ti = con.sql("select distinct session_id, t_next::bigint t from 'data/derived/turn_interrupts.parquet' where t_next is not null").df()
intr = set(zip(ti.session_id, ti.t))
rj = con.sql("""select session_id, turn_number t from 'data/derived/tool_calls_cond.parquet'
  where action='file_edit' and outcome='rejected'""").df().sort_values("t")
rj = pd.merge_asof(rj, P[["session_id", "t", "i"]].rename(columns={"t": "tc"}).sort_values("tc"), left_on="t", right_on="tc",
                   by="session_id", direction="forward", allow_exact_matches=False)
rej = set(zip(rj.session_id, rj.i.dropna().astype(int))) if len(rj) else set()
RR = pd.read_parquet("data/derived/review_remarks.parquet")
rev = set(zip(RR[RR.cat.isin(["R1_漏れ", "R2_余計", "R4_置き方"])].session_id, RR[RR.cat.isin(["R1_漏れ", "R2_余計", "R4_置き方"])].i))
key = list(zip(W.session_id, W.i))
W["stop"] = [(s, t) in intr for s, t in zip(W.session_id, W.t)] | np.array([k in rej for k in key])
W["any"] = W.stop | np.array([k in rev for k in key]) | W.hit
W = W.drop_duplicates(["session_id", "i", "dir1"])
W = W.merge(EV, on="repo_id", suffixes=("", "_ev"))
W["here"] = W.dir1 == W.dir1_ev
W["after"] = W.ts > W["T"]
print("出来事のある repo の窓(場所×出来事の組):", len(W))

res = []
for (rp, a), g in W.groupby(["repo_id", "dir1_ev"]):
    c = g.groupby(["here", "after"]).agg(n=("any", "size"), any_=("any", "mean"), stop=("stop", "mean"))
    if len(c) < 4 or c.n.min() < 5:
        continue
    row = {"repo_id": rp, "area": a}
    for (h, af), r in c.iterrows():
        tag = ("here" if h else "other") + ("_after" if af else "_before")
        row.update({f"n_{tag}": r.n, f"any_{tag}": r.any_, f"stop_{tag}": r.stop})
    for m in ["any", "stop"]:
        row[f"did_{m}"] = (row[f"{m}_here_after"] - row[f"{m}_here_before"]) - (row[f"{m}_other_after"] - row[f"{m}_other_before"])
    res.append(row)
R = pd.DataFrame(res)
R.to_csv("data/derived/attention_after_debt.csv", index=False)
print("4 升すべてに窓 5 以上の(repo, 場所):", len(R), "/ repo", R.repo_id.nunique() if len(R) else 0)
if len(R):
    rng = np.random.default_rng(0)
    rb = R.groupby("repo_id")[["did_any", "did_stop"]].mean()
    for m in ["did_any", "did_stop"]:
        v = rb[m].values
        bs = [rng.choice(v, len(v)).mean() for _ in range(2000)]
        print(f"{m}: repo 平均 {v.mean() * 100:+.2f}pt [{np.percentile(bs, 2.5) * 100:+.2f}, {np.percentile(bs, 97.5) * 100:+.2f}]  上がった repo {int((v > 0).sum())}/{len(v)}")
    cols = [c for c in R.columns if c.startswith("any_") or c.startswith("n_")]
    print("\n4 升の率(repo 平均):")
    print((R[cols].mean()).to_string(float_format=lambda v: f"{v:.3f}"))

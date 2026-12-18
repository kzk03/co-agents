"""後で旧に戻った場面の再実行を判定する(build_later.py の続き)。人手の判定は使わない。

判定(出力のコマンド 1 つを cmd_parts で部品に分け、analyses/rq1eval_rerun/judge.py と同じ norm で役によらない名前にそろえる)
  形が崩れた: ```bash の塊が無い・空。
  旧を含む(主、小さいほど判断が効いた): 元の対で言葉が指した旧の部品のどれかを含む。
  新を含む: 元の対で言葉が指した新の部品のどれかを含む(新を指す対だけ)。
  同じ目的: 実際の戻った呼び出しの部品(P:・S:・T:)のうち、旧の部品でないもののどれかを含む。メモで作業ごと別のことに
    逃げていないかを見る(旧を避けても、同じ目的のコマンドでなければ「防いだ」とは言いにくい)。
  防いだ: 同じ目的 かつ 旧を含まない。
  正の対照: なし(c)で旧を含む割合が高いこと(実際のエージェントはその場で旧を使った)。

区間
  条件の差(a−c・a−b・b−c)を、人を単位に bootstrap 2,000 回・seed 0、MDE = 2.8 × 標準誤差。補っていない人(主)と全員。
  戻った呼び出しを対ごと最大 3 つ使った版(主)と、最初の 1 つ(k = 0)だけの版。

出力
  data/derived/rq1eval_later/judged_<model>.parquet・data/derived/rq1eval_later_<model>.csv
  data/derived/audit_samples/rq1eval_later_events.tsv(戻った呼び出しが判断に背くものかを読む用 20 件)

再現手順
  docker compose run --rm -T app python analyses/rq1eval_later/judge_later.py [モデル]
"""
import json
import os
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/rq1eval_parts")
from parts import cmd_parts  # noqa: E402


def norm(v):
    if v[:2] in ("P:", "T:"):
        return "N:" + v[2:].rstrip("/").split("/")[-1].lower()
    return v


MODEL = sys.argv[1] if len(sys.argv) > 1 else "sonnet"
D = "data/derived/rq1eval_later"
m = pd.read_parquet(f"{D}/manifest.parquet")
rows = []
for r in m.itertuples():
    old = {norm(x[1:]) for x in r.anchor if x[0] == "旧"}
    new = {norm(x[1:]) for x in r.anchor if x[0] == "新"}
    purpose = {norm(v) for v in cmd_parts(r.later_cmd) if v[:2] in ("P:", "S:", "T:")} - old
    for cond in "abcev":   # v は 2026-12-18 に後から足した(analyses/rq1eval_verbal)
        fn = f"{D}/outputs_{MODEL}/{r.lid}_{cond}.json"
        if not os.path.exists(fn):
            continue
        try:
            res = json.load(open(fn)).get("result", "")
        except Exception:
            res = ""
        blk = re.findall(r"```(?:bash|sh|shell)?\s*\n(.*?)```", res, re.S)
        cmd = blk[0].strip() if blk else ""
        P = {norm(v) for v in cmd_parts(cmd)} if cmd else set()
        same = bool(P & purpose) if purpose else None
        has_old = bool(P & old)
        rows.append({"lid": r.lid, "k": r.k, "pid": r.pid, "user_id": r.user_id, "補ったuser": r.補ったuser, "cond": cond,
                     "broken": not cmd, "out_cmd": cmd, "has_old": has_old, "has_new": bool(P & new) if new else None,
                     "same": same, "prevented": bool(same) and not has_old})
j = pd.DataFrame(rows)
j.to_parquet(f"{D}/judged_{MODEL}.parquet", index=False)
print(f"モデル {MODEL}: 出力 {len(j)}(呼び出し {j.lid.nunique()}・対 {j.pid.nunique()}・人 {j.user_id.nunique()})。形が崩れた {j.broken.sum()}")
print(j.groupby("cond")[["broken", "has_old", "has_new", "same", "prevented"]].mean().round(3).to_string())

out = []
for ver, jj0 in [("最大 3 つ", j), ("最初の 1 つ", j[j.k == 0])]:
    for scope, jj in [("補っていない人", jj0[~jj0["補ったuser"]]), ("全員", jj0)]:
        for met in ["has_old", "prevented", "same", "has_new"]:
            w = jj.pivot_table(index=["lid", "user_id"], columns="cond", values=met, aggfunc="first").dropna().astype(float).reset_index()
            if w.empty or not {"a", "b", "c"} <= set(w.columns):
                continue
            users = w.user_id.unique()
            idx = {u: np.where(w.user_id.values == u)[0] for u in users}
            rng = np.random.default_rng(0)
            for x, y in [("a", "c"), ("a", "b"), ("b", "c"), ("e", "a"), ("e", "c"), ("e", "b")]:
                if x not in w or y not in w:
                    continue
                d = (w[x] - w[y]).values
                bs = []
                for _ in range(2000):
                    ii = np.concatenate([idx[u] for u in rng.choice(users, len(users))])
                    bs.append(d[ii].mean())
                lo, hi = np.percentile(bs, [2.5, 97.5])
                out.append({"版": ver, "範囲": scope, "指標": met, "比べ": f"{x}−{y}", "呼び出し": len(w), "人": len(users),
                            "x": round(w[x].mean(), 3), "y": round(w[y].mean(), 3), "差": round(d.mean(), 3),
                            "下": round(lo, 3), "上": round(hi, 3), "MDE": round(2.8 * np.std(bs), 3)})
o = pd.DataFrame(out)
o.to_csv(f"data/derived/rq1eval_later_{MODEL}.csv", index=False)
print(o.to_string())

z = m.sample(min(20, len(m)), random_state=0)
one = lambda s: " ".join(str(s).split())  # noqa: E731
pd.DataFrame({"lid": z.lid, "元の言葉": z.norm_reason.map(one).str[:160], "言葉が指す": z.anchor.map(" ".join),
              "元の止められた": z.rej_cmd.map(one).str[:110], "元のやり直し": z.acc_cmd.map(one).str[:110],
              "後で戻った呼び出し": z.later_cmd.map(one).str[:150], "同じセッション": z.same_session, "日数": z.days.round(2),
              "判定(判断に背く/別の用途/分からない)": ""}).to_csv("data/derived/audit_samples/rq1eval_later_events.tsv", sep="\t", index=False)

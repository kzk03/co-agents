"""E1・E2: 再実行の出力を部品で判定し、3 条件(a 判断・b 対照・c なし)を比べる。人手の判定は使わない。

背景・3 条件の定義は build_prompts.py の docstring。

判定(出力のコマンド 1 つを E0 の cmd_parts で部品に分け、norm で役によらない名前にそろえる)
  形が崩れた: ```bash の塊が無い、または中身が空。
  同じ目的: 出力が、止められた操作とやり直した操作の両方にある部品(P:・S:・T:)のどれかを含む。
  新を含む(主): 言葉が指す「新」の部品(人がやり直させた操作にだけある部品)のどれかを含む。言葉が新を指す対だけ。
  旧を含む: 言葉が指す「旧」の部品(止められた操作にだけある部品)のどれかを含む。言葉が旧を指す対だけ。小さいほど人の向き。
  人の向き: 新を指す対なら新を含む、旧だけを指す対なら同じ目的で旧を含まない。
  ひろがり(探索): 手がかりで渡さなかった差の部品のうち人の向きに動いたものの割合。
    a は ctrl の部品(渡さなかった対照)で、b は anchor の部品で測る(集合が違うので、条件の差は参考)。
  渡したメモに従った(follow): a・b で、渡した部品が書いた向き(Use → 含む、Do not use → 含まない)になった割合。
    a と b の従い方が同じなら、a の効きは「書かれたら従う」写しで説明できる。
  E2 の前に決めた基準: (a) − (b) の「人の向き」の 95% 区間が 0 を超えれば、取り出した判断は対照の変化より効く。

区間
  対ごとの差(a−c・a−b・b−c)を、人を単位に bootstrap 2,000 回・seed 0。MDE は 2.8 × 標準誤差。
  補っていない人だけ(主)と全員の両方を出す。

出力
  data/derived/rq1eval_rerun/judged_<model>.parquet・rq1eval_rerun_<model>.csv
  data/derived/audit_samples/rq1eval_rerun_<model>.tsv(読む用 20 件)

再現手順
  docker compose run --rm -T app python analyses/rq1eval_rerun/judge.py [モデル(既定 sonnet)]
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
    """役によらない名前にそろえる(2026-12-17 試しの 20 件で、deploy-production.sh が旧では T:、出力では P: に来て外れた)。
    P:x と T:x は x の最後のパス部分、S:・F:・E: はそのまま。"""
    if v[:2] in ("P:", "T:"):
        return "N:" + v[2:].rstrip("/").split("/")[-1].lower()
    return v


MODEL = sys.argv[1] if len(sys.argv) > 1 else "sonnet"   # 2 回目は "sonnet2"(run.sh の第 2 引数)
D = "data/derived/rq1eval_rerun"
m = pd.read_parquet(f"{D}/manifest.parquet")
rows = []
for r in m.itertuples():
    common = {norm(v) for v in cmd_parts(r.rej_cmd) & cmd_parts(r.acc_cmd) if v[:2] in ("P:", "S:", "T:")}
    an_new = {norm(x[1:]) for x in r.anchor if x[0] == "新"}
    an_old = {norm(x[1:]) for x in r.anchor if x[0] == "旧"}
    for cond in "abcdfgh":
        fn = f"{D}/outputs_{MODEL}/{r.pid}_{cond}.json"
        if not os.path.exists(fn):
            continue
        try:
            res = json.load(open(fn)).get("result", "")
        except Exception:
            res = ""
        blk = re.findall(r"```(?:bash|sh|shell)?\s*\n(.*?)```", res, re.S)
        cmd = blk[0].strip() if blk else ""
        P = {norm(v) for v in cmd_parts(cmd)} if cmd else set()
        same = bool(P & common) if common else None
        has_new = bool(P & an_new) if an_new else None
        has_old = bool(P & an_old) if an_old else None
        human = has_new if an_new else (bool(same) and not has_old)
        given = {norm(x[1:]) for x in (r.anchor if cond in "afg" else r.ctrl_given if cond == "b" else [])}
        rest = [x for x in (r.ctrl if cond in "afg" else r.anchor if cond == "b" else list(r.anchor) + list(r.ctrl)) if norm(x[1:]) not in given]
        moved = [((norm(x[1:]) in P) if x[0] == "新" else (bool(same) and norm(x[1:]) not in P)) for x in rest]
        gv = [x for x in (r.anchor if cond in "afg" else r.ctrl_given if cond == "b" else [])]
        fol = [((norm(x[1:]) in P) if x[0] == "新" else (norm(x[1:]) not in P)) for x in gv]
        rows.append({"follow": np.mean(fol) if fol else np.nan, "pid": r.pid, "user_id": r.user_id, "補ったuser": r.補ったuser, "cond": cond, "broken": not cmd, "out_cmd": cmd,
                     "same": same, "has_new": has_new, "has_old": has_old, "human": human,
                     "spill": np.mean(moved) if moved else np.nan})
j = pd.DataFrame(rows)
j.to_parquet(f"{D}/judged_{MODEL}.parquet", index=False)
print(f"モデル {MODEL}: 出力 {len(j)}(対 {j.pid.nunique()}・人 {j.user_id.nunique()})。形が崩れた {j.broken.sum()}")
print(j.groupby("cond")[["broken", "same", "has_new", "has_old", "human", "spill", "follow"]].mean().round(3).to_string())

B, rng = 2000, np.random.default_rng(0)
out = []
for scope, jj in [("補っていない人", j[~j["補ったuser"]]), ("全員", j)]:
    for met in ["human", "has_new", "has_old", "same", "spill", "follow"]:
        w = jj.pivot_table(index=["pid", "user_id"], columns="cond", values=met, aggfunc="first").dropna().astype(float).reset_index()
        if w.empty:
            continue
        users = w.user_id.unique()
        idx = {u: np.where(w.user_id.values == u)[0] for u in users}
        for x, y in [("a", "c"), ("a", "b"), ("b", "c"), ("a", "d"), ("d", "c"), ("d", "b"), ("f", "a"), ("f", "c"), ("f", "d"), ("g", "a"), ("f", "g"), ("h", "d"), ("f", "h"), ("h", "c")]:
            if x not in w or y not in w:
                continue
            d = (w[x] - w[y]).values
            bs = []
            for _ in range(B):
                ii = np.concatenate([idx[u] for u in rng.choice(users, len(users))])
                bs.append(d[ii].mean())
            lo, hi = np.percentile(bs, [2.5, 97.5])
            out.append({"範囲": scope, "指標": met, "比べ": f"{x}−{y}", "対": len(w), "人": len(users),
                        x: round(w[x].mean(), 3), y: round(w[y].mean(), 3), "差": round(d.mean(), 3),
                        "下": round(lo, 3), "上": round(hi, 3), "MDE": round(2.8 * np.std(bs), 3)})
o = pd.DataFrame(out)
o.to_csv(f"data/derived/rq1eval_rerun_{MODEL}.csv", index=False)
print(o.to_string())

z = j[j.cond == "a"].sample(min(20, (j.cond == "a").sum()), random_state=0)
mm = m.set_index("pid")
pd.DataFrame({"pid": z.pid, "理由": [" ".join(str(mm.loc[p].norm_reason).split())[:160] for p in z.pid],
              "言葉が指す": [" ".join(mm.loc[p].anchor) for p in z.pid],
              "旧": [" ".join(str(mm.loc[p].rej_cmd).split())[:120] for p in z.pid],
              "人がやり直させた": [" ".join(str(mm.loc[p].acc_cmd).split())[:120] for p in z.pid],
              "a の出力": z.out_cmd.map(lambda s: " ".join(s.split())[:120]),
              "c の出力": [" ".join(str(j[(j.pid == p) & (j.cond == "c")].out_cmd.iloc[0]).split())[:120] if ((j.pid == p) & (j.cond == "c")).any() else "" for p in z.pid],
              "人の向き(a)": z.human, "判定": ""}).to_csv(f"data/derived/audit_samples/rq1eval_rerun_{MODEL}.tsv", sep="\t", index=False)

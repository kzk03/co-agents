"""DDD1: 「自分で commit する」は行動に出ているか(Human.md の項目を行動で確かめる)。
セッションごとに、そのセッションに結びつく commit があるか(checkpoints.session_pks × commit_shas)と、エージェントが git_commit を通したかを見る。
  人が自分で commit したセッション = 結びつく commit があり、エージェントの git_commit が 1 回も通っていない
commit を止めたことのある人について、最初に commit を止めた時刻の前と後のセッション(そのセッション自体は除く)で、
commit のあるセッションのうち「人が自分で commit した」割合を比べる。止めた理由の文に「自分でやる」の言い回しがある人と無い人で分ける。
出力: data/derived/self_commit.csv
実行: docker compose run --rm -T app python analyses/humanmd/self_commit.py
"""
import re

import sys

import duckdb
import numpy as np
import pandas as pd

SELF = r"(?i)\b(myself|i'?ll (do|run|handle|commit|push|merge)|i will|let me|manually)\b|自分で"
sys.path.insert(0, "lib")
from self_commit import sessions  # noqa: E402

con = duckdb.connect()
s = sessions(con)  # lib/self_commit.py(結びつくどのセッションでもエージェントが commit していない checkpoint だけを人の commit とする)
print(f"commit が起きたセッション {len(s)}、うち人が自分で commit した {s.self.mean()*100:.1f}%")
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外") & (v.act == "git_commit")].copy()
v["selfword"] = v.reason_text.fillna("").astype(str).map(lambda x: bool(re.search(SELF, x)))
first = v.sort_values("ts").groupby("user_id").agg(s0=("session_id", "first"), t0=("ts", "first"), selfword=("selfword", "any"))
rows = []
for u, (s0, t0, sw) in first.iterrows():
    su = s[(s.user_id == u) & (s.session_id != s0)]
    b, a = su[su.st < t0], su[su.st > t0]
    if len(b) >= 2 and len(a) >= 2:
        rows.append(dict(組="「自分で」と言った" if sw else "言っていない", user_id=u, 前=b.self.mean() * 100, 後=a.self.mean() * 100))
d = pd.DataFrame(rows)
d["変化"] = d.後 - d.前
rng = np.random.default_rng(51)
out = []
for g, x in d.groupby("組"):
    bs = [x.変化.sample(len(x), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)]
    out.append(dict(組=g, 人数=len(x), 前=round(x.前.mean(), 1), 後=round(x.後.mean(), 1), 変化=round(x.変化.mean(), 1),
                    下限=round(np.percentile(bs, 2.5), 1), 上限=round(np.percentile(bs, 97.5), 1)))
res = pd.DataFrame(out)
res.to_csv("data/derived/self_commit.csv", index=False)
print("\ncommit を止めた人の、最初に止めた前後で「人が自分で commit した」セッションの割合(%、前後とも 2 セッション以上)")
print(res.to_string(index=False))
print("\n「自分で」の言い回しのある commit の止め:", int(v.selfword.sum()), "件 /", v[v.selfword].user_id.nunique(), "人")
for x in v[v.selfword].reason_text.head(6):
    print("  ", re.sub(r"\s+", " ", str(x))[:100])
# 時期の流れ(全員): 月ごとの「人が自分で commit した」割合
s["month"] = pd.to_datetime(s.st, utc=True).dt.strftime("%Y-%m")
print("\n月ごとの、commit が起きたセッションのうち人が自分で commit した割合(%)")
print((s.groupby("month").self.agg(["size", "mean"]).assign(mean=lambda x: (x["mean"] * 100).round(1))).T.to_string())

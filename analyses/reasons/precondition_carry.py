"""CCC2: 「先にテストを」と commit を止めた後、その人の後のセッションでエージェントは commit の前にテストを流すようになるか。
commit の呼び出しごとに tested(同じセッションでそれより前にテスト・ビルドを流したか)を見る。
人ごとに、最初に「テスト」の前提で commit を止めた時刻を区切りにして、それより前と後のセッション(区切りのセッション自体は除く)で
tested の割合を比べる。対照: テスト以外の理由で commit を止めた人(最初の止めの時刻で同じように区切る)。
(2026-12-03: テストの判定を preconditions.py と同じ改訂版にした。ファイルを誤って空にしたので、会話の記録から書き直した。)
出力: data/derived/precondition_carry.csv
実行: docker compose run --rm -T app python analyses/reasons/precondition_carry.py
"""
import re

import duckdb
import numpy as np
import pandas as pd

TEST = (r"(?i)\b(fail(ing|ed|s)?|pass(ing)?|run|add(ed)?|write|create|cover|regression|negative|unit|integration|e2e)\b[^.]{0,25}\btests?\b"
        r"|\btests?\b[^.]{0,15}\b(fail(ing|ed|s)?|pass(es|ing)?|first|before)\b|\btest (it|this|them)\b"
        r"|テスト[^。]{0,10}(落ち|通|追加|書|流)|(落ち|通|追加|書|流)[^。]{0,10}テスト")  # 2026-12-03 改訂: preconditions.py と同じ
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外") & (v.act == "git_commit")].copy()
v["test"] = v.reason_text.fillna("").astype(str).map(lambda s: bool(re.search(TEST, s)))
c = duckdb.sql("""select user_id, session_id, timestamp ts, tested from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and action = 'git_commit' and outcome = 'ok'""").df()
st = c.groupby("session_id").ts.min()
rows = []
for grp, vv in [("テストの前提で止めた", v[v.test]), ("ほかの理由で止めた", v[~v.test & ~v.user_id.isin(v[v.test].user_id)])]:
    first = vv.sort_values("ts").groupby("user_id").agg(s0=("session_id", "first"), t0=("ts", "first"))
    for u, (s0, t0) in first.iterrows():
        cu = c[(c.user_id == u) & (c.session_id != s0)]
        cu = cu.assign(after=cu.session_id.map(st) > t0)
        b, a = cu[~cu.after], cu[cu.after]
        if len(b) >= 3 and len(a) >= 3:
            rows.append(dict(組=grp, user_id=u, 前=b.tested.mean() * 100, 後=a.tested.mean() * 100, n前=len(b), n後=len(a)))
d = pd.DataFrame(rows)
d["変化"] = d.後 - d.前
rng = np.random.default_rng(31)
out = []
for g, x in d.groupby("組"):
    bs = [x.変化.sample(len(x), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)]
    out.append(dict(組=g, 人数=len(x), 前=round(x.前.mean(), 1), 後=round(x.後.mean(), 1), 変化=round(x.変化.mean(), 1),
                    下限=round(np.percentile(bs, 2.5), 1), 上限=round(np.percentile(bs, 97.5), 1)))
res = pd.DataFrame(out)
res.to_csv("data/derived/precondition_carry.csv", index=False)
pd.set_option("display.width", 200)
print("commit の前に同じセッションでテスト・ビルドを流していた割合(%、人ごとの平均、前後とも 3 回以上 commit した人)")
print(res.to_string(index=False))
print(f"\n(全体の commit {len(c)} 件で tested の割合 {c.tested.mean()*100:.1f}%)")
# 止めた時点で、すでにテスト・ビルドを流していたか(テストの前提で止めた / ほかの理由で止めた)
print("\n止めた commit の時点で、同じセッションでテスト・ビルドを流していた割合(%)")
print((v.groupby("test").tested.agg(["size", "mean"]).assign(mean=lambda x: (x["mean"] * 100).round(1))
       .rename(index={True: "テストの前提で止めた", False: "ほかの理由で止めた"}, columns={"size": "件数", "mean": "流していた%"})).to_string())

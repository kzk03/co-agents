"""H2・H3: 繰り返しの間隔と、繰り返した後に定義ファイルの規則が足されたか。

H2: 同じ人が同じ行為(大分類)を、別のセッションでまた止めるまでの日数(最初の止めから 2 回目まで)
H3: (リポジトリ, 行為) ごとに、止めたセッションの数(1 / 2 以上)で分け、最後に止めた日より後に、そのリポジトリの
    定義ファイルに同じ行為の「人に確認させる / するな」規則(def_rules.parquet)が足された割合を比べる
出力: data/derived/repeat_gap.csv
実行: docker compose run --rm -T app python analyses/repeat/repeat_gap.py
"""
import sys

import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import group  # noqa: E402

v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外") & v.ts.notna()].copy()
v["grp"] = v.act.map(group)
v["ts"] = pd.to_datetime(v.ts, utc=True)
fs = v.groupby(["user_id", "grp", "session_id"]).ts.min().reset_index().sort_values("ts")
g2 = fs.groupby(["user_id", "grp"]).ts.apply(lambda s: (s.iloc[1] - s.iloc[0]).total_seconds() / 86400 if len(s) > 1 else None).dropna()
print(f"== H2 同じ人が同じ行為を別のセッションでまた止めるまでの日数(組 {len(g2)})")
print("  中央値", round(g2.median(), 1), "日、同じ日のうち", f"{(g2 < 1).mean():.0%}", "、1 週間以内", f"{(g2 <= 7).mean():.0%}",
      "、30 日を超える", f"{(g2 > 30).mean():.0%}")

# H3
MAP = {"commit": "commit", "push": "push", "PR・merge": None, "削除": "削除", "依存の追加": "依存の追加", "deploy・公開": None}
ACT2RULE = {"git_commit": "commit", "git_push": "push", "gh_pr_create": "PR の作成", "gh_pr_merge": "merge", "git_merge": "merge",
            "deploy": "deploy", "publish": "publish", "delete": "削除", "pkg_install": "依存の追加"}
h = v[v.act.isin(ACT2RULE)].assign(ract=lambda x: x.act.map(ACT2RULE))
rs = h.groupby(["repo_id", "ract"]).agg(sessions=("session_id", "nunique"), last=("ts", "max")).reset_index()
rules = pd.read_parquet("data/derived/def_rules.parquet")
rules["date"] = pd.to_datetime(rules.date, utc=True)
m = rs.merge(rules[["repo_id", "act", "date", "kind"]].rename(columns={"act": "ract"}), on=["repo_id", "ract"], how="left")
m["after"] = m.date > m["last"]
any_after = m.groupby(["repo_id", "ract", "sessions"]).after.any().reset_index()
any_after["繰り返し"] = any_after.sessions.map(lambda n: "2 セッション以上で止めた" if n >= 2 else "1 セッションだけ")
res = any_after.groupby("繰り返し").agg(組=("after", "size"), 後で規則が足された=("after", "mean")).round(3)
res.to_csv("data/derived/repeat_gap.csv")
print("\n== H3 止めた後に、同じリポジトリの定義ファイルに同じ行為の規則が足されたか")
print(res.to_string())

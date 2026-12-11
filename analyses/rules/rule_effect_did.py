"""T3: 定義ファイルに規則を足したリポジトリの、足す前と後の変化から、時期の違いを差し引く。

比べる相手: 同じ行為について規則を一度も足していないリポジトリ。月 × 行為ごとの率を基準にして、
規則を足したリポジトリの場面の期待値を出し(間接標準化)、実際 ÷ 期待 を 足す前 と 後 で比べる。
後の比が前より下がれば、時期の違いでは説明できない変化。区間はリポジトリ単位のブートストラップ。
対象: 「するな」型(件数が足りる)。聞いた割合と、聞かずに止められた率の両方。
出力: data/derived/rule_effect_did.csv
実行: docker compose run --rm -T app python analyses/rules/rule_effect_did.py
"""
import duckdb
import numpy as np
import pandas as pd

NAME = {"commit": "git_commit", "push": "git_push", "PR の作成": "gh_pr_create", "merge": "gh_pr_merge", "deploy": "deploy",
        "publish": "publish", "削除": "delete", "依存の追加": "pkg_install"}
u = pd.read_parquet("data/derived/ask_units.parquet")
u = u[u.strict.astype(bool) & (u.cell != "除外") & u.ts.notna()].copy()
ses = duckdb.sql("select session_id, repo_id from 'data/swe-chat/sessions.parquet'").df()
u = u.merge(ses, on="session_id")
u["ts"] = pd.to_datetime(u.ts, utc=True)
u["month"] = u.ts.dt.strftime("%Y-%m")
u["asked_i"] = u.asked.astype(int)
u["stop_i"] = (u.cell == "聞かずに止められた").astype(int)
rules = pd.read_parquet("data/derived/def_rules.parquet")
rules["act"] = rules.act.map(NAME)
first = rules[rules.kind == "するな"].groupby(["repo_id", "act"]).date.min().rename("rdate").reset_index()
u = u.merge(first, on=["repo_id", "act"], how="left")
treated = u[u.rdate.notna()].copy()
treated["after"] = treated.ts >= pd.to_datetime(treated.rdate, utc=True)
anyrule = rules.groupby(["repo_id", "act"]).size().rename("n").reset_index()
ctrl = u.merge(anyrule, on=["repo_id", "act"], how="left")
ctrl = ctrl[ctrl.n.isna()]
base = ctrl.groupby(["act", "month"])[["asked_i", "stop_i"]].mean()


def obs_exp(t, col):
    j = t.join(base[col].rename("rate"), on=["act", "month"]).dropna(subset=["rate"])
    return j[col].sum() / j.rate.sum() if j.rate.sum() > 0 else np.nan


rows = []
rng = np.random.default_rng(10)
repos = np.sort(treated.repo_id.unique())
idx = {r: g for r, g in treated.groupby("repo_id")}
for col, name in [("asked_i", "聞いた割合"), ("stop_i", "聞かずに止められた率")]:
    pre, post = obs_exp(treated[~treated.after], col), obs_exp(treated[treated.after], col)
    bs = []
    for _ in range(500):
        b = pd.concat([idx[r] for r in rng.choice(repos, len(repos))])
        bs.append(obs_exp(b[b.after], col) / obs_exp(b[~b.after], col))
    rows.append({"指標": name, "足す前の実際÷期待": round(pre, 2), "足した後の実際÷期待": round(post, 2),
                 "後÷前": round(post / pre, 2), "下限": round(np.nanpercentile(bs, 2.5), 2), "上限": round(np.nanpercentile(bs, 97.5), 2)})
res = pd.DataFrame(rows)
res.to_csv("data/derived/rule_effect_did.csv", index=False)
print(f"規則(するな型)を足したリポジトリ {treated.repo_id.nunique()}、場面 {len(treated):,}(前 {int((~treated.after).sum()):,}、後 {int(treated.after.sum()):,})")
print(res.to_string(index=False))

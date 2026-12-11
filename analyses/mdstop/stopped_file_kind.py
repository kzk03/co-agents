"""2026-12-11: 人が止める編集は、どんなファイルの編集か(主張 157 の次)。

なぜ
  主張 157 で、人の「線引き」は `file_edit` の中で一貫していると分かった(rho 0.398)。
  その**線の中身**を読む第一歩として、**どんなファイルの編集が止められるか**を見る。
  特定の種類(設定・CI・マイグレーション・鍵)に偏っているなら、
  その部分は**仕組みで拾える**(= 人に残さなくてよい)。偏っていないなら、人が見るしかない。

やったこと
  `file_edit` の呼び出し 226,845 本を、ファイルのパスから種類に分ける:
    テスト / 設定 / CI・ワークフロー / マイグレーション / 鍵・秘密 / ドキュメント /
    ロック・生成物 / ソース(それ以外)
  種類ごとの止める率を、**確認モードをそろえて**出す(主張 108)。
  人を単位の bootstrap 2,000 回・seed 0、MDE も出す。
  **まとめて見たときの検定**(最大統計量の並べ替え 2,000 回)も出す —— 8 つ見るため。

出力
  data/derived/stopped_file_kind.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/stopped_file_kind.py(約 5 分)
"""
import re

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

calls = con.sql("""select session_id, user_id, tool_call_id, action, perm_mode,
                          lower(coalesce(file_path,'')) as fp
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and action = 'file_edit'""").df()
stop = con.sql("""select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
                  where not is_entireio and label_k3 is not null""").df()
calls["止め"] = calls.set_index(["session_id", "tool_call_id"]).index.isin(
    stop.set_index(["session_id", "tool_call_id"]).index).astype(float)

PAT = [
    ("鍵・秘密", r"\.env|secret|credential|\.pem$|\.key$|id_rsa"),
    ("CI・ワークフロー", r"\.github/workflows|\.gitlab-ci|jenkinsfile|\.circleci|azure-pipelines|\.travis"),
    ("マイグレーション", r"migration|migrate/|/schema\.(rb|sql|prisma)$|alembic"),
    ("ロック・生成物", r"lock$|\.lock|package-lock|yarn\.lock|pnpm-lock|poetry\.lock|cargo\.lock"
                      r"|/dist/|/build/|\.min\.(js|css)$|generated"),
    ("テスト", r"(^|/)tests?/|_test\.|\.test\.|\.spec\.|test_.*\.py$|spec/"),
    ("設定", r"(^|/)(config|settings)|\.(json|ya?ml|toml|ini|cfg|conf)$|dockerfile|docker-compose"),
    ("ドキュメント", r"\.(md|mdx|rst|txt|adoc)$|(^|/)docs?/|readme"),
]


def kind(fp):
    if not fp:
        return "パス無し"
    for nm, rx in PAT:
        if re.search(rx, fp):
            return nm
    return "ソース"


calls["種類"] = calls.fp.map(kind)
CATS = [n for n, _ in PAT] + ["ソース", "パス無し"]
print(f"== file_edit {len(calls):,}・止め {int(calls.止め.sum()):,} ==")
print(calls.種類.value_counts().reindex(CATS).to_string())

d = calls[calls.user_id.notna()].copy().reset_index(drop=True)
users = d.user_id.unique()
idx = {u: g.index.values for u, g in d.groupby("user_id")}
WT = d.groupby("perm_mode").size()
WT = WT / WT.sum()


def est(x):
    g = x.groupby(["種類", "perm_mode"], observed=True).止め.agg(["sum", "count"])
    o = {}
    for k in CATS:
        try:
            h = g.xs(k, level="種類")
        except KeyError:
            o[k] = np.nan
            continue
        w = WT.reindex(h.index).fillna(0)
        o[k] = float((h["sum"] / h["count"] * w).sum() / w.sum() * 1000) if w.sum() > 0 else np.nan
    return o


rng = np.random.default_rng(0)
bs = [est(d.loc[np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)])])
      for _ in range(2000)]
e = est(d)
rows = []
for k in CATS:
    a = np.array([x[k] for x in bs])
    a = a[np.isfinite(a)]
    rows.append({"種類": k, "止める率(permil)": round(e[k], 2) if np.isfinite(e[k]) else np.nan,
                 "95%下": round(np.percentile(a, 2.5), 2) if len(a) else np.nan,
                 "95%上": round(np.percentile(a, 97.5), 2) if len(a) else np.nan,
                 "MDE": round(2.8 * np.std(a), 2) if len(a) else np.nan,
                 "編集": int((d.種類 == k).sum()), "止め": int(d[d.種類 == k].止め.sum())})
t = pd.DataFrame(rows).sort_values("止める率(permil)", ascending=False)
print("\n== 種類ごとの止める率(確認モードをそろえた)==")
print(t.to_string(index=False))

# まとめて見たときの検定: 種類のラベルをシャッフル
base = np.nanmean([e[k] for k in CATS])
obs = np.nanmax(np.abs([e[k] - base for k in CATS]))
mx = []
for _ in range(2000):
    d2 = d.copy()
    d2["種類"] = rng.permutation(d2.種類.values)
    e2 = est(d2)
    b2 = np.nanmean([e2[k] for k in CATS])
    mx.append(np.nanmax(np.abs([e2[k] - b2 for k in CATS])))
p = float(np.mean(np.array(mx) >= obs))
print(f"\nまとめて見たときの p = {p:.4f}(種類のラベルを入れ替え 2,000 回。"
      f"いちばん大きいずれ {obs:.2f}permil)")
t.to_csv(f"{OUT}/stopped_file_kind.csv", index=False)
print(f"{OUT}/stopped_file_kind.csv を書いた")

# ---- 2026-12-11 追記: 中断も足して件数を増やす ----
# 止めだけだと 276 件で、8 種に割るとほとんどの段で MDE が率より大きかった。
# **中断(turn_interrupts)も「人の介入」に足す**と件数が 10 倍近くになる(主張 138・164 で効いた手)。
# 主張 153 の教訓(「差が見つからない」は件数不足かもしれない)をここに当てる。
print("\n== 中断も足して数え直す ==")
it = con.sql("""select distinct session_id, t_call from 'data/derived/turn_interrupts.parquet'
                where t_call is not null""").df()
it["turn_number"] = it.t_call.astype("int64")
it = it[["session_id", "turn_number"]].drop_duplicates()
it["中断"] = 1.0
tn = con.sql("""select session_id, tool_call_id, turn_number, lower(coalesce(file_path,'')) as fp2
                from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio and action = 'file_edit'""").df()
_n = len(d)
d2 = d.merge(tn.drop_duplicates(["session_id", "tool_call_id"])[["session_id", "tool_call_id", "turn_number"]],
             on=["session_id", "tool_call_id"], how="left")
d2 = d2.merge(it, on=["session_id", "turn_number"], how="left").drop_duplicates(["session_id", "tool_call_id"])
d2["介入"] = ((d2.止め > 0) | (d2.中断.fillna(0) > 0)).astype(float)
d2 = d2.reset_index(drop=True)
print(f"  file_edit {len(d2):,}・介入(止め または 中断) {int(d2.介入.sum()):,}(止めだけは {int(d2.止め.sum()):,})")
users2 = d2.user_id.dropna().unique()
idx2 = {u: g.index.values for u, g in d2[d2.user_id.notna()].groupby("user_id")}
WT2 = d2.groupby("perm_mode").size()
WT2 = WT2 / WT2.sum()


def est2(x):
    g = x.groupby(["種類", "perm_mode"], observed=True).介入.agg(["sum", "count"])
    o = {}
    for k in CATS:
        try:
            h = g.xs(k, level="種類")
        except KeyError:
            o[k] = np.nan
            continue
        w = WT2.reindex(h.index).fillna(0)
        o[k] = float((h["sum"] / h["count"] * w).sum() / w.sum() * 1000) if w.sum() > 0 else np.nan
    return o


rng2 = np.random.default_rng(0)
bs2 = [est2(d2.loc[np.concatenate([idx2[u] for u in rng2.choice(users2, len(users2), replace=True)])])
       for _ in range(1000)]
e2 = est2(d2)
rows2 = []
for k in CATS:
    a = np.array([x[k] for x in bs2])
    a = a[np.isfinite(a)]
    rows2.append({"種類": k, "介入される率(permil)": round(e2[k], 2) if np.isfinite(e2[k]) else np.nan,
                  "95%下": round(np.percentile(a, 2.5), 2) if len(a) else np.nan,
                  "95%上": round(np.percentile(a, 97.5), 2) if len(a) else np.nan,
                  "MDE": round(2.8 * np.std(a), 2) if len(a) else np.nan,
                  "編集": int((d2.種類 == k).sum()), "介入": int(d2[d2.種類 == k].介入.sum())})
t2 = pd.DataFrame(rows2).sort_values("介入される率(permil)", ascending=False)
print(t2.to_string(index=False))
base2 = np.nanmean([e2[k] for k in CATS])
obs2 = np.nanmax(np.abs([e2[k] - base2 for k in CATS]))
mx2 = []
for _ in range(1000):
    x = d2.copy()
    x["種類"] = rng2.permutation(x.種類.values)
    ee = est2(x)
    bb = np.nanmean([ee[k] for k in CATS])
    mx2.append(np.nanmax(np.abs([ee[k] - bb for k in CATS])))
p2 = float(np.mean(np.array(mx2) >= obs2))
print(f"\nまとめて見たときの p = {p2:.4f}(種類のラベルを入れ替え 1,000 回。"
      f"いちばん大きいずれ {obs2:.2f}permil)")
print(f"  参考: 止めだけのときは p = 0.1955")
t2.to_csv(f"{OUT}/stopped_file_kind_k2.csv", index=False)
print(f"{OUT}/stopped_file_kind_k2.csv を書いた")

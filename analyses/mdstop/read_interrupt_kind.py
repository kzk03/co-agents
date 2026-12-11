"""2026-12-11: 読みの最中の中断は、何を言っているのか(主張 164 の次)。

なぜ
  主張 164 で、確認画面の外(とくに読み系)に人の介入したい場面が実在すると分かった。
  だが**何を言っているか**で処方が変わる:
    (方向を変えさせている) 対象の指定・場所の指定・先に別の作業 → **探索を操れる形**が要る
    (待ちきれない)         待って・自分で・続けて             → **待ち時間の設計**の話
  `turn_interrupts` には既にラベル 11 種がある(主張 116 で使った)。読み系に当てる。

やったこと
  `turn_interrupts` 3,059 件を、行為で 3 つに分ける:
    読み系(`read` / `read_only` / `git_read`)/ 重い行為(確認画面が出る)/ その他
  ラベル 11 種(先に別の作業・対象の指定・場所の指定・文面の指定・やり方の指定・不要・
  待って・自分で・誤りの指摘・質問・続けて・中身なし)の付く割合を比べる。
  **人を単位の bootstrap 2,000 回・seed 0**(`session_id` から人をたどる)。
  **ラベルをまたいだ最大統計量の並べ替え検定**(2,000 回)で、
  読み系とその他の違いがまとめて見て偶然でないかを確かめる。

出力
  data/derived/read_interrupt_kind.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/read_interrupt_kind.py(約 4 分)
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "delete", "pkg_install", "deploy", "publish")
READ = ("read", "read_only", "git_read")

it = con.sql("""select * from 'data/derived/turn_interrupts.parquet'""").df()
u = con.sql("""select distinct session_id, user_id from 'data/derived/tool_calls_cond.parquet'
               where user_id is not null""").df().drop_duplicates("session_id")
n0 = len(it)
it = it.merge(u, on="session_id", how="left")
assert len(it) == n0
LAB = ["先に別の作業", "対象の指定", "場所の指定", "文面の指定", "やり方の指定", "不要",
       "待って・自分で", "誤りの指摘", "質問", "続けて", "中身なし"]
it["群"] = np.where(it.action.isin(READ), "読み系",
                    np.where(it.action.isin(HEAVY), "重い行為(確認画面)", "その他"))
CATS = ["読み系", "重い行為(確認画面)", "その他"]
print(f"== 中断 {len(it):,}・人の分かるもの {int(it.user_id.notna().sum()):,} ==")
print(it.群.value_counts().reindex(CATS).to_string())

d = it[it.user_id.notna()].copy().reset_index(drop=True)
users = d.user_id.unique()
uidx = {uu: g.index.values for uu, g in d.groupby("user_id")}
rng = np.random.default_rng(0)
BOOT = [np.concatenate([uidx[uu] for uu in rng.choice(users, len(users), replace=True)]) for _ in range(2000)]


def prof(x):
    return {c: {l: x[x.群 == c][l].mean() * 100 if (x.群 == c).sum() else np.nan for l in LAB} for c in CATS}


e = prof(d)
rows = []
for l in LAB:
    r = {"ラベル": l}
    for c in CATS:
        a = np.array([prof(d.loc[b])[c][l] for b in BOOT[:300]])
        a = a[np.isfinite(a)]
        r[c] = round(e[c][l], 1)
        r[c + "95%"] = f"[{np.percentile(a,2.5):.1f}, {np.percentile(a,97.5):.1f}]" if len(a) else ""
    r["読み系 − その他"] = round(e["読み系"][l] - e["その他"][l], 1)
    rows.append(r)
t = pd.DataFrame(rows).sort_values("読み系", ascending=False)
print("\n== 中断のラベル(%)==")
print(t[["ラベル", "読み系", "読み系95%", "重い行為(確認画面)", "その他", "読み系 − その他"]].to_string(index=False))

obs = np.max(np.abs([e["読み系"][l] - e["その他"][l] for l in LAB]))
mx = []
sub = d[d.群.isin(["読み系", "その他"])].copy()
for _ in range(2000):
    z = sub.copy()
    z["群"] = rng.permutation(z.群.values)
    mx.append(np.max(np.abs([z[z.群 == "読み系"][l].mean() * 100 - z[z.群 == "その他"][l].mean() * 100
                             for l in LAB])))
p = float(np.mean(np.array(mx) >= obs))
print(f"\nまとめて見たときの p = {p:.4f}(群のラベルを入れ替え 2,000 回。いちばん大きいずれ {obs:.1f}pt)")
t.to_csv(f"{OUT}/read_interrupt_kind.csv", index=False)
print(f"{OUT}/read_interrupt_kind.csv を書いた")

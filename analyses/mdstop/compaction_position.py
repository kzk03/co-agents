"""2026-12-11: compaction(自動要約)の後、止める率は「セッションの頭」のように戻るか(主張 139 の次)。

なぜ
  主張 139 で、セッション内の位置の効き(序盤に止めが集中)と
  「そのセッションが見られているか」は分けられないと分かった。
  分けるには **セッションの進み方を外から変える出来事** が要る。
  **compaction(文脈が溢れたときの自動要約)**がそれに近い ——
  起きるかどうかは**文脈の長さ**で決まり、人が見張っているかとは直接の関係が無い。

  2 つの読みのどちらかを分けられる:
    (A) **人の注意**がセッションの進みとともに薄れる → compaction では何も戻らない
    (B) **エージェントの文脈**が新しくなると危ない動きが増える → compaction の後に止める率が上がる

やったこと
  `compaction_windows`(主張 72・AAA5 で作った窓。本物 2,326 件・**偽の出来事**つき)を使う。
  出来事の前後 40 本を 4 つの段に分け、**行為と確認モードをそろえて**止める率を出す。
  本物(auto / manual)と偽(同じセッションの別の時点)を並べる。
  人を単位の bootstrap 2,000 回・seed 0。
  止めだけでなく **中断(turn_int)も足した「人の介入」**でも見る(主張 138 の教訓)。

出力
  data/derived/compaction_position.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/compaction_position.py(約 6 分)
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
d = con.sql("""select session_id, user_id, k, rel, kind, action_c, perm_mode,
                      coalesce(stop,0)::int as stop, coalesce(turn_int,0)::int as ti
               from 'data/derived/compaction_windows.parquet'
               where rel is not null""").df()
d["介入"] = ((d.stop > 0) | (d.ti > 0)).astype(int)
d["段"] = pd.cut(d.rel, [-41, -21, -1, 19, 39],
                 labels=["前 40-21 本", "前 20-1 本", "後 1-20 本", "後 21-40 本"])
d = d[d.段.notna()].copy()
print(f"== 窓の呼び出し {len(d):,}・セッション {d.session_id.nunique():,}・"
      f"止め {int(d.stop.sum()):,}・介入 {int(d.介入.sum()):,} ==")
print(d.groupby(["kind", "段"], observed=True).size().unstack().to_string())


def rate(dd, col):
    """行為と確認モードをそろえた段ごとの率(permil)。人を単位の bootstrap。"""
    users = dd.user_id.dropna().unique()
    idx = {u: g.index.values for u, g in dd[dd.user_id.notna()].groupby("user_id")}
    wt = dd.groupby(["action_c", "perm_mode"]).size()
    wt = wt / wt.sum()
    cats = list(dd.段.cat.categories)

    def est(x):
        g = x.groupby(["action_c", "perm_mode", "段"], observed=True)[col].agg(["sum", "count"])
        o = {}
        for k in cats:
            try:
                h = g.xs(k, level="段")
            except KeyError:
                o[k] = np.nan
                continue
            w = wt.reindex(h.index).fillna(0)
            o[k] = float((h["sum"] / h["count"] * w).sum() / w.sum() * 1000) if w.sum() > 0 else np.nan
        return o

    rng = np.random.default_rng(0)
    bs = [est(dd.loc[np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)])])
          for _ in range(2000)]
    e = est(dd)
    rows = []
    for k in cats:
        a = np.array([x[k] for x in bs])
        a = a[np.isfinite(a)]
        rows.append({"段": k, "率(permil)": round(e[k], 2), "95%下": round(np.percentile(a, 2.5), 2),
                     "95%上": round(np.percentile(a, 97.5), 2), "MDE": round(2.8 * np.std(a), 2),
                     "呼び出し": int((dd.段 == k).sum())})
    # 後 1-20 − 前 20-1 の差
    df = np.array([x["後 1-20 本"] - x["前 20-1 本"] for x in bs])
    df = df[np.isfinite(df)]
    diff = (e["後 1-20 本"] - e["前 20-1 本"], np.percentile(df, 2.5), np.percentile(df, 97.5), 2.8 * np.std(df))
    return pd.DataFrame(rows), diff


rows = []
for col, nm in [("stop", "止め"), ("介入", "止め または 中断")]:
    for kind in ["auto", "偽(auto)", "manual", "偽(manual)"]:
        dd = d[d.kind == kind].copy()
        dd["段"] = dd.段.cat.remove_unused_categories()
        if dd[col].sum() < 20:
            continue
        t, diff = rate(dd, col)
        print(f"\n== {nm} / {kind} ==")
        print(t.to_string(index=False))
        print(f"  後 1-20 − 前 20-1 = {diff[0]:+.2f}permil [{diff[1]:.2f}, {diff[2]:.2f}]・MDE {diff[3]:.2f}")
        rows.append({"指標": nm, "出来事": kind, "前 20-1": t.loc[1, "率(permil)"],
                     "後 1-20": t.loc[2, "率(permil)"], "差": round(diff[0], 2),
                     "95%下": round(diff[1], 2), "95%上": round(diff[2], 2), "MDE": round(diff[3], 2)})
t = pd.DataFrame(rows)
print("\n== まとめ(後 1-20 本 − 前 20-1 本)==")
print(t.to_string(index=False))
t.to_csv(f"{OUT}/compaction_position.csv", index=False)
print(f"\n{OUT}/compaction_position.csv を書いた")

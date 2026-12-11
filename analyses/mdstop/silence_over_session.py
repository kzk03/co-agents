"""2026-12-10: セッションが進むと、人は黙って止めるようになるか。

なぜ
  主張 116・119・120 で、沈黙は 時機・行為・人 のどれでも説明できなかった。
  残る素直な候補は**セッションの中の進み**: 何度も止めているうちに説明するのが面倒になる(疲れ・慣れ)。
  もしそうなら、同じセッションの中で**後の止めほど黙る**はず。
  これが出れば「言語化されないのは、人の性質ではなく**やり取りの消耗**」と言える。

やったこと
  単位は中断(`turn_interrupts` の呼び出しに結びつき `action` のあるもの)。
  セッションの中で時刻順に並べ、**そのセッションで何回目の止めか**を数える。段は 1 / 2 / 3-4 / 5-9 / 10+。
  段ごとに「黙って止めた割合(%)」を出す。**同じセッションの中で比べる**ため、
  1 回しか止めていないセッションは落とし、**セッションを単位に中心化した版**も並べる
  (各段の値から、そのセッションの平均を引く)。
  区間は人を単位の bootstrap 2,000 回・seed 0。MDE も出す。
  負の対照: 同じ段で「read を止めた割合」を出す(進みで変わらないはず)。

出力
  data/derived/silence_over_session.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/silence_over_session.py(約 1 分)
"""
import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)
L = ["1", "2", "3-4", "5-9", "10+"]

it = con.sql("""select session_id, t, action, "中身なし" nn from 'data/derived/turn_interrupts.parquet'
                where t_call is not null and action is not null""").df()
it["黙って"] = it.nn.fillna(False).astype(bool).astype(int)
it["read か"] = (it.action == "read").astype(int)
u = con.sql("""select session_id, any_value(user_id) user_id from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and user_id is not null group by session_id""").df()
d = it.merge(u, on="session_id", how="inner").sort_values(["session_id", "t"])
d["何回目"] = d.groupby("session_id").cumcount() + 1
d["段"] = pd.cut(d.何回目, [0, 1, 2, 4, 9, 10 ** 9], labels=L)
ns = d.groupby("session_id").size()
d2 = d[d.session_id.isin(ns[ns >= 2].index)].copy()
print(f"中断 {len(d):,}・セッション {d.session_id.nunique():,}・人 {d.user_id.nunique():,}")
print(f"2 回以上止めたセッションだけ {len(d2):,} 件・{d2.session_id.nunique():,} セッション")
print(d2.段.value_counts().reindex(L).to_string())
for c in ["黙って", "read か"]:
    d2[c + "_中心化"] = d2[c] - d2.groupby("session_id")[c].transform("mean")


def rates(df, cols):
    return df.groupby("段", observed=True)[cols].mean().reindex(L)


COLS = ["黙って", "read か", "黙って_中心化", "read か_中心化"]
pt = rates(d2, COLS)
us = d2.user_id.unique()
idx = {x: g.index.values for x, g in d2.groupby("user_id")}
acc = np.array([rates(d2.loc[np.concatenate([idx[x] for x in RNG.choice(us, len(us), replace=True)])], COLS).values
                for _ in range(2000)], dtype=float)

rows = []
for j, c in enumerate(COLS):
    for i, lv in enumerate(L):
        sc = 100
        rows.append({"指標": c, "段": lv, "件数": int((d2.段 == lv).sum()),
                     "値(%)": round(float(pt.iloc[i, j]) * sc, 2),
                     "95%下": round(float(np.nanpercentile(acc[:, i, j], 2.5)) * sc, 2),
                     "95%上": round(float(np.nanpercentile(acc[:, i, j], 97.5)) * sc, 2),
                     "MDE": round(2.8 * float(np.nanstd(acc[:, i, j])) * sc, 2)})
t = pd.DataFrame(rows)
t.to_csv("data/derived/silence_over_session.csv", index=False)
for c in COLS:
    nm = {"黙って": "黙って止めた割合", "read か": "[負の対照] read を止めた割合",
          "黙って_中心化": "黙って(セッションで中心化)", "read か_中心化": "[負の対照] read(中心化)"}[c]
    print(f"\n== {nm} ==")
    print(t[t.指標 == c][["段", "件数", "値(%)", "95%下", "95%上", "MDE"]].to_string(index=False))

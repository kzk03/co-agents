"""2026-12-11: 人がその場に居て通した変更は、後で手戻りしにくいか(主張 141 の次)。

なぜ
  主張 141 で、人がその場に居ても重い行為の 98.4% を通していると分かった。
  では**その「通した」は効いているのか**。
  人が見ている場面で通った変更が、後で手戻り(足した行が後から消される)しにくいなら、
  見張りは数が少なくても効いている。変わらないなら、**居ることそのものは後の結果を変えていない**。
  本研究の問い(人がやるべきことは何か)に直に効く。

やったこと
  `file_rework_items`(行の単位。足した呼び出し `add_call` と、消された呼び出し `rem_call`・種類 `kind`)を
  **呼び出しの単位**にまとめる。呼び出しごとに:
    手戻り率 = `手戻り` と判定された行 / その呼び出しが足した行
  `kind` は既存の分析の判定をそのまま使う(生きている / その場の書き直し / 手戻り / 移動 / 14日より後 / 並行のセッション)。

  人が居る印 = その呼び出しの**前後 60 秒以内に人の発話(`user_prompt`)がある**こと(主張 141 と同じ)。
  **止められた呼び出しは除く**(通したものだけを見たいため)。

  比べ方:
    - 行為で層化した全体の比べ
    - **同じセッションの中**(居るときと居ないときが両方あるセッションだけ)
    - **負の対照**: `移動`(行の引っ越し)の率。人の見張りと関係が無いはずなので動かないはず
    - 人を単位の bootstrap 2,000 回・seed 0、MDE も出す

  **向きの注意**: 人は困っている場面に居やすい(内生)。その向きは「居るほど手戻りが多い」に働く。
  だから「居ると手戻りが少ない」が出たら本物に近く、「変わらない」は**効きが見えない**と読む。

出力
  data/derived/presence_rework.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/presence_rework.py(約 8 分)
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

print("== 行を呼び出しの単位にまとめる ==")
r = con.sql("""select session_id, add_call as tool_call_id, user_id,
                      count(*) as 足した行,
                      sum(case when kind = '手戻り' then 1 else 0 end) as 手戻り行,
                      sum(case when kind = '移動' then 1 else 0 end) as 移動行,
                      sum(case when kind = 'その場の書き直し' then 1 else 0 end) as 書き直し行,
                      min(add_ts) as ts
               from 'data/derived/file_rework_items.parquet'
               where add_call is not null and add_ts is not null
               group by 1,2,3""").df()
r["ts"] = pd.to_datetime(r.ts, utc=True).dt.tz_localize(None)
print(f"  呼び出し {len(r):,}・セッション {r.session_id.nunique():,}")

tc = con.sql("""select distinct session_id, tool_call_id, action, perm_mode, is_entireio
                from 'data/derived/tool_calls_cond.parquet'""").df()
n0 = len(r)
r = r.merge(tc.drop_duplicates(["session_id", "tool_call_id"]), on=["session_id", "tool_call_id"], how="inner")
print(f"  行為の分かるもの {len(r):,}(元 {n0:,})")
r = r[~r.is_entireio].copy()

stop = con.sql("""select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
                  where not is_entireio and label_k3 is not null""").df()
r["止め"] = r.set_index(["session_id", "tool_call_id"]).index.isin(
    stop.set_index(["session_id", "tool_call_id"]).index)
r = r[~r.止め].copy()                      # 通したものだけ
print(f"  entireio と止めを除いて {len(r):,}")

up = con.sql("""select session_id, timestamp as ts from 'data/swe-chat/conversations.parquet'
                where turn_type = 'user_prompt' and timestamp is not null""").df()
up["ts"] = pd.to_datetime(up.ts, utc=True).dt.tz_localize(None)
U = {s: np.sort(g.ts.values) for s, g in up.groupby("session_id")}
W = np.timedelta64(60, "s")
near = pd.Series(False, index=r.index)
for sid, g in r.groupby("session_id"):
    u = U.get(sid)
    if u is None or len(u) == 0:
        continue
    t = g.ts.values
    j = np.searchsorted(u, t)
    ok = np.zeros(len(t), dtype=bool)
    m = j > 0
    ok[m] |= (t[m] - u[np.clip(j - 1, 0, len(u) - 1)][m]) <= W
    m2 = j < len(u)
    ok[m2] |= (u[np.clip(j, 0, len(u) - 1)][m2] - t[m2]) <= W
    near.loc[g.index] = ok
r["人が居る"] = near
print(f"  人が居る {int(r.人が居る.sum()):,}({r.人が居る.mean()*100:.1f}%)")
print(f"  足した行 {int(r.足した行.sum()):,}・手戻り行 {int(r.手戻り行.sum()):,}"
      f"({r.手戻り行.sum()/r.足した行.sum()*100:.2f}%)")


def boot(d, num, den="足した行"):
    """行為で層化した 居る − 居ない の差(%)。人を単位の bootstrap。"""
    users = d.user_id.dropna().unique()
    idx = {u: g.index.values for u, g in d[d.user_id.notna()].groupby("user_id")}
    wt = d.groupby("action")[den].sum()
    wt = wt / wt.sum()

    def est(x):
        g = x.groupby(["action", "人が居る"])[[num, den]].sum()
        a = (g[num] / g[den]).unstack().dropna()
        w = wt.reindex(a.index).fillna(0)
        if w.sum() == 0:
            return np.nan
        w = w / w.sum()
        return float(((a[True] - a[False]) * w).sum() * 100)

    rng = np.random.default_rng(0)
    bs = [est(d.loc[np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)])])
          for _ in range(2000)]
    bs = np.array([x for x in bs if np.isfinite(x)])
    return est(d), np.percentile(bs, 2.5), np.percentile(bs, 97.5), 2.8 * np.std(bs)


print("\n== 行為で層化(居る − 居ない、% ポイント)==")
rows = []
for nm, col in [("手戻り率", "手戻り行"), ("[負の対照] 移動の率", "移動行"), ("その場の書き直しの率", "書き直し行")]:
    e, lo, hi, mde = boot(r, col)
    rows.append({"指標": nm, "差(pt)": round(e, 3), "95%下": round(lo, 3), "95%上": round(hi, 3),
                 "MDE": round(mde, 3)})
t = pd.DataFrame(rows)
print(t.to_string(index=False))
for nm, col in [("手戻り率", "手戻り行"), ("移動の率", "移動行")]:
    a = r.groupby("人が居る")[[col, "足した行"]].sum()
    print(f"  素の {nm}: 居る {a.loc[True, col]/a.loc[True,'足した行']*100:.2f}% ・ "
          f"居ない {a.loc[False, col]/a.loc[False,'足した行']*100:.2f}%")

print("\n== 同じセッションの中(居るときと居ないときが両方あるセッション)==")
g = r.groupby(["session_id", "人が居る"]).agg(手戻り行=("手戻り行", "sum"), 足した行=("足した行", "sum"))
w = (g.手戻り行 / g.足した行).unstack().dropna()
cnt = r.groupby(["session_id", "人が居る"]).足した行.sum().unstack().dropna()
w = w[(cnt >= 20).all(axis=1)]            # 両側 20 行以上あるセッションだけ
dif = (w[True] - w[False]) * 100
su = r.drop_duplicates("session_id").set_index("session_id").user_id.reindex(w.index)
users = su.dropna().unique()
idx = {u: w.index[su.values == u] for u in users}
rng = np.random.default_rng(0)
bs = [dif.loc[np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)])].mean()
      for _ in range(2000)]
print(f"  セッション {len(w):,}・人 {len(users):,}")
print(f"  セッションの中の差 {dif.mean():+.3f}pt [{np.percentile(bs,2.5):.3f}, {np.percentile(bs,97.5):.3f}]"
      f"・MDE {2.8*np.std(bs):.3f}pt")
t = pd.concat([t, pd.DataFrame([{"指標": "同じセッションの中の手戻り率", "差(pt)": round(dif.mean(), 3),
                                 "95%下": round(np.percentile(bs, 2.5), 3),
                                 "95%上": round(np.percentile(bs, 97.5), 3),
                                 "MDE": round(2.8 * np.std(bs), 3)}])], ignore_index=True)
t.to_csv(f"{OUT}/presence_rework.csv", index=False)
print(f"\n{OUT}/presence_rework.csv を書いた")

# ---- (2) 負の対照も動いたので、構成比で見る ----
# 手戻り・移動・その場の書き直し が**どれも**上がった(移動の負の対照が平坦でない)。
# つまり「人が居る場面はそもそも書き直しの多い場面」で、率の比較では見張りの効き目を測れない。
# 書き直しの量をそろえるため、**churn の中で手戻りが占める割合**を見る。
# 見張りが「悪い変更」を減らしているなら、churn の中の手戻りの割合が下がるはず。
print("\n== (2) churn の中で手戻りが占める割合(居る − 居ない、% ポイント)==")
r["churn行"] = r.手戻り行 + r.移動行 + r.書き直し行
rows2 = []
for nm, col in [("手戻り / churn", "手戻り行"), ("移動 / churn", "移動行"),
                ("その場の書き直し / churn", "書き直し行")]:
    e, lo, hi, mde = boot(r[r.churn行 > 0].copy(), col, den="churn行")
    rows2.append({"指標": nm, "差(pt)": round(e, 3), "95%下": round(lo, 3), "95%上": round(hi, 3),
                  "MDE": round(mde, 3)})
t2 = pd.DataFrame(rows2)
print(t2.to_string(index=False))
a = r.groupby("人が居る")[["手戻り行", "churn行"]].sum()
print(f"  素の 手戻り/churn: 居る {a.loc[True,'手戻り行']/a.loc[True,'churn行']*100:.1f}% ・ "
      f"居ない {a.loc[False,'手戻り行']/a.loc[False,'churn行']*100:.1f}%")
t2.to_csv(f"{OUT}/presence_rework_share.csv", index=False)
print(f"{OUT}/presence_rework_share.csv を書いた")

"""2026-12-11: 黙って止めても、言って止めても、エージェントの動きは同じか(主張 165 の次)。

なぜ
  主張 117 で「割り込みの 47% は言葉が無い」、主張 118 で「理由は後からも言われない」と分かった。
  主張 165 でも中断の約半分が「中身なし」だった。
  **言葉が無くても効果は同じ**なら、介入の値打ちは**言葉ではなく止めたこと自体**にある。
  違うなら、言葉の無い介入は伝わっておらず、**言わせる設計**が要る。
  これは処方の形を変える。

やったこと
  `turn_interrupts` を **中身なし**(ラベル `中身なし`)と **中身あり**に分け、
  **直後 5 本の呼び出し**でエージェントが何をするかを比べる:
    - 同じ行為が続く割合
    - 同じファイルを触る割合(ファイルのある行為のみ)
    - 行為が変わる割合
  **偽の出来事**: 同じセッションの別の時点(無作為、±2 本を避ける)で同じことをする。
  本物と偽で差があれば「中断は動きを変えている」、
  中身なしと中身ありで差が無ければ「言葉が無くても同じ」。
  人を単位の bootstrap 2,000 回・seed 0。

出力
  data/derived/silent_effect.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/silent_effect.py(約 5 分)
"""
import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

calls = con.sql("""select session_id, user_id, turn_number, action,
                          lower(coalesce(file_path,'')) as fp, timestamp as ts
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and timestamp is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
calls = calls.sort_values(["session_id", "ts"]).reset_index(drop=True)
calls["位置"] = calls.groupby("session_id").cumcount()
it = con.sql("""select session_id, t_call, 中身なし from 'data/derived/turn_interrupts.parquet'
                where t_call is not null""").df()
it["turn_number"] = it.t_call.astype("int64")
S = {sid: (g.action.values, g.fp.values, g.turn_number.values, g.user_id.values)
     for sid, g in calls.groupby("session_id")}


def after(sid, tn, k=5):
    """その呼び出しの直後 5 本で: 同じ行為が続くか・同じファイルを触るか。"""
    if sid not in S:
        return None
    A, F, T, U = S[sid]
    w = np.where(T == tn)[0]
    if len(w) == 0:
        return None
    i = int(w[0])
    nxt = slice(i + 1, i + 1 + k)
    if i + 1 >= len(A):
        return None
    a0, f0 = A[i], F[i]
    return {"同じ行為": float(np.mean(A[nxt] == a0)) if len(A[nxt]) else np.nan,
            "同じファイル": (float(np.mean(F[nxt] == f0)) if f0 and len(F[nxt]) else np.nan),
            "行為が変わる": float(np.mean(A[nxt] != a0)) if len(A[nxt]) else np.nan,
            "人": U[i], "位置": i, "本数": len(A)}


rows = []
for _, r in it.iterrows():
    x = after(r.session_id, r.turn_number)
    if x:
        x["群"] = "中身なし" if r.中身なし else "中身あり"
        x["session_id"] = r.session_id
        rows.append(x)
d = pd.DataFrame(rows)
print(f"== 直後を見られた中断 {len(d):,}(中身なし {int((d.群=='中身なし').sum()):,}・"
      f"中身あり {int((d.群=='中身あり').sum()):,})==")

# 偽の出来事: 同じセッションの別の時点
rng = np.random.default_rng(0)
pl = []
for _, r in d.iterrows():
    A, F, T, U = S[r.session_id]
    n = len(A)
    cand = [j for j in range(n - 1) if abs(j - r.位置) > 2]
    if not cand:
        continue
    j = int(rng.choice(cand))
    nxt = slice(j + 1, j + 6)
    a0, f0 = A[j], F[j]
    pl.append({"同じ行為": float(np.mean(A[nxt] == a0)) if len(A[nxt]) else np.nan,
               "同じファイル": (float(np.mean(F[nxt] == f0)) if f0 and len(F[nxt]) else np.nan),
               "行為が変わる": float(np.mean(A[nxt] != a0)) if len(A[nxt]) else np.nan,
               "人": U[j], "群": "偽の出来事"})
p = pd.DataFrame(pl)
d2 = pd.concat([d[["同じ行為", "同じファイル", "行為が変わる", "人", "群"]], p], ignore_index=True)
d2 = d2[d2.人.notna()].reset_index(drop=True)
GR = ["中身なし", "中身あり", "偽の出来事"]
users = d2.人.unique()
uidx = {u: g.index.values for u, g in d2.groupby("人")}
rng = np.random.default_rng(0)
BOOT = [np.concatenate([uidx[u] for u in rng.choice(users, len(users), replace=True)]) for _ in range(2000)]
out = []
for col in ["同じ行為", "同じファイル", "行為が変わる"]:
    r = {"指標": col}
    for g in GR:
        m = (d2.群 == g).values
        v = d2[col].values
        e = np.nanmean(v[m]) * 100
        a = [np.nanmean(v[b][(d2.群.values[b] == g)]) * 100 for b in BOOT[:500]]
        a = np.array([x for x in a if np.isfinite(x)])
        r[g] = round(e, 1)
        r[g + "95%"] = f"[{np.percentile(a,2.5):.1f}, {np.percentile(a,97.5):.1f}]"
    r["中身なし − 中身あり"] = round(r["中身なし"] - r["中身あり"], 1)
    r["中身なし − 偽"] = round(r["中身なし"] - r["偽の出来事"], 1)
    out.append(r)
t = pd.DataFrame(out)
print("\n== 中断の直後 5 本でエージェントがすること(%)==")
print(t[["指標", "中身なし", "中身なし95%", "中身あり", "中身あり95%", "偽の出来事", "偽の出来事95%",
         "中身なし − 中身あり", "中身なし − 偽"]].to_string(index=False))
t.to_csv(f"{OUT}/silent_effect.csv", index=False)
print(f"\n{OUT}/silent_effect.csv を書いた")

"""2026-12-11: エージェントは、人に止められる直前に何と言っていたか(主張 135 の次)。

なぜ
  主張 134・135 で、人が止めるときに名指しする物は、ほぼすべて(97.6%)直前(中央 3 行前)に
  エージェントの画面に出ていたと分かった。人は「同じ物を見て違う判断をしている」ように見える。
  それを**直接**見る方法がある —— **エージェント自身がその直前に何と言っていたか**。
  「できました」「問題ありません」と書いた直後に人が止めているなら、
  **同じ物を見て結論が割れた**ことの直接の証拠になる。

やったこと
  止めのあるセッションの呼び出しを、**止められた / 止められなかった**に分け、
  それぞれの**直前の assistant_response(エージェントの発言)**を取る(直前 5 分以内のものだけ)。
  その発言に「終わった・問題ない」の印が付く割合を比べる。

    終わった・問題ない の印:
      done / complete(d) / finished / fixed / resolved / implemented / ready /
      all tests pass / works / working / successfully / no issues / no errors / looks good /
      完了 / できました / 修正しました / 問題ありません / 動作します  など

  比べ方:
    - **行為で層化**(file_edit を止めるのと git_push を止めるのでは直前の発言が違うため)
    - **同じセッションの中**でも比べる(人の書き方・エージェントの癖を落とす)
    - 人を単位の bootstrap 2,000 回・seed 0、MDE も出す
    - **負の対照**: 発言の長さ(文字数)。終わったと言うかどうかと関係なく動くなら、
      比べが「直前の発言が長いかどうか」を拾っているだけになる

出力
  data/derived/agent_said_before.csv
  data/derived/audit_samples/agent_said_before.tsv  印の確かめ用 20 件

再現手順
  docker compose run --rm -T app python analyses/mdstop/agent_said_before.py(約 6 分)
"""
import os
import re

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
os.makedirs(f"{OUT}/audit_samples", exist_ok=True)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

# 2026-12-11: はじめの印は 20 件読んで 10 件しか本物でなかった(精度 50%)。
# 偽物の出どころ: 「ready gate」のような名詞、「24/100 done」のような途中経過、
# 「完全に把握できました」のような理解の表明、「designed」「none」。締め直す。
DONE = re.compile(
    r"(?i)(?:^|[.!?•*\-]\s*|\n\s*)(?:all )?(?:done|complete)\b"
    r"|\b(?:is|are|now|all|everything) (?:now )?(?:done|complete|completed|finished|fixed|resolved|working)\b"
    r"|\b(?:implemented|fixed|resolved|completed) (?:and|successfully)\b"
    r"|\ball (?:the )?tests? (?:are )?(?:now )?pass(?:ing|ed|es)\b"
    r"|\bworks (?:now|fine|as expected|correctly)\b"
    r"|\bno (?:issues?|errors?|problems?)\b|\blooks good\b"
    r"|\bready to (?:commit|push|merge|ship|go|deploy|release)\b|\bready for review\b"
    r"|全タスク完了|完了です|完了しました|修正しました|修正できました|実装しました|実装できました"
    r"|問題ありません|問題ないです|正常に動作します|テストは(?:すべて|全て)通")

print("== 止めのあるセッション ==")
v = con.sql("""select distinct session_id from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null""").df()
sids = tuple(v.session_id)
print(f"  {len(sids):,} セッション")

calls = con.sql(f"""select session_id, user_id, tool_call_id, action, timestamp as ts
                    from 'data/derived/tool_calls_cond.parquet'
                    where session_id in {sids} and not is_entireio and timestamp is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
stop = con.sql("""select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
                  where not is_entireio and label_k3 is not null""").df()
calls["止め"] = calls.set_index(["session_id", "tool_call_id"]).index.isin(
    stop.set_index(["session_id", "tool_call_id"]).index)
print(f"  呼び出し {len(calls):,}・止め {int(calls.止め.sum()):,}")

ar = con.sql(f"""select session_id, timestamp as ts, content
                 from 'data/swe-chat/conversations.parquet'
                 where session_id in {sids} and turn_type = 'assistant_response'
                   and content is not null and timestamp is not null""").df()
ar["ts"] = pd.to_datetime(ar.ts, utc=True).dt.tz_localize(None)
ar["済"] = ar.content.str.contains(DONE, regex=True)
ar["長さ"] = ar.content.str.len()
print(f"  エージェントの発言 {len(ar):,}・『終わった』の印が付くもの {ar.済.mean()*100:.1f}%")

BY = {s: (g.ts.values, g.済.values, g.長さ.values, g.content.values)
      for s, g in ar.sort_values("ts").groupby("session_id")}
W = np.timedelta64(300, "s")   # 直前 5 分以内の発言だけ見る


def prev(sid, ts):
    if sid not in BY:
        return None
    T, D, Lh, C = BY[sid]
    i = int(np.searchsorted(T, np.datetime64(ts)))
    if i == 0 or np.datetime64(ts) - T[i - 1] > W:
        return None
    return bool(D[i - 1]), int(Lh[i - 1]), C[i - 1]


r = [prev(s, t) for s, t in zip(calls.session_id, calls.ts)]
calls["済"] = [float(x[0]) if x else np.nan for x in r]
# 2026-12-11 直し: ここを Python の int と None で作ると object 型になり、
# groupby().mean().unstack().dropna() が層を取りこぼして差が +50 文字と出ていた(実際は +8)。float で作る。
calls["長さ"] = np.array([float(x[1]) if x else np.nan for x in r], dtype=float)
calls["発言"] = [x[2] if x else None for x in r]
calls["済"] = calls.済.astype(float)
c = calls[calls.済.notna()].copy()
print(f"  直前 5 分以内に発言のある呼び出し {len(c):,}({len(c)/len(calls)*100:.1f}%)・"
      f"止め {int(c.止め.sum()):,}")


def boot(d, col, n=2000):
    """行為で層化して、止め 対 止められなかった の差。人を単位の bootstrap。"""
    users = d.user_id.dropna().unique()
    idx = {u: g.index.values for u, g in d[d.user_id.notna()].groupby("user_id")}
    wt = d.action.value_counts(normalize=True)

    def est(dd):
        a = dd.groupby(["action", "止め"])[col].mean().unstack()
        if a.shape[1] < 2:
            return np.nan
        a = a.dropna()
        w = wt.reindex(a.index).fillna(0)
        if w.sum() == 0:
            return np.nan
        w = w / w.sum()
        return float((a[True] * w).sum() - (a[False] * w).sum())

    rng = np.random.default_rng(0)
    bs = [est(d.loc[np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)])])
          for _ in range(n)]
    bs = np.array([x for x in bs if np.isfinite(x)])
    return est(d), np.percentile(bs, 2.5), np.percentile(bs, 97.5), 2.8 * np.std(bs)


print("\n== 直前のエージェントの発言(行為で層化、止め − 止められなかった)==")
rows = []
for name, col in [("『終わった・問題ない』と言っていた(pt)", "済"), ("[参考] 発言の長さ(文字)", "長さ")]:
    d2 = c.copy()
    d2["済"] = d2.済.astype(float) * 100
    e, lo, hi, mde = boot(d2, col)
    rows.append({"指標": name, "差": round(e, 2), "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(mde, 2)})
t = pd.DataFrame(rows)
print(t.to_string(index=False))
print(f"\n  素の値: 止められた {c[c.止め].済.mean()*100:.1f}% ・ 止められなかった {c[~c.止め].済.mean()*100:.1f}%")

print("\n== 同じセッションの中で比べる(止めも止められなかったも両方あるセッション)==")
g = c.groupby("session_id").止め.agg(["sum", "count"])
ok = g[(g["sum"] > 0) & (g["count"] - g["sum"] > 0)].index
s = c[c.session_id.isin(ok)].copy()
w = s.groupby(["session_id", "止め"]).済.mean().unstack().dropna()
dif = (w[True] - w[False]) * 100
su = s.drop_duplicates("session_id").set_index("session_id").user_id.reindex(w.index)
users = su.dropna().unique()
idx = {u: w.index[su.values == u] for u in users}
rng = np.random.default_rng(0)
bs = [dif.loc[np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)])].mean()
      for _ in range(2000)]
print(f"  セッション {len(w):,}・人 {len(users):,}")
print(f"  セッションの中の差 {dif.mean():.2f}pt [{np.percentile(bs,2.5):.2f}, {np.percentile(bs,97.5):.2f}]"
      f"・MDE {2.8*np.std(bs):.2f}pt")
t2 = pd.DataFrame([{"指標": "同じセッションの中の差(pt)", "差": round(dif.mean(), 2),
                    "95%下": round(np.percentile(bs, 2.5), 2), "95%上": round(np.percentile(bs, 97.5), 2),
                    "MDE": round(2.8 * np.std(bs), 2)}])
pd.concat([t, t2], ignore_index=True).to_csv(f"{OUT}/agent_said_before.csv", index=False)

a = c[c.止め & (c.済 > 0)].sample(min(20, int((c.止め & (c.済 > 0)).sum())), random_state=1).copy()
a["発言"] = a.発言.map(lambda t: " ".join(str(t).split())[:220])
a["判定"] = ""
a[["session_id", "action", "発言", "判定"]].to_csv(f"{OUT}/audit_samples/agent_said_before.tsv", sep="\t", index=False)
print(f"\n{OUT}/audit_samples/agent_said_before.tsv に印の確かめ用 20 件を書いた")

"""2026-12-12: 直させたことは、セッションを越えると戻るか(主張 175 の次)。

なぜ
  主張 175 で「その直しに固有の語は、**同じセッションの中では 1 件も戻ってこない**」と分かった。
  失われるとすれば**セッションを越えたとき**。そこで戻るなら、
  「**書き残す必要があるのはセッションを越える分だけ**」が言える —— Human.md の値打ちの直の測り方。

やったこと
  主張 175 と同じ対(止めたコマンド → 通ったコマンド 696 件、重複は落とし済み)。
  消えたトークンのうち **珍しい語**(全体での出やすさが下位 50%)だけを見る
  (よく出る語は直しと関係なく戻るため。主張 175)。
  そのトークンが、
    (1) **同じセッションのその後**に戻るか(主張 175 の再掲)
    (2) **同じ人・同じリポジトリの、あとのセッション**に戻るか
  を比べる。(2) で戻るなら、直しはセッションを越えない。
  **下側の目安**: 同じ出やすさの関係ないトークンを当てて同じことをする。

  あわせて、**具体例**を書き出す(止めた言葉・消えた語・次のセッションで戻ったか)。

出力
  data/derived/across_sessions.csv
  data/derived/audit_samples/across_sessions.tsv  具体例

再現手順
  docker compose run --rm -T app python analyses/decision/across_sessions.py(約 5 分)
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
WORD = re.compile(r"[A-Za-z][\w.\-/]*|--?[A-Za-z][\w-]*")


def toks(s):
    out = set()
    for part in re.split(r"&&|\|\||;|\|", str(s)):
        w = WORD.findall(part.strip())
        if not w:
            continue
        out.add(w[0].lower())
        out |= {x.lower() for x in w if x.startswith("-") and len(x) > 1}
    return out


d = con.sql("select tool_call_id from 'data/derived/change_diff.parquet'").df()
v = con.sql("""select tool_call_id, session_id, user_id, repo_id, ts, command, follow_cmd_k3, reason_text
               from 'data/derived/veto_labels.parquet' where not is_entireio""").df().drop_duplicates("tool_call_id")
m = d.merge(v, on="tool_call_id", how="inner")
m = m[m.command.notna() & m.follow_cmd_k3.notna() & m.user_id.notna() & m.repo_id.notna()].copy()
m = m.drop_duplicates(subset=["user_id", "command", "follow_cmd_k3"]).reset_index(drop=True)
m["ts"] = pd.to_datetime(m.ts, utc=True).dt.tz_localize(None)
m["消えた"] = [toks(a) - toks(b) for a, b in zip(m.command, m.follow_cmd_k3)]

cmds = con.sql("""select session_id, user_id, repo_id, lower(coalesce(command,'')) as cmd, timestamp as ts
                  from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and command is not null and timestamp is not null""").df()
cmds["ts"] = pd.to_datetime(cmds.ts, utc=True).dt.tz_localize(None)
cmds["tk"] = [toks(x) for x in cmds.cmd]
GF = {}
for s in cmds.tk:
    for w in s:
        GF[w] = GF.get(w, 0) + 1
q = pd.Series({k: v2 / len(cmds) for k, v2 in GF.items()})
lo = q.quantile(0.5)
m["珍しい"] = [{x for x in k if q.get(x, 0) <= lo} for k in m.消えた]
m = m[m.珍しい.map(len) > 0].reset_index(drop=True)
print(f"== 珍しい語の消えた対 {len(m):,}・人 {m.user_id.nunique():,}・リポジトリ {m.repo_id.nunique():,} ==")

SES = {s: g for s, g in cmds.groupby("session_id")}
UR = {k: g for k, g in cmds.groupby(["user_id", "repo_id"])}


def after_same(sid, ts, tk):
    g = SES.get(sid)
    if g is None:
        return np.nan
    r = g[g.ts > ts]
    return np.nan if len(r) == 0 else float(any(tk & w for w in r.tk))


def after_other(u, rp, sid, ts, tk):
    g = UR.get((u, rp))
    if g is None:
        return np.nan
    r = g[(g.session_id != sid) & (g.ts > ts)]
    return np.nan if len(r) == 0 else float(any(tk & w for w in r.tk))


POOL = list(q[q <= lo].index)
rng = np.random.default_rng(0)
m["同じセッション"] = [after_same(s, t, k) for s, t, k in zip(m.session_id, m.ts, m.珍しい)]
m["あとのセッション"] = [after_other(u, rp, s, t, k)
                        for u, rp, s, t, k in zip(m.user_id, m.repo_id, m.session_id, m.ts, m.珍しい)]
m["[目安] 関係ない語・あとのセッション"] = [
    after_other(u, rp, s, t, {rng.choice(POOL) for _ in range(len(k))})
    for u, rp, s, t, k in zip(m.user_id, m.repo_id, m.session_id, m.ts, m.珍しい)]

users = m.user_id.unique()
idx = {u: g.index.values for u, g in m.groupby("user_id")}
BOOT = [np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)]) for _ in range(2000)]
rows = []
for c in ["同じセッション", "あとのセッション", "[目安] 関係ない語・あとのセッション"]:
    y = m[c].values
    if np.isfinite(y).sum() == 0:
        rows.append({"どこで": c, "戻ってきた率(%)": np.nan, "対": 0})
        continue
    e = np.nanmean(y) * 100
    bs = np.array([np.nanmean(y[b]) * 100 for b in BOOT])
    bs = bs[np.isfinite(bs)]
    rows.append({"どこで": c, "戻ってきた率(%)": round(e, 1),
                 "95%下": round(np.percentile(bs, 2.5), 1), "95%上": round(np.percentile(bs, 97.5), 1),
                 "対": int(np.isfinite(y).sum())})
t = pd.DataFrame(rows)
print("\n== 珍しい語は、どこで戻ってくるか ==")
print(t.to_string(index=False))
t.to_csv(f"{OUT}/across_sessions.csv", index=False)

print("\n== 具体例(あとのセッションが見られたものから)==")
ex = m[m.あとのセッション.notna()].copy()
ex["語"] = ex.珍しい.map(lambda s: " ".join(sorted(s))[:40])
ex["言葉"] = ex.reason_text.map(lambda x: " ".join(str(x).split())[:100])
ex["止めた"] = ex.command.map(lambda x: " ".join(str(x).split())[:90])
ex["通った"] = ex.follow_cmd_k3.map(lambda x: " ".join(str(x).split())[:90])
ex["戻った"] = np.where(ex.あとのセッション > 0, "戻った", "戻らない")
for lab in ["戻った", "戻らない"]:
    g = ex[ex.戻った == lab].head(5)
    print(f"\n--- {lab}({int((ex.戻った==lab).sum())} 件)---")
    for r in g.itertuples():
        print(f"  語: {r.語}")
        print(f"   止めた: {r.止めた}")
        print(f"   通った: {r.通った}")
        print(f"   言葉  : {r.言葉}")
ex[["session_id", "語", "戻った", "言葉", "止めた", "通った"]].to_csv(
    f"{OUT}/audit_samples/across_sessions.tsv", sep="\t", index=False)
print(f"\n{OUT}/audit_samples/across_sessions.tsv に {len(ex)} 件を書いた")

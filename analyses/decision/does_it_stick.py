"""2026-12-12: 人が直させたことは、そのあと定着するか。言葉にすると定着しやすいか。

なぜ
  主張 166 で「黙って止めても、言って止めても、その場のエージェントは同じだけ向きを変える」と分かった。
  だがそれは**その場**の話。**あとに残るか**は別の問い。
  主張 58 で「セッション内の個別抑止は働かない」(同じ行為をまた試す率は変わらない)と分かっているが、
  あれは**行為の種類**の粗さだった。ここでは**消えた具体物(トークン)の単位**で見る。
  さらに **言葉にした場合としなかった場合**で分ければ、
  「**言葉にすると定着するのか**」—— Human.md の処方にそのまま効く問いに答えられる。

やったこと
  止めたコマンドと、その後に通ったコマンドの対 696 件(主張 174 と同じ母集団、重複は落とし済み)。
  各対について**消えたトークン**(止めた側にあり通った側に無い。プログラム名・サブコマンド・フラグ)を取り、
  **そのトークンが、同じセッションのその後の呼び出しに再び現れるか**を見る。
    戻ってきた = 直しが定着しなかった
  **偽薬**: 同じ対で**消えなかった**トークン(両方にあるもの)。これは戻ってきて当たり前なので、
  上側の目安になる。さらに**別の対から取ったトークン**(その人のセッションに関係ない)も当てて、
  下側の目安にする。
  **言葉の有無**: 止めの理由文が 10 文字以上あるか(人が打ったものだけ)で分ける。

出力
  data/derived/does_it_stick.csv

再現手順
  docker compose run --rm -T app python analyses/decision/does_it_stick.py(約 5 分)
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
PASTE = re.compile(r"teammate-message|tool exec_command result|^\s*(?:#|```|/\w+\b)", re.M)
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
v = con.sql("""select tool_call_id, session_id, user_id, ts, command, follow_cmd_k3, reason_text
               from 'data/derived/veto_labels.parquet' where not is_entireio""").df().drop_duplicates("tool_call_id")
m = d.merge(v, on="tool_call_id", how="inner")
m = m[m.command.notna() & m.follow_cmd_k3.notna() & m.user_id.notna()].copy()
m = m.drop_duplicates(subset=["user_id", "command", "follow_cmd_k3"]).reset_index(drop=True)
m["ts"] = pd.to_datetime(m.ts, utc=True).dt.tz_localize(None)
m["消えた"] = [toks(a) - toks(b) for a, b in zip(m.command, m.follow_cmd_k3)]
m["残った"] = [toks(a) & toks(b) for a, b in zip(m.command, m.follow_cmd_k3)]
rt = m.reason_text.fillna("")
m["言葉あり"] = ((rt.str.len() >= 10) & (~rt.str.match(r"\s*[#`]")) & (~rt.str.contains(PASTE, regex=True)))
print(f"== 対 {len(m):,}・人 {m.user_id.nunique():,}・言葉あり {int(m.言葉あり.sum()):,}"
      f"({m.言葉あり.mean()*100:.1f}%)==")

sids = tuple(m.session_id.unique())
cmds = con.sql(f"""select session_id, lower(coalesce(command,'')) as cmd, timestamp as ts
                   from 'data/derived/tool_calls_cond.parquet'
                   where session_id in {sids} and command is not null and timestamp is not null""").df()
cmds["ts"] = pd.to_datetime(cmds.ts, utc=True).dt.tz_localize(None)
BY = {}
for s, g in cmds.sort_values("ts").groupby("session_id"):
    BY[s] = (g.ts.values, [toks(x) for x in g.cmd])

ALL = pd.Series([t for s in m.消えた for t in s]).value_counts()
rng = np.random.default_rng(0)
POOL = list(ALL.index)


def came_back(sid, ts, tk):
    a = BY.get(sid)
    if a is None or not tk:
        return np.nan
    T, L = a
    i = int(np.searchsorted(T, np.datetime64(ts), side="right"))
    rest = L[i:]
    if not rest:
        return np.nan
    return float(any(tk & w for w in rest))


rows = []
for nm, col in [("消えたトークン(直させたもの)", "消えた"), ("[上側の目安] 残ったトークン", "残った")]:
    m[f"戻った_{nm}"] = [came_back(s, t, k) for s, t, k in zip(m.session_id, m.ts, m[col])]
# 下側の目安: 別の対から取った、同じくらい出やすいトークン
fake = []
for s, t, k in zip(m.session_id, m.ts, m.消えた):
    if not k:
        fake.append(np.nan)
        continue
    f = {rng.choice(POOL) for _ in range(len(k))}
    fake.append(came_back(s, t, f))
m["戻った_[下側の目安] 関係ないトークン"] = fake

users = m.user_id.unique()
idx = {u: g.index.values for u, g in m.groupby("user_id")}
BOOT = [np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)]) for _ in range(2000)]
COLS = [c for c in m.columns if c.startswith("戻った_")]
out = []
for c in COLS:
    y = m[c].values
    e = np.nanmean(y) * 100
    bs = [np.nanmean(y[b]) * 100 for b in BOOT]
    bs = np.array([x for x in bs if np.isfinite(x)])
    out.append({"トークン": c.replace("戻った_", ""), "戻ってきた率(%)": round(e, 1),
                "95%下": round(np.percentile(bs, 2.5), 1), "95%上": round(np.percentile(bs, 97.5), 1),
                "対": int(np.isfinite(y).sum())})
t = pd.DataFrame(out)
print("\n== 直させたものは、そのあと戻ってくるか ==")
print(t.to_string(index=False))

print("\n== 言葉にしたかどうかで分ける(消えたトークンだけ)==")
col = "戻った_消えたトークン(直させたもの)"
rows2 = []
for k in [True, False]:
    y = m[m.言葉あり == k][col].values
    e = np.nanmean(y) * 100
    ix = {u: g.index.values for u, g in m[m.言葉あり == k].groupby("user_id")}
    us = list(ix)
    bs = [np.nanmean(m.loc[np.concatenate([ix[u] for u in rng.choice(us, len(us), replace=True)]), col].values) * 100
          for _ in range(1000)]
    bs = np.array([x for x in bs if np.isfinite(x)])
    rows2.append({"言葉": "あり" if k else "なし", "戻ってきた率(%)": round(e, 1),
                  "95%下": round(np.percentile(bs, 2.5), 1), "95%上": round(np.percentile(bs, 97.5), 1),
                  "対": int(np.isfinite(y).sum())})
t2 = pd.DataFrame(rows2)
print(t2.to_string(index=False))
d12 = rows2[0]["戻ってきた率(%)"] - rows2[1]["戻ってきた率(%)"]
print(f"  あり − なし = {d12:+.1f}pt")
pd.concat([t.assign(表="目安"), t2.rename(columns={"言葉": "トークン"}).assign(表="言葉の有無")],
          ignore_index=True).to_csv(f"{OUT}/does_it_stick.csv", index=False)
print(f"\n{OUT}/does_it_stick.csv を書いた")

# ---- 頑健性: よく出る語を外す ----
# `git`・`cd`・`echo` のような語は、直させたかどうかに関係なく戻ってくる。
# **全体での出やすさ**でトークンを 3 段に分け、珍しい語だけでも 80% 戻るのかを見る。
print("\n== 頑健性: トークンの出やすさで分ける ==")
GF = {}
for s in cmds.cmd:
    for w in toks(s):
        GF[w] = GF.get(w, 0) + 1
tot = len(cmds)
q = pd.Series({k: v / tot for k, v in GF.items()})
lo, hi = q.quantile(0.5), q.quantile(0.9)
rows3 = []
for nm, f in [("珍しい語(下位 50%)", lambda x: q.get(x, 0) <= lo),
               ("ふつうの語", lambda x: lo < q.get(x, 0) <= hi),
               ("よく出る語(上位 10%)", lambda x: q.get(x, 0) > hi)]:
    y = []
    for s, t, k in zip(m.session_id, m.ts, m.消えた):
        kk = {x for x in k if f(x)}
        y.append(came_back(s, t, kk))
    y = np.array(y, dtype=float)
    e = np.nanmean(y) * 100
    bs = [np.nanmean(y[b]) * 100 for b in BOOT[:500]]
    bs = np.array([x for x in bs if np.isfinite(x)])
    rows3.append({"段": nm, "戻ってきた率(%)": round(e, 1),
                  "95%下": round(np.percentile(bs, 2.5), 1), "95%上": round(np.percentile(bs, 97.5), 1),
                  "対": int(np.isfinite(y).sum())})
t3 = pd.DataFrame(rows3)
print(t3.to_string(index=False))
t3.to_csv(f"{OUT}/does_it_stick_rare.csv", index=False)
print(f"{OUT}/does_it_stick_rare.csv を書いた")

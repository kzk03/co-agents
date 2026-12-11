"""2026-12-12: 直させたことは定着するか —— 主張 175 の作り直し。

なぜ(前の版の何が誤りだったか)
  主張 175 で「その直しに固有の語は同じセッションの中で 1 件も戻ってこない(0.0%)」としたが、
  **その「珍しい語」は 100% が全体で 1 回しか出ない語**だった。**戻りようがない**ので 0.0% は当たり前。
  出やすさで段に分けたこと自体は正しかったが、**下位 50% が全部 hapax(1 回語)**になる分布だった
  (ちがうトークン 99,894 のうち 60.6% が 1 回だけ)。

  もう 1 つ誤りがあった: 「その後」の窓を**止めた時刻**から取っていたので、
  **通ったコマンド自身**が窓に入り、残ったトークンは必ず戻る(100%)ことになっていた。

やり直し
  - **戻る目のある語だけ**を見る: 全体で **5 回以上**出るトークン
  - 窓は**通ったコマンドの後**から始める(通ったコマンド自身を入れない)
  - **対照は「残ったトークン」**(止めたコマンドにも通ったコマンドにもある語)。
    同じ場面・同じセッションにあって、**消されなかった**もの。これと比べれば
    「消されたから戻らない」のか「ただ出にくいだけ」かを分けられる
  - **出やすさの段でそろえる**(5-20 回 / 21-100 回 / 101 回以上)
  - 同じセッションの中と、**同じ人・同じリポジトリのあとのセッション**の両方で見る

出力
  data/derived/does_it_stick2.csv
  data/derived/audit_samples/does_it_stick2.tsv  具体例

再現手順
  docker compose run --rm -T app python analyses/decision/does_it_stick2.py(約 6 分)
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


cmds = con.sql("""select session_id, user_id, repo_id, lower(coalesce(command,'')) as cmd, timestamp as ts
                  from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and command is not null and timestamp is not null""").df()
cmds["ts"] = pd.to_datetime(cmds.ts, utc=True).dt.tz_localize(None)
cmds["tk"] = [toks(x) for x in cmds.cmd]
GF = {}
for s in cmds.tk:
    for w in s:
        GF[w] = GF.get(w, 0) + 1
g = pd.Series(GF)
print(f"== コマンド {len(cmds):,}・ちがうトークン {len(g):,}(1 回だけ {int((g==1).sum()):,}={(g==1).mean()*100:.1f}%)==")

d = con.sql("select tool_call_id from 'data/derived/change_diff.parquet'").df()
v = con.sql("""select tool_call_id, session_id, user_id, repo_id, ts, command, follow_cmd_k3, reason_text
               from 'data/derived/veto_labels.parquet' where not is_entireio""").df().drop_duplicates("tool_call_id")
m = d.merge(v, on="tool_call_id", how="inner")
m = m[m.command.notna() & m.follow_cmd_k3.notna() & m.user_id.notna() & m.repo_id.notna()].copy()
m = m.drop_duplicates(subset=["user_id", "command", "follow_cmd_k3"]).reset_index(drop=True)
m["ts"] = pd.to_datetime(m.ts, utc=True).dt.tz_localize(None)

SES = {s: gg.sort_values("ts") for s, gg in cmds.groupby("session_id")}
UR = {k: gg.sort_values("ts") for k, gg in cmds.groupby(["user_id", "repo_id"])}


def follow_ts(sid, ts, fc):
    """通ったコマンドの時刻(見つからなければ止めの時刻)。"""
    gg = SES.get(sid)
    if gg is None:
        return ts
    r = gg[(gg.ts > ts) & (gg.cmd.str[:80] == str(fc).lower()[:80])]
    return r.ts.iloc[0] if len(r) else ts


rows = []
BAND = [(5, 20, "5-20 回"), (21, 100, "21-100 回"), (101, 10**9, "101 回以上")]
for r in m.itertuples():
    ft = follow_ts(r.session_id, r.ts, r.follow_cmd_k3)
    a, b = toks(r.command), toks(r.follow_cmd_k3)
    sg = SES.get(r.session_id)
    ug = UR.get((r.user_id, r.repo_id))
    same = sg[sg.ts > ft] if sg is not None else None
    other = ug[(ug.session_id != r.session_id) & (ug.ts > ft)] if ug is not None else None
    for kind, S in [("消えた(直させた)", a - b), ("[対照] 残った", a & b)]:
        for t in S:
            n = int(g.get(t, 0))
            if n < 5:
                continue
            band = next((x[2] for x in BAND if x[0] <= n <= x[1]), None)
            rows.append({"種類": kind, "語": t, "出現回数": n, "段": band,
                         "user_id": r.user_id, "session_id": r.session_id,
                         "同じセッション": (np.nan if same is None or len(same) == 0
                                            else float(any(t in w for w in same.tk))),
                         "あとのセッション": (np.nan if other is None or len(other) == 0
                                              else float(any(t in w for w in other.tk))),
                         "言葉": " ".join(str(r.reason_text).split())[:110],
                         "止めた": " ".join(str(r.command).split())[:90],
                         "通った": " ".join(str(r.follow_cmd_k3).split())[:90]})
x = pd.DataFrame(rows)
print(f"  語の件数 {len(x):,}(消えた {int((x.種類.str.startswith('消えた')).sum()):,}・"
      f"対照 {int((x.種類.str.startswith('[対照]')).sum()):,})")

users = x.user_id.unique()
idx = {u: gg.index.values for u, gg in x.groupby("user_id")}
rng = np.random.default_rng(0)
BOOT = [np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)]) for _ in range(1000)]
out = []
for col in ["同じセッション", "あとのセッション"]:
    for band in [b[2] for b in BAND]:
        for kind in ["消えた(直させた)", "[対照] 残った"]:
            s = x[(x.段 == band) & (x.種類 == kind)]
            y = s[col].values
            if np.isfinite(y).sum() < 20:
                continue
            e = np.nanmean(y) * 100
            bs = []
            for b in BOOT[:300]:
                sub = x.loc[b]
                yy = sub[(sub.段 == band) & (sub.種類 == kind)][col].values
                if np.isfinite(yy).sum():
                    bs.append(np.nanmean(yy) * 100)
            out.append({"どこで": col, "段": band, "種類": kind, "戻ってきた率(%)": round(e, 1),
                        "95%下": round(np.percentile(bs, 2.5), 1),
                        "95%上": round(np.percentile(bs, 97.5), 1),
                        "語": int(np.isfinite(y).sum())})
t = pd.DataFrame(out)
print("\n== 戻ってきた率(出やすさの段でそろえた)==")
print(t.to_string(index=False))
t.to_csv(f"{OUT}/does_it_stick2.csv", index=False)

ex = x[(x.種類 == "消えた(直させた)") & x.同じセッション.notna() & (x.出現回数 >= 5)].copy()
ex["戻った"] = np.where(ex.同じセッション > 0, "戻った", "戻らない")
ex[["語", "出現回数", "戻った", "あとのセッション", "言葉", "止めた", "通った"]].to_csv(
    f"{OUT}/audit_samples/does_it_stick2.tsv", sep="\t", index=False)
print(f"\n{OUT}/audit_samples/does_it_stick2.tsv に {len(ex)} 件を書いた")

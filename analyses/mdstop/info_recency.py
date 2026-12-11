"""2026-12-11: 人が名指しした物を、エージェントは**どれくらい前に**見ていたか(主張 134 の次)。

なぜ
  主張 134 で、人が止めるときに名指しする物の 97.6% はエージェントの画面に既に出ていた。
  だが「見ていた」の中身は 2 通りあり、出口がまるで違う:
    - **直前に見ていた** … 同じ物を見たうえで人が違う判断をした → **人を残す設計**の話
    - **ずっと前に見たきり** … 見たが流した・文脈から落ちた → **要約・文脈の設計**の話
  どちらが多いかで、本研究の出口が変わる。

やったこと
  主張 134 で「前に見ていた(a)」と判定した止めについて、
  手がかりが**最後に画面に出た行**から止めまでの距離を 3 つの物差しで測る:
    (1) 行の数(tool_result 等の本文の行)
    (2) 秒
    (3) そのセッションの全行に対する位置(0 = 直前、1 = セッションの頭)
  負の対照: 止めの時刻をそのセッションの別の時点にずらして同じことをする(200 回・seed 0)。
  本物のほうが近ければ、「人は**今まさに見えている物**について口を出している」と言える。

出力
  data/derived/info_recency.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/info_recency.py(約 5 分)
"""
import re

import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
EXT = (r"py|ts|tsx|js|jsx|mjs|json|ya?ml|toml|md|rs|go|java|kt|rb|php|sh|bash|zsh|sql|lock|cfg|ini|txt|"
       r"html|css|scss|swift|c|cpp|h|hpp|cs|env|gradle|xml|csv|proto|tf|dockerfile")
FILE = re.compile(rf"\b([\w.\-/]+\.(?:{EXT}))\b", re.I)
TICK = re.compile(r"`([^`\n]{2,60})`")
STOP = {"index.ts", "index.js", "main.py", "readme.md", "package.json", "test", "tests", "src", "npm", "git",
        "ls", "cd", "yes", "no", "ok", "true", "false", "null", "none", "it", "the", "a", "an", "run", "build"}
PASTE = re.compile(r"teammate-message|tool exec_command result|^\s*(?:#|```|/\w+\b)", re.M)


def handles(t):
    s, h = str(t), set()
    for m in FILE.findall(s):
        b = m.split("/")[-1].lower()
        if b not in STOP and len(b) > 3:
            h.add(b)
    for m in TICK.findall(s):
        for w in re.findall(r"[\w.\-/]{3,}", m):
            b = w.split("/")[-1].lower()
            if b not in STOP and len(b) > 3 and not b.isdigit():
                h.add(b)
    return h


v = con.sql("""select session_id, user_id, act, ts, reason_text
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null
                 and length(coalesce(reason_text,'')) >= 10""").df()
v["ts"] = pd.to_datetime(v.ts, utc=True).dt.tz_localize(None)
v = v[(v.reason_text.str.len() < 600) & (~v.reason_text.str.match(r"\s*[#`]"))
      & (~v.reason_text.str.contains(PASTE, regex=True))].copy()
v["h"] = v.reason_text.map(handles)
v = v[v.h.map(len) > 0].copy()
sids = tuple(v.session_id.unique())
KINDS = ("tool_result", "tool_use", "assistant_response", "attachment", "file_snapshot")
cv = con.sql(f"""select session_id, timestamp as ts, lower(content) as c
                 from 'data/swe-chat/conversations.parquet'
                 where session_id in {sids} and turn_type in {KINDS}
                   and content is not null and timestamp is not null""").df()
cv["ts"] = pd.to_datetime(cv.ts, utc=True).dt.tz_localize(None)
BY = {sid: (g.ts.values, g.c.tolist()) for sid, g in cv.sort_values("ts").groupby("session_id")}
print(f"== 止め {len(v)} 件・見たテキスト {len(cv):,} 行 ==")


def last_seen(sid, ts, h):
    """手がかりが最後に出た行から止めまでの距離。前に出ていなければ None。"""
    T, C = BY[sid]
    i = int(np.searchsorted(T, np.datetime64(ts)))
    for k in range(i - 1, -1, -1):
        if any(x in C[k] for x in h):
            return i - 1 - k, (np.datetime64(ts) - T[k]) / np.timedelta64(1, "s"), (i - 1 - k) / max(i, 1)
    return None


r = [last_seen(s, t, h) for s, t, h in zip(v.session_id, v.ts, v.h)]
d = pd.DataFrame([x for x in r if x], columns=["行の数", "秒", "位置"])
d["user_id"] = [u for u, x in zip(v.user_id, r) if x]
print(f"  前に見ていた {len(d)} 件\n")

print("== 最後に見てから止めまでの距離 ==")
q = d[["行の数", "秒"]].describe(percentiles=[.25, .5, .75, .9]).round(1)
print(q.to_string())
print("\n  直前の行で見ていた(距離 0): {:.1f}%".format((d.行の数 == 0).mean() * 100))
for k in [1, 3, 5, 10, 20]:
    print(f"  直前 {k} 行以内: {(d.行の数 <= k).mean()*100:.1f}% ・ 直前 {k} 分以内: {(d.秒 <= k*60).mean()*100:.1f}%")

print("\n== 負の対照: 止めの時刻をそのセッションの別の時点にずらす(200 回・seed 0)==")
rng = np.random.default_rng(0)
sh = {"中央の行": [], "5 行以内(%)": [], "中央の秒": []}
for _ in range(200):
    rows = []
    for sid, h_ in zip(v.session_id, v.h):
        T, C = BY[sid]
        i = int(rng.integers(1, len(T) + 1))
        for k in range(i - 1, -1, -1):
            if any(x in C[k] for x in h_):
                rows.append((i - 1 - k, (T[i - 1] - T[k]) / np.timedelta64(1, "s")))
                break
    a = np.array(rows)
    sh["中央の行"].append(np.median(a[:, 0]))
    sh["5 行以内(%)"].append((a[:, 0] <= 5).mean() * 100)
    sh["中央の秒"].append(np.median(a[:, 1]))
real = {"中央の行": d.行の数.median(), "5 行以内(%)": (d.行の数 <= 5).mean() * 100, "中央の秒": d.秒.median()}
rows = [{"指標": k, "本物": round(real[k], 1), "時刻をずらすと": round(np.mean(sh[k]), 1),
         "95%下": round(np.percentile(sh[k], 2.5), 1), "95%上": round(np.percentile(sh[k], 97.5), 1)}
        for k in real]
t = pd.DataFrame(rows)
print(t.to_string(index=False))

# 人を単位の bootstrap
print("\n== 人を単位の bootstrap(2,000 回・seed 0)==")
dd = d[d.user_id.notna()]
users = dd.user_id.unique()
idx = {u: g.index.values for u, g in dd.groupby("user_id")}
rng = np.random.default_rng(0)
out = []
for name, y in [("直前 5 行以内(%)", (dd.行の数 <= 5).astype(float) * 100),
                ("直前 1 分以内(%)", (dd.秒 <= 60).astype(float) * 100)]:
    bs = [y.loc[np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)])].mean()
          for _ in range(2000)]
    out.append({"指標": name, "値": round(y.mean(), 1), "95%下": round(np.percentile(bs, 2.5), 1),
                "95%上": round(np.percentile(bs, 97.5), 1), "MDE(pt)": round(2.8 * np.std(bs), 2)})
tb = pd.DataFrame(out)
print(tb.to_string(index=False))
pd.concat([t.assign(表="負の対照"), tb.assign(表="bootstrap")], ignore_index=True).to_csv("data/derived/info_recency.csv", index=False)
print("\ndata/derived/info_recency.csv を書いた")

# 図のために、1 件ごとの距離と負の対照の分布を保存する
d[["行の数", "秒", "位置"]].to_csv("data/derived/info_recency_items.csv", index=False)
ctl = []
rng = np.random.default_rng(1)
for _ in range(200):
    for sid, h_ in zip(v.session_id, v.h):
        T, C = BY[sid]
        i = int(rng.integers(1, len(T) + 1))
        for k in range(i - 1, -1, -1):
            if any(x in C[k] for x in h_):
                ctl.append(i - 1 - k)
                break
pd.DataFrame({"行の数": ctl}).to_csv("data/derived/info_recency_ctl.csv", index=False)
print(f"図用に {len(d)} 件と対照 {len(ctl):,} 件を保存した")

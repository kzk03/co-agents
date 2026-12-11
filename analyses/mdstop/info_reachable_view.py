"""2026-12-11: 主張 133 の「前にも後にも無い 20.6%」を、エージェントが**実際に見たテキスト**で測り直す。

なぜ
  主張 133 の当たり判定は `tool_calls_cond` の `file_path` と `command` しか見ていない。
  そのため**ファイルの中身に出てくる識別子**(`sorted_disallowed`・`geom_text()`・`text_search`)は当たらず、
  「前にも後にも無い(= 人しか持っていない)」を過大に見ていた。読んだ 10 件の半分がこれだった。
  `conversations` には **tool_result の本文**(平均 1,910 文字・195 万行)がある。
  エージェントが画面で実際に見たテキストで測り直せば、**「人しか持っていない情報」の上限がどこまで下がるか**が分かる。

やったこと
  主張 133 と同じ手がかり(ファイル名・パス・`バッククォート`の中の語)・同じ止め(人が打った理由文)。
  当たり判定だけを差し替える:
    そのセッションの **tool_result / tool_use / assistant_response / attachment / file_snapshot** の本文に
    手がかりの文字列が出てくるか。止めの時刻の前・後で分ける。
  段は主張 133 と同じ a / b / c / d。**読めるのは a+b 対 c だけ**(主張 133 の負の対照 2 による)。

  負の対照: 理由文を**別のセッションの止め**に付け替える(200 回・seed 0)。
  主張 133 と違って見るテキストが桁違いに多いので、「何でも当たる」ようになっていないかをここで確かめる。

出力
  data/derived/info_reachable_view.csv
  data/derived/audit_samples/info_reachable_view.tsv  c と判定した分を読む用

再現手順
  docker compose run --rm -T app python analyses/mdstop/info_reachable_view.py(約 5 分)
"""
import os
import re

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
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
    s = str(t)
    h = set()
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
print(f"== 人が打った止めで手がかりのあるもの {len(v):,} 件・セッション {v.session_id.nunique():,} ==")

sids = tuple(v.session_id.unique())
KINDS = ("tool_result", "tool_use", "assistant_response", "attachment", "file_snapshot")
cv = con.sql(f"""select session_id, timestamp as ts, lower(content) as c
                 from 'data/swe-chat/conversations.parquet'
                 where session_id in {sids} and turn_type in {KINDS}
                   and content is not null and timestamp is not null""").df()
cv["ts"] = pd.to_datetime(cv.ts, utc=True).dt.tz_localize(None)
print(f"  エージェントが見たテキスト {len(cv):,} 行・{cv.c.str.len().sum()/1e6:.0f}M 文字")

# セッションごとに「止めの時刻より前」「後」の本文をひとつに連ねる(手がかりは文字列で探す)
BY = {}
for sid, g in cv.sort_values("ts").groupby("session_id"):
    BY[sid] = (g.ts.values, g.c.tolist())


def split(sid, ts, h):
    if sid not in BY or not h:
        return "d 手がかりが無い"
    T, C = BY[sid]
    i = int(np.searchsorted(T, np.datetime64(ts)))
    bt = "\n".join(C[:i])
    at = "\n".join(C[i:])
    before = any(x in bt for x in h)
    after = any(x in at for x in h)
    return "a 前に見ていた" if before else ("b 後にだけ見た" if after else "c 前にも後にも無い")


v["段"] = [split(s, t, h) for s, t, h in zip(v.session_id, v.ts, v.h)]
m = v[v.段 != "d 手がかりが無い"]
print("\n== エージェントが実際に見たテキストで測ると ==")
n = m.段.value_counts().sort_index()
t = pd.DataFrame({"段": n.index, "件数": n.values, "割合(%)": (n.values / len(m) * 100).round(1)})
print(t.to_string(index=False))
print(f"  自分の視野にあった(a+b) {(m.段 != 'c 前にも後にも無い').mean()*100:.1f}%")
print("  参考 主張 133(file_path と command だけ): a+b 79.4%・c 20.6%")

print("\n== 負の対照: 理由文を別のセッションの止めに付け替える(200 回・seed 0)==")
rng = np.random.default_rng(0)
sh = []
for _ in range(200):
    k = rng.permutation(len(m))
    r = [split(s_, t_, h_) for s_, t_, h_ in zip(m.session_id, m.ts, m.h.values[k])]
    sh.append(np.mean([x != "c 前にも後にも無い" for x in r]))
print(f"  本物 {(m.段 != 'c 前にも後にも無い').mean()*100:.1f}% ・ 付け替えると "
      f"{np.mean(sh)*100:.1f}% [{np.percentile(sh,2.5)*100:.1f}, {np.percentile(sh,97.5)*100:.1f}]")

print("\n== 人を単位の bootstrap(2,000 回・seed 0)==")
mm = m[m.user_id.notna()].copy()
users = mm.user_id.unique()
rng = np.random.default_rng(0)
idx = {u: g.index.values for u, g in mm.groupby("user_id")}
rows = []
for k in sorted(m.段.unique()):
    y = (mm.段 == k).astype(float)
    bs = [y.loc[np.concatenate([idx[u] for u in rng.choice(users, len(users), replace=True)])].mean()
          for _ in range(2000)]
    lo, hi = np.percentile(bs, [2.5, 97.5])
    rows.append({"段": k, "割合(%)": round(y.mean()*100, 1), "95%下": round(lo*100, 1),
                 "95%上": round(hi*100, 1), "MDE(pt)": round(2.8*np.std(bs)*100, 2)})
tb = pd.DataFrame(rows)
print(tb.to_string(index=False))
tb.to_csv(f"{OUT}/info_reachable_view.csv", index=False)

c = m[m.段 == "c 前にも後にも無い"].copy()
c["本文"] = c.reason_text.map(lambda t: " ".join(str(t).split())[:200])
c["手がかり"] = c.h.map(lambda s: " ".join(sorted(s))[:80])
c["判定"] = ""
c[["session_id", "act", "手がかり", "本文", "判定"]].to_csv(f"{OUT}/audit_samples/info_reachable_view.tsv", sep="\t", index=False)
print(f"\nc と判定した {len(c)} 件を {OUT}/audit_samples/info_reachable_view.tsv に書いた")

# ---- 負の対照 2: 止めの時刻をそのセッションの別の時点にずらす ----
# 主張 133 では、この対照で「前に触っていた」が動かず、a と b の分けが読めないと分かった。
# 見るテキストを増やした今も同じかを確かめる。
print("\n== 負の対照 2: 止めの時刻をそのセッションの別の時点にずらす(200 回)==")
rng = np.random.default_rng(0)
sh2 = []
for _ in range(200):
    rr = []
    for sid, h_ in zip(m.session_id, m.h):
        T, C = BY[sid]
        i2 = int(rng.integers(0, len(T)))
        rr.append(any(x in "\n".join(C[:i2]) for x in h_))
    sh2.append(np.mean(rr))
print(f"  本物の『前に見ていた』 {(m.段 == 'a 前に見ていた').mean()*100:.1f}% ・ "
      f"時刻をずらすと {np.mean(sh2)*100:.1f}% [{np.percentile(sh2,2.5)*100:.1f}, {np.percentile(sh2,97.5)*100:.1f}]")

# ---- 頑健性: 短い手がかりは偶然当たりやすい。長いものだけで見る ----
print("\n== 頑健性: 手がかりの長さで絞る ==")
rows = []
for L in [0, 8, 10, 12]:
    vv = v.copy()
    vv["h2"] = vv.h.map(lambda s: {x for x in s if len(x) >= L})
    vv = vv[vv.h2.map(len) > 0]
    r = [split(s_, t_, h_) for s_, t_, h_ in zip(vv.session_id, vv.ts, vv.h2)]
    r = [x for x in r if x != "d 手がかりが無い"]
    rows.append({"手がかりの最短の長さ": L or "絞らない", "件数": len(r),
                 "視野にあった a+b(%)": round(np.mean([x != "c 前にも後にも無い" for x in r]) * 100, 1)})
print(pd.DataFrame(rows).to_string(index=False))

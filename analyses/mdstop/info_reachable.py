"""2026-12-11: 人が止めるときに出す情報は、エージェントが自分で取れたものか。

なぜ
  主張 131 で、前もって書けない止めの中身は 3 つに割れた ——
  人の判断そのもの 39.1%・**人しか持っていない情報 25.2%**・次の指示 31.9%。
  このうち「人しか持っていない情報」は、本当に人しか持っていないのか。
  エージェントが自分で走らせれば分かること(「bun run lint failed」)なら、**聞く設計・探す設計で減らせる**。
  人の環境や頭の中にしかないこと(「I set it up in github actions env vars」)なら、**減らせない = 人が居続ける理由**。
  これは「人がやるべきことは何か」に直に効く。

やったこと(セッションの中での自然な測り方)
  止めの理由文から**手がかり**(ファイル名・パス・`バッククォート`で囲まれた語)を取り出し、
  **同じセッションでエージェントがその手がかりに触ったか**を、止めの前後で分けて見る。

    (a) 前に触っていた   … 情報はエージェントの手元にあった(読めていたのに使えなかった)
    (b) 後にだけ触った   … 言われてから自分で取りに行けた
                           → **言われる前にも取れた**。聞く・探す設計で減らせる側
    (c) 前にも後にも無い … セッションの道具では取れない。人の外の世界の情報
    (d) 手がかりが無い   … ファイル名もコマンドも出てこない(判断・指示の文が多い)

  (b) が「取りに行けた」の証拠になるのは、**同じセッションの同じ道具で実際に取れている**から。
  能力の有無を推測せず、**後の行動で明かされた能力**で測る。

  負の対照: 理由文を**同じセッションの別の止め**に入れ替えて同じことをする(2,000 回・seed 0)。
  入れ替えても当たるなら、それは手がかりが具体的でなく、語がありふれているだけ。

出力
  data/derived/info_reachable.csv
  data/derived/audit_samples/info_reachable.tsv  (b) と (c) を 10 件ずつ読む用

再現手順
  docker compose run --rm -T app python analyses/mdstop/info_reachable.py(約 4 分)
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

EXT = (r"py|ts|tsx|js|jsx|mjs|json|ya?ml|toml|md|rs|go|java|kt|rb|php|sh|bash|zsh|sql|lock|cfg|ini|txt|"
       r"html|css|scss|swift|c|cpp|h|hpp|cs|env|gradle|xml|csv|proto|tf|dockerfile")
FILE = re.compile(rf"\b([\w.\-/]+\.(?:{EXT}))\b", re.I)
TICK = re.compile(r"`([^`\n]{2,60})`")
# ありふれていて手がかりにならない語は落とす
STOP = {"index.ts", "index.js", "main.py", "readme.md", "package.json", "test", "tests", "src", "npm", "git",
        "ls", "cd", "yes", "no", "ok", "true", "false", "null", "none", "it", "the", "a", "an", "run", "build"}


def handles(t):
    """理由文から手がかり(ファイル名・バッククォートの中の語)を取り出す。"""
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


print("== 止め(理由の文 10 文字以上)==")
v = con.sql("""select session_id, user_id, tool_call_id, act, ts, reason_text
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null
                 and length(coalesce(reason_text,'')) >= 10""").df()
v["ts"] = pd.to_datetime(v.ts, utc=True).dt.tz_localize(None)
# 2026-12-11: 読んだ 30 件で、「前に触っていた」側の 10 件中 8 件が**人が打っていない貼り付け**だった
# (別の Claude からの teammate-message、監査結果の表、端末の出力、/コマンドの定義)。
# 貼り付けはエージェントが触ったファイル名をそのまま含むので、当たりを水増しする。落とす。
PASTE = re.compile(r"teammate-message|tool exec_command result|^\s*(?:#|```|/\w+\b)", re.M)
v["人が打った"] = ((v.reason_text.str.len() < 600)
                & (~v.reason_text.str.match(r"\s*[#`]"))
                & (~v.reason_text.str.contains(PASTE, regex=True)))
print(f"  うち人が打ったもの {int(v.人が打った.sum()):,}(貼り付け {int((~v.人が打った).sum()):,} 件を落とす)")
v["h"] = v.reason_text.map(handles)
print(f"  {len(v):,} 件・手がかりのあるもの {int((v.h.map(len) > 0).sum()):,} 件")

print("== そのセッションでエージェントが触ったもの ==")
sids = tuple(v.session_id.unique())
tc = con.sql(f"""select session_id, timestamp as ts, lower(coalesce(file_path,'')) as fp,
                        lower(coalesce(command,'')) as cmd
                 from 'data/derived/tool_calls_cond.parquet'
                 where session_id in {sids} and timestamp is not null""").df()
tc["ts"] = pd.to_datetime(tc.ts, utc=True).dt.tz_localize(None)
tc["key"] = tc.fp.str.split("/").str[-1]
print(f"  呼び出し {len(tc):,} 本・セッション {tc.session_id.nunique():,}")

# セッションごとに (時刻, キー集合) を作る。command は語に割って入れる
tc["words"] = (tc.key + " " + tc.cmd).map(lambda s: set(w for w in re.findall(r"[\w.\-]{4,}", s)))
BY = {}
for sid, g in tc.sort_values("ts").groupby("session_id"):
    BY[sid] = (g.ts.values, g.words.tolist())


def split(sid, ts, h):
    """手がかりが、止めの前に触られたか・後に触られたか。"""
    if sid not in BY or not h:
        return "d 手がかりが無い"
    T, W = BY[sid]
    i = int(np.searchsorted(T, np.datetime64(ts)))
    before = any(h & w for w in W[:i])
    after = any(h & w for w in W[i:])
    return "a 前に触っていた" if before else ("b 後にだけ触った" if after else "c 前にも後にも無い")


v["段"] = [split(s, t, h) for s, t, h in zip(v.session_id, v.ts, v.h)]
print("\n== 人が出した情報は、エージェントが自分で取れたか ==")
n = v.段.value_counts().sort_index()
t = pd.DataFrame({"段": n.index, "件数": n.values, "全体の割合(%)": (n.values / len(v) * 100).round(1)})
# 手がかりのあるものだけの割合も出す
m = v[v.段 != "d 手がかりが無い"]
t["手がかりのある中の割合(%)"] = [round((m.段 == k).mean() * 100, 1) if k != "d 手がかりが無い" else np.nan for k in n.index]
print(t.to_string(index=False))
print(f"\n  手がかりのある止め {len(m):,} 件")

print("\n== 人が打ったものだけ ==")
vh = v[v.人が打った]
mh0 = vh[vh.段 != "d 手がかりが無い"]
nh = vh.段.value_counts().sort_index()
th = pd.DataFrame({"段": nh.index, "件数": nh.values,
                   "全体の割合(%)": (nh.values / len(vh) * 100).round(1),
                   "手がかりのある中の割合(%)": [round((mh0.段 == k).mean()*100, 1) if k != "d 手がかりが無い" else np.nan for k in nh.index]})
print(th.to_string(index=False))
print(f"  人が打った止め {len(vh):,} 件・そのうち手がかりのあるもの {len(mh0):,} 件")
print(f"  自分で取れた(a+b) {(mh0.段 != 'c 前にも後にも無い').mean()*100:.1f}%")

print("\n== 負の対照 1: 理由文を別のセッションの止めに付け替える ==")
# 同じセッションの中で入れ替えても値は動かない(当たり判定がセッション全体の語の集まりに対するため、
# 構造上まったく同じ値になる)。意味のある対照は**別のセッション**に付け替えること。
mh = m.copy()
rng = np.random.default_rng(0)
sh = []
for _ in range(200):
    k = rng.permutation(len(mh))
    r = [split(s_, t_, h_) for s_, t_, h_ in zip(mh.session_id, mh.ts, mh.h.values[k])]
    sh.append(np.mean([x != "c 前にも後にも無い" for x in r]))
print(f"  本物 {(m.段 != 'c 前にも後にも無い').mean()*100:.1f}% ・ "
      f"別のセッションに付け替えると {np.mean(sh)*100:.1f}% "
      f"[{np.percentile(sh,2.5)*100:.1f}, {np.percentile(sh,97.5)*100:.1f}](200 回)")

print("\n== 負の対照 2: 止めの時刻をそのセッションの別の時点にずらす ==")
# 「前に触っていた」が中身ではなく**位置**(セッションの後ろのほうで止まる)から来ていないか。
sh2 = []
for _ in range(200):
    rr = []
    for sid, h_ in zip(mh.session_id, mh.h):
        if sid not in BY:
            continue
        T, W = BY[sid]
        i2 = int(rng.integers(0, len(T)))
        before = any(h_ & w for w in W[:i2])
        after = any(h_ & w for w in W[i2:])
        rr.append("a" if before else ("b" if after else "c"))
    sh2.append(np.mean([x == "a" for x in rr]))
print(f"  本物の『前に触っていた』 {(m.段 == 'a 前に触っていた').mean()*100:.1f}% ・ "
      f"時刻をずらすと {np.mean(sh2)*100:.1f}% "
      f"[{np.percentile(sh2,2.5)*100:.1f}, {np.percentile(sh2,97.5)*100:.1f}](200 回)")

# 人を単位の bootstrap
print("\n== 人を単位の bootstrap(2,000 回・seed 0)==")
mm = mh0[mh0.user_id.notna()].copy()   # 人が打ったものだけ
users = mm.user_id.unique()
rng = np.random.default_rng(0)
idx = {u: gg.index.values for u, gg in mm.groupby("user_id")}
rows = []
for k in ["a 前に触っていた", "b 後にだけ触った", "c 前にも後にも無い"]:
    y = (mm.段 == k).astype(float)
    bs = []
    for _ in range(2000):
        pick = rng.choice(users, len(users), replace=True)
        bs.append(y.loc[np.concatenate([idx[u] for u in pick])].mean())
    lo, hi = np.percentile(bs, [2.5, 97.5])
    rows.append({"段": k, "割合(%)": round(y.mean() * 100, 1), "95%下": round(lo * 100, 1),
                 "95%上": round(hi * 100, 1), "MDE(pt)": round(2.8 * np.std(bs) * 100, 2)})
tb = pd.DataFrame(rows)
print(tb.to_string(index=False))
tb.to_csv(f"{OUT}/info_reachable.csv", index=False)

# 読む用
a = pd.concat([mh0[mh0.段 == k].sample(min(10, (mh0.段 == k).sum()), random_state=1) for k in
               ["b 後にだけ触った", "c 前にも後にも無い", "a 前に触っていた"]])
a["本文"] = a.reason_text.map(lambda t: " ".join(str(t).split())[:200])
a["手がかり"] = a.h.map(lambda s: " ".join(sorted(s))[:80])
a["判定"] = ""
a[["session_id", "act", "段", "手がかり", "本文", "判定"]].to_csv(f"{OUT}/audit_samples/info_reachable.tsv", sep="\t", index=False)
print(f"\n{OUT}/audit_samples/info_reachable.tsv に 30 件を書いた")

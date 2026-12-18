"""T2-5(任意)負債の印として自己申告の負債(SATD)を使えるかの下調べ(2026-12-15、トラック 2)。

背景: 人のやり方と後の負債の比べは「決められない」(主張 34・37・83・84)。SATD(TODO・FIXME・HACK・XXX のコメント)は
  書いた本人が負債と認めたもので、AI エージェントの SATD を扱う査読付きの先行研究がある(MSR 2026)。
何をしたか:
  エージェントの Edit・MultiEdit・Write(conversations.parquet の tool_input_json、(session_id, tool_call_id) で重複を除く)で、
  新しく足された行 = Edit は new_string の行のうち old_string に無い行、Write は content の全行、MultiEdit は edits ごとに同じ。
  SATD の行 = コメントの印(# // /* * -- <!-- ;)の後に TODO・FIXME・HACK・XXX が大文字の語として出る行。
  コードのファイルだけ(拡張子で .md・.txt・.rst・.json・.lock 等を除く)。entireio は除く。
  outcome(tool_calls、同じキーで重複を除いて結ぶ)が ok の呼び出し(実際に書かれたもの)を数える。
  比べる候補: 人が止めた後(同じセッションで、却下・中断の後の最初の 10 回の編集)/ それ以外の編集。率は編集 1,000 回あたり。
  MDE = 2.8 × 人単位 bootstrap(2,000・seed 0)の差の標準誤差(有意水準 5%・検出力 80%)。本格的な比べはしない。
  精度: SATD の行 20 件(seed 0)を書き出して読む。
データ: data/swe-chat/conversations.parquet、data/derived/tool_calls.parquet
出力: data/derived/storyB_t2_satd.parquet(編集 1 回 1 行)・audit_samples/storyB_t2_satd20.tsv
再現: docker compose run --rm -T app python analyses/storyB_t2_satd/satd.py
"""
import json
import re

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
c = con.sql("""select session_id, user_id, repo_id, tool_call_id, tool_name, timestamp, file_path, tool_input_json
               from 'data/swe-chat/conversations.parquet'
               where tool_name in ('Edit','Write','MultiEdit') and tool_input_json is not null""").df()
c = c.drop_duplicates(["session_id", "tool_call_id"])
t = con.sql("""select session_id, tool_call_id, any_value(outcome) outcome, any_value(is_entireio) is_entireio, any_value(user_inferred) user_inferred
               from 'data/derived/tool_calls.parquet' group by 1, 2""").df()
n0 = len(c)
c = c.merge(t, on=["session_id", "tool_call_id"], how="left")
assert len(c) == n0
c = c[~c.is_entireio.fillna(False).astype(bool)]
NONCODE = re.compile(r"\.(md|mdx|txt|rst|json|lock|csv|tsv|log|svg|html?|xml|ya?ml|toml|ini|cfg|env)$", re.I)
CMT = re.compile(r"(#|//|/\*|^\s*\*|--|<!--|;)\s*.*?\b(TODO|FIXME|HACK|XXX)\b")


def added(js):
    try:
        j = json.loads(js)
    except Exception:
        return None
    if "content" in j:
        return str(j.get("content") or "").splitlines()
    eds = j.get("edits") if isinstance(j.get("edits"), list) else [j]
    out = []
    for e in eds:
        old = set(str(e.get("old_string") or "").splitlines())
        out += [ln for ln in str(e.get("new_string") or "").splitlines() if ln not in old]
    return out


c["path"] = c.file_path.fillna(c.tool_input_json.map(lambda s: (json.loads(s) or {}).get("file_path") if s else None))
c = c[c.path.notna() & ~c.path.fillna("").str.contains(NONCODE)]
c["lines"] = c.tool_input_json.map(added)
c = c[c.lines.notna()]
c["n_add"] = c.lines.map(len)
c["satd"] = c.lines.map(lambda L: [ln for ln in L if CMT.search(ln)])
c["n_satd"] = c.satd.map(len)
ok = c[c.outcome == "ok"].copy()
print(f"コードの編集 {len(c)}・ok {len(ok)}(人 {ok.user_id.nunique()})・足された行 {ok.n_add.sum()}")
print(f"SATD の行 {ok.n_satd.sum()}・SATD を含む編集 {(ok.n_satd > 0).sum()}({(ok.n_satd > 0).mean()*1000:.2f}‰)・人 {ok[ok.n_satd > 0].user_id.nunique()}")
kw = pd.Series([m.group(2) for L in ok.satd for ln in L for m in [CMT.search(ln)] if m]).value_counts()
print("語:", kw.to_dict())

# ---- 人が止めた後か
calls = con.sql("""select session_id, tool_call_id, timestamp, outcome from 'data/derived/tool_calls.parquet' where timestamp is not null""").df()
calls = calls.drop_duplicates(["session_id", "tool_call_id"])
stops = calls[calls.outcome.isin(["rejected", "interrupted"])].groupby("session_id").timestamp.apply(lambda s: np.sort(s.values))
ok = ok.sort_values(["session_id", "timestamp"])
ok["after_stop"] = False
for sid, g in ok.groupby("session_id"):
    if sid not in stops.index:
        continue
    ts = g.timestamp.values
    flag = pd.Series(False, index=g.index)
    for s in stops[sid]:
        idx = np.flatnonzero(ts > s)[:10]
        flag.iloc[idx] = True
    ok.loc[g.index, "after_stop"] = flag.values
ok["has"] = ok.n_satd > 0
a, b = ok[ok.after_stop], ok[~ok.after_stop]
print(f"\n止めた後の 10 回 {len(a)}(人 {a.user_id.nunique()}): {a.has.mean()*1000:.2f}‰ / それ以外 {len(b)}: {b.has.mean()*1000:.2f}‰")
rng = np.random.default_rng(0)
pu = ok.groupby(["user_id", "after_stop"]).has.agg(["sum", "size"]).unstack(fill_value=0)
us = pu.index.values
arr = pu.to_numpy()  # 列: sum(False, True), size(False, True)
v = []
for _ in range(2000):
    s = arr[rng.integers(0, len(us), len(us))].sum(0)
    v.append(s[1] / max(s[3], 1) - s[0] / max(s[2], 1))
se = np.std(v)
print(f"差(止めた後 − それ以外) {(a.has.mean() - b.has.mean())*1000:+.2f}‰ [{np.percentile(v, 2.5)*1000:+.2f}, {np.percentile(v, 97.5)*1000:+.2f}]・MDE {2.8*se*1000:.2f}‰"
      f"(基準 {b.has.mean()*1000:.2f}‰ の {2.8*se/max(b.has.mean(), 1e-9)*100:.0f}%)")
ok.drop(columns=["tool_input_json", "lines"]).assign(satd=ok.satd.map(lambda L: " ⏎ ".join(L)[:500])).to_parquet(f"{OUT}/storyB_t2_satd.parquet", index=False)
s = ok[ok.has].sample(20, random_state=0)
s.assign(行=s.satd.map(lambda L: " ⏎ ".join(x.strip()[:200] for x in L[:3])), 判定="")[["session_id", "user_id", "path", "行", "判定"]].to_csv(
    f"{OUT}/audit_samples/storyB_t2_satd20.tsv", sep="\t", index=False)
print(f"{OUT}/audit_samples/storyB_t2_satd20.tsv")

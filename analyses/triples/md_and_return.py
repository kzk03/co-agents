"""S2 の続き(2026-12-14): 却下された要素が戻ってくるのは、md に書かれていないからか。戻ったとき人は通したか、また止めたか。

なぜ
  主張 190「却下で消えた要素は、平均すると止める前と同じ割合で戻ってくる」に対し、ユーザーの指摘:
  「そのあと md に記載されてたん? bun 使ってとか。そうでないなら書いてないから同じ割合で出てきてもおかしくない。
   md に明確に書いていれば防げた可能性があると言うことでは?」
  → (1) 却下の判断が md に書かれていたか(止めの時点・後のセッションの時点・セッション中の md への書き込み)を数える。
    (2) 戻ってきた要素の呼び出しが、通ったか・また止められたかを数える(また止められた = 同じ直しをもう一度させた)。

定義
  対象: triples_after.parquet の止め(S2、要素の差あり・重複除く)。
  要素の名前: P:pnpm → pnpm、S:git checkout → checkout、F:git --force → --force、I:<識別子>、D:<ファイル名>。3 文字以上。
  md に書かれている: その時点の定義ファイル(session_defs の commit と def_files を data/repos から git show)の本文に、
    消えた要素か足された要素の名前が語として出る。
      止めの時点 = 止めのあったセッションの開始時の md
      後のセッションの時点 = 同じ人×リポジトリの、止めより後に始まったセッションのうち最後のものの開始時の md
    セッション中の書き込み = md_writes(ログの中の md への書き込み)のうち、同じ人×リポジトリで止めより後のもの
  戻ってきた呼び出し: 同じセッションの残り(通った案より後)と後のセッションで、消えた要素を含むエージェントの呼び出し。
    「また止められた」= veto_labels にある(拒否)。
  ※ 名前が語として md に出るだけで「規則として書かれた」とは限らない(bun が依存の一覧に出るだけ等)。上限の見積もり。

出力
  data/derived/triples_md_return.parquet
  data/derived/audit_samples/triples_md_return.tsv(md に名前が出た止めを読む用)

再現手順
  docker compose run --rm -T app python analyses/triples/md_and_return.py   (約 10 分、S2 の後)
"""
import json
import re
import subprocess
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
from elements import cmd_elements, edit_elements  # noqa: E402

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

a = pd.read_parquet(f"{OUT}/triples_after.parquet").drop_duplicates(["session_id", "tool_call_id"])
el = pd.read_parquet(f"{OUT}/triples_elements.parquet").drop_duplicates(["session_id", "tool_call_id"])
a = a.merge(el[["session_id", "tool_call_id", "added", "ts"]], on=["session_id", "tool_call_id"], how="left",
            validate="one_to_one")
a["ts"] = pd.to_datetime(a.ts)
print(f"止め {len(a)}・人 {a.user_id.nunique()}")


def name(x):
    parts = x.split(":", 1)[-1].split()
    if not parts:
        return None
    v = parts[-1].strip()
    return v if len(v.strip("-")) >= 3 else None


a["names_rm"] = a.removed.map(lambda L: sorted({n for n in map(name, L) if n}))
a["names_add"] = a.added.map(lambda L: sorted({n for n in map(name, L) if n}))

# ---- md の本文
sd = pd.read_parquet(f"{OUT}/session_defs.parquet")
st = pd.read_csv("data/repos/_status.csv").set_index("repo_id").path.to_dict()
cache = {}


def def_text(repo, commit, files):
    key = (repo, commit)
    if key not in cache:
        path, out = st.get(repo), []
        for f in re.split(r"[,;|\n]\s*", files if isinstance(files, str) else ""):
            if f and path and commit:
                r = subprocess.run(["git", "-C", path, "show", f"{commit}:{f}"], capture_output=True, text=True,
                                   errors="replace")
                out.append(r.stdout)
        cache[key] = "\n".join(out)
    return cache[key]


SD = sd.set_index("session_id")
calls = con.sql("""select session_id, user_id, repo_id, min(timestamp) as start
                   from 'data/derived/tool_calls_cond.parquet' where timestamp is not null group by all""").df()
calls["start"] = pd.to_datetime(calls.start, utc=True).dt.tz_localize(None)
calls = calls.drop_duplicates("session_id")


def md_of(sid):
    if sid not in SD.index:
        return None
    r = SD.loc[sid]
    if isinstance(r, pd.DataFrame):
        r = r.iloc[0]
    if not r.n_def or pd.isna(r.n_def):
        return ""
    return def_text(r.repo_id, r.commit, r.def_files)


def mentions(text, names):
    if not text:
        return False
    low = text.lower()
    return any(re.search(r"(?<![\w-])" + re.escape(n.lower()) + r"(?![\w-])", low) for n in names)


mw = pd.read_parquet(f"{OUT}/md_writes.parquet")[["session_id", "t", "text"]]
mw = mw.merge(calls[["session_id", "user_id", "repo_id", "start"]], on="session_id", how="left")

rows = []
for r in a.itertuples():
    names = r.names_rm + r.names_add
    md0 = md_of(r.session_id)
    u = calls[(calls.user_id == r.user_id) & (calls.repo_id == r.repo_id) & (calls.start > r.ts)
              & (calls.session_id != r.session_id)].sort_values("start")
    md1 = md_of(u.session_id.iloc[-1]) if len(u) else None
    w = mw[(mw.user_id == r.user_id) & (mw.repo_id == r.repo_id) & (mw.start >= r.ts - pd.Timedelta(days=1))]
    rows.append({"md_at_stop": None if md0 is None else mentions(md0, names),
                 "md_later": None if md1 is None else mentions(md1, names),
                 "md_later_new": (None if md1 is None or md0 is None else (mentions(md1, names) and not mentions(md0, names))),
                 "md_write_after": bool(any(mentions(x, names) for x in w.text.fillna(""))),
                 "md_exists_stop": None if md0 is None else bool(md0)})
a = pd.concat([a.reset_index(drop=True), pd.DataFrame(rows)], axis=1)

# ---- 戻ってきた呼び出しは通ったか・また止められたか
units = set(zip(a.user_id, a.repo_id))
c = con.sql("""select session_id, user_id, repo_id, timestamp as ts, tool_name, tool_call_id, command
               from 'data/derived/tool_calls_cond.parquet' where not is_entireio and timestamp is not null""").df()
c["ts"] = pd.to_datetime(c.ts, utc=True).dt.tz_localize(None)
c = c[pd.Series(list(zip(c.user_id, c.repo_id)), index=c.index).isin(units)].copy()
n0 = len(c)
sids = tuple(c.session_id.unique())
ed = con.sql(f"""select session_id, tool_call_id, tool_input_json from 'data/swe-chat/conversations.parquet'
                 where turn_type='tool_use' and tool_name in ('Edit','Write','MultiEdit') and session_id in {sids}
                   and tool_input_json is not null""").df().drop_duplicates(["session_id", "tool_call_id"])
c = c.merge(ed, on=["session_id", "tool_call_id"], how="left")
assert len(c) == n0


def els_of(r):
    if r.tool_name == "Bash":
        return frozenset(cmd_elements(r.command))
    if isinstance(r.tool_input_json, str):
        try:
            j = json.loads(r.tool_input_json)
        except Exception:
            return frozenset()
        new = j.get("content") or (j["edits"][0].get("new_string") if isinstance(j.get("edits"), list) and j["edits"] else j.get("new_string"))
        return frozenset(edit_elements(j.get("file_path", ""), new or ""))
    return frozenset()


c["els"] = [els_of(r) for r in c.itertuples()]
rej = con.sql("select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'").df()
c["rejected"] = pd.Series(list(zip(c.session_id, c.tool_call_id)), index=c.index).isin(set(zip(rej.session_id, rej.tool_call_id)))
BYU = {k: g for k, g in c.groupby(["user_id", "repo_id"])}

ret = []
for r in a.itertuples():
    S = set(r.removed)
    g = BYU.get((r.user_id, r.repo_id))
    if g is None or not S:
        ret.append((0, 0, 0, 0))
        continue
    after = g[g.ts > r.ts]
    hit = after[after.els.map(lambda x: bool(S & x))]
    same, later = hit[hit.session_id == r.session_id], hit[hit.session_id != r.session_id]
    ret.append((len(same), int(same.rejected.sum()), len(later), int(later.rejected.sum())))
a[["ret_same", "ret_same_rej", "ret_later", "ret_later_rej"]] = pd.DataFrame(ret, index=a.index)
a.drop(columns=["removed", "added", "kept", "used_before_removed", "used_before_kept"], errors="ignore").to_parquet(
    f"{OUT}/triples_md_return.parquet", index=False)

# ---- まとめ
print("\n== 却下の判断(消えた要素か代わりの要素の名前)が md に出るか ==")
for col, lab in [("md_exists_stop", "止めの時点で md がある"), ("md_at_stop", "止めの時点の md に名前が出る"),
                 ("md_later", "後のセッションの md に名前が出る"), ("md_later_new", "後で新しく名前が出た(止めの時点には無い)"),
                 ("md_write_after", "止めの後のログで md に名前を書き込んだ")]:
    x = a[col].dropna().astype(bool)
    print(f"  {lab}: {x.sum()}/{len(x)}({x.mean():.1%})")
print("\n== 戻ってきた呼び出しは通ったか・また止められたか(呼び出しの数)==")
for k, lab in [("same", "同じセッションの残り"), ("later", "後のセッション")]:
    n, rj = a[f"ret_{k}"].sum(), a[f"ret_{k}_rej"].sum()
    s = (a[f"ret_{k}"] > 0)
    print(f"  {lab}: 戻った呼び出し {n}・うちまた止められた {rj}({rj/max(n,1):.1%})・戻った止め {s.sum()}/{len(a)}・"
          f"また止められたことがある止め {(a[f'ret_{k}_rej']>0).sum()}")
print("\n== md に名前が出たかで、戻り方は違うか(後のセッションがある止め)==")
z = a[a.n_later > 0].copy()
z["md_any"] = z.md_later.fillna(False).astype(bool) | z.md_write_after
print(z.groupby("md_any").agg(止め=("ret_later", "size"), 戻った止めの割合=("ret_later", lambda s: (s > 0).mean()),
                               また止められた止め=("ret_later_rej", lambda s: (s > 0).mean())).round(3).to_string())
q = a[(a.md_later_new == True) | a.md_write_after]  # noqa: E712
q.assign(名前=q.names_rm.map(lambda L: " | ".join(L[:4])) + " → " + q.names_add.map(lambda L: " | ".join(L[:4])),
         理由文=q.norm_reason.str[:150])[["session_id", "kind", "理由文", "名前", "md_later_new", "md_write_after",
                                       "ret_later", "ret_later_rej"]].to_csv(
    f"{OUT}/audit_samples/triples_md_return.tsv", sep="\t", index=False)
print(f"\n{OUT}/triples_md_return.parquet・読む用 {len(q)} 件")

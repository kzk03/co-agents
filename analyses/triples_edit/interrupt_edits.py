"""中断の直しを編集に広げる(2026-12-14 夜、B の続き)。

なぜ
  却下の対は編集 190・コマンド 485 しかなく、取れる判断の数が少ない(主張 195 で 184)。却下のほかの「前のやり方が違った」印が中断
  ([Request interrupted)。A の interrupt_corrections.py は Bash だけを対にしていた。編集(Edit・Write・MultiEdit)の中断を同じ形で
  対にし、言葉と差の突き合わせ(edit_anchor.py の段 1・2)で取れる判断を足す。

定義(interrupt_corrections.py の形をそのまま編集に置き換えた)
  中断 = user_prompt の内容が "[Request interrupted" で始まる。
  旧の案 = 同じセッションで中断より前の最後の編集の呼び出し(5 分以内)。
  言葉 = 中断より後の最初の人の発話(< # / ``` [Request interrupted Caveat で始まるもの・teammate-message・1,000 字超を除く)。
  新しい案 = その発話より後の最初の編集の呼び出し。次の中断が新しい案より前にあれば落とす。
  却下(veto_labels)の呼び出しは triples 側にあるので旧・新どちらからも落とす。
  要素 = analyses/triples/elements.py の edit_elements(ファイル名 D:・識別子 I:)。Edit は new_string、Write は content、
         MultiEdit は edits の new_string をつないだもの。旧 R = 旧にだけある要素、新 A = 新にだけある要素。
  同じ目的 = 旧と新のファイルが同じ(コマンドの「条件あり」に当たる)。主な数はこれ。ファイルが違うものは併記。
  突き合わせ = edit_anchor.match の段 1・2(主な定義)。偶然の水準 = 発話を別の人の対の発話と入れ替える(100 回)。
  区間は人を単位の bootstrap 2,000 回・seed 0。

確かめ(Claude が読む)
  当たった 20 件(本物の直しで、当たった要素が人の指した対象か)、当たらなかった 20 件(同じファイル・差ありで当たらない)。

出力
  data/derived/interrupt_edits.parquet
  data/derived/audit_samples/interrupt_edits_{hit,miss}.tsv

再現手順
  docker compose run --rm -T app python analyses/triples_edit/interrupt_edits.py   (数分)
"""
import json
import os
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
sys.path.insert(0, "analyses/triples_edit")
from edit_anchor import match  # noqa: E402
from elements import edit_elements  # noqa: E402

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
c = con.sql("""select session_id, user_id, repo_id, timestamp as ts, tool_call_id, tool_name
               from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and timestamp is not null and tool_name in ('Edit','Write','MultiEdit')""").df()
n_c = len(c)
ti = con.sql("""select session_id, tool_call_id, any_value(tool_input_json) as tool_input_json
                from 'data/swe-chat/conversations.parquet'
                where turn_type='tool_use' and tool_name in ('Edit','Write','MultiEdit') and tool_input_json is not null
                group by session_id, tool_call_id""").df()
c = c.merge(ti, on=["session_id", "tool_call_id"], how="left", validate="many_to_one")
assert len(c) == n_c
c["ts"] = pd.to_datetime(c.ts, utc=True).dt.tz_localize(None)
c = c.dropna(subset=["tool_input_json"])


def parse(s):
    try:
        j = json.loads(s)
    except Exception:
        return None, None
    if isinstance(j.get("edits"), list):
        new = "\n".join(str(e.get("new_string", "")) for e in j["edits"] if isinstance(e, dict))
    else:
        new = j.get("content") if j.get("content") is not None else j.get("new_string")
    return j.get("file_path"), new


P = [parse(s) for s in c.tool_input_json]
c["path"] = [p for p, _ in P]
c["new"] = [n for _, n in P]
c = c.dropna(subset=["path"]).drop(columns="tool_input_json")
c = c.sort_values("session_id").drop_duplicates(["user_id", "ts", "path", "new"]).sort_values("ts")
rej = con.sql("select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'").df()
c = c[~pd.Series(list(zip(c.session_id, c.tool_call_id)), index=c.index).isin(set(zip(rej.session_id, rej.tool_call_id)))]
print(f"編集の呼び出し {len(c)}(拒否を除く)")

p = con.sql("""select session_id, timestamp as ts, content from 'data/swe-chat/conversations.parquet'
               where turn_type='user_prompt' and timestamp is not null and content is not null""").df()
p["ts"] = pd.to_datetime(p.ts, utc=True).dt.tz_localize(None)
p = p[p.session_id.isin(set(c.session_id))].drop_duplicates(["session_id", "ts", "content"]).sort_values("ts")
it = p[p.content.str.startswith("[Request interrupted")].copy()
bad = re.compile(r"^\s*(<|#|/|```|\[Request interrupted|Caveat)")
hp = p[~p.content.str.match(bad) & ~p.content.str.contains("teammate-message", regex=False) & (p.content.str.len() <= 1000)]
print(f"中断 {len(it)}(セッション {it.session_id.nunique()})")

d = pd.merge_asof(it.rename(columns={"ts": "ts_int"}).drop(columns="content"), c.rename(columns={"ts": "ts_old"}),
                  left_on="ts_int", right_on="ts_old", by="session_id", direction="backward", tolerance=pd.Timedelta("5min"))
d = d.dropna(subset=["path"])
d = pd.merge_asof(d.sort_values("ts_int"), hp.rename(columns={"ts": "ts_say"}), left_on="ts_int", right_on="ts_say",
                  by="session_id", direction="forward")
d = d.dropna(subset=["content"])
cn = c.rename(columns={"ts": "ts_new", "path": "path_new", "new": "new_new", "tool_call_id": "tcid_new", "tool_name": "tool_new"})
d = pd.merge_asof(d.sort_values("ts_say"), cn[["session_id", "ts_new", "path_new", "new_new", "tcid_new", "tool_new"]],
                  left_on="ts_say", right_on="ts_new", by="session_id", direction="forward", allow_exact_matches=False)
d = d.dropna(subset=["path_new"])
nxt = pd.merge_asof(d[["session_id", "ts_int"]].reset_index().sort_values("ts_int"),
                    it[["session_id", "ts"]].rename(columns={"ts": "ts_int2"}), left_on="ts_int", right_on="ts_int2",
                    by="session_id", direction="forward", allow_exact_matches=False).set_index("index")
d = d[~(nxt.ts_int2.reindex(d.index) < d.ts_new)]
d = d.drop_duplicates(["session_id", "tool_call_id"])
# 旧の案は中断の前、言葉は中断の後、新しい案は言葉の後(時刻の順を確かめる)
assert (d.ts_old <= d.ts_int).all() and (d.ts_int <= d.ts_say).all() and (d.ts_say < d.ts_new).all()
print(f"旧の案・言葉・新しい案がそろう {len(d)}")

rows = []
for r in d.itertuples():
    a, b = edit_elements(r.path, r.new), edit_elements(r.path_new, r.new_new)
    R, A = sorted(a - b), sorted(b - a)
    h = match(r.content, R, A)
    rows.append({"session_id": r.session_id, "tool_call_id": r.tcid_new, "old_call": r.tool_call_id, "user_id": r.user_id,
                 "repo_id": r.repo_id, "ts": r.ts_int, "same_file": r.path == r.path_new, "path": r.path, "path_new": r.path_new,
                 "removed": R, "added": A, "reason": r.content, "stage12": min([k for k in h if k <= 2], default=0),
                 "anchor12": [s + v for k in sorted(h) if k <= 2 for s, v in h[k]],
                 "gap_min": (r.ts_new - r.ts_int).total_seconds() / 60})
x = pd.DataFrame(rows)
x["has_diff"] = x.removed.map(len) + x.added.map(len) > 0
x["hit"] = x.stage12 > 0
x.to_parquet(f"{OUT}/interrupt_edits.parquet", index=False)

rng = np.random.default_rng(0)


def ci(df, col, B=2000):
    us = df.user_id.unique()
    G = {u: df.loc[df.user_id == u, col].values.astype(float) for u in us}
    v = [np.concatenate([G[u] for u in rng.choice(us, len(us))]).mean() for _ in range(B)]
    return f"{df[col].mean()*100:.1f}% [{np.percentile(v, 2.5)*100:.1f}, {np.percentile(v, 97.5)*100:.1f}]"


for lab, z in [("同じファイル", x[x.same_file]), ("別のファイル", x[~x.same_file])]:
    zd = z[z.has_diff]
    print(f"\n== {lab}: {len(z)}・差あり {len(zd)}(人 {zd.user_id.nunique()})==")
    print(f"  突き合う {zd.hit.sum()}({ci(zd, 'hit')})・人 {zd[zd.hit].user_id.nunique()}")

# 偽の対照(同じファイル・差あり)
z = x[x.same_file & x.has_diff].reset_index(drop=True)
users, reasons = z.user_id.values, z.reason.values
fake = []
for k in range(100):
    r2 = np.random.default_rng(k)
    perm = r2.permutation(len(z))
    for i in range(len(z)):
        t = 0
        while users[perm[i]] == users[i] and t < 50:
            j = r2.integers(len(z))
            if users[perm[j]] != users[i] and users[perm[i]] != users[j]:
                perm[i], perm[j] = perm[j], perm[i]
            t += 1
    fake.append(np.mean([any(kk <= 2 for kk in match(reasons[perm[i]], z.removed[i], z.added[i])) for i in range(len(z))]))
print(f"\n偽の対照(同じファイル・差あり、発話を別の人の対と入れ替え 100 回): 平均 {np.mean(fake)*100:.1f}%"
      f"(範囲 {np.min(fake)*100:.1f}〜{np.max(fake)*100:.1f})・本物 {z.hit.mean()*100:.1f}%")
ac = z[z.hit].anchor12.map(lambda L: "両方" if {a[0] for a in L} == {"旧", "新"} else ("旧だけ" if L[0][0] == "旧" else "新だけ"))
print("  当たった対の側:", ac.value_counts().to_dict())

short = lambda L: " ".join(list(L)[:8])[:200]  # noqa: E731
for nm, w in [("hit", z[z.hit]), ("miss", z[~z.hit])]:
    w = w.sample(min(20, len(w)), random_state=0)
    pd.DataFrame({"session_id": w.session_id, "発話": w.reason.map(lambda s: " ".join(s.split())[:300]),
                  "当たった要素": w.anchor12.map(lambda L: " ".join(L)[:150]), "ファイル": w.path.map(os.path.basename),
                  "旧": w.removed.map(short), "新": w.added.map(short), "間(分)": w.gap_min.round(1), "判定": ""}).to_csv(
        f"{OUT}/audit_samples/interrupt_edits_{nm}.tsv", sep="\t", index=False)
print(f"\n{OUT}/interrupt_edits.parquet・audit_samples/interrupt_edits_{{hit,miss}}.tsv")

"""C8: 「直させた」場面で、止めた呼び出しと後で実行した呼び出しの間で何が変わったかを、機械的に分類する。
さらに、commit・push を止めた場面が、最終的にどのコミットになったかを、チェックポイント経由で時刻から結べるかを数える。

変化の分類(Bash、上から順に当てはめ、当たったものすべてに印):
  program   : 使うプログラムが変わった(npm → bun など)
  subcmd    : 同じプログラムでサブコマンドが変わった
  flags     : オプションが増えた・減った(--force, --no-verify, -u など)
  targets   : 対象(ファイル、ブランチ、パス)が変わった(git add のファイル指定など)
  message   : 引用符の中(コミットメッセージ、PR の本文など)だけが変わった
  steps     : 前後の手順(&& でつないだ区切り)が増えた・減った
  work_before: 実行の前に、編集・テストなどの作業を挟んだ(作業を挟んでそのまま実行)
ファイル編集: 同じファイルへの次の編集の書き換え後の文字列が、どれだけ変わったか(文字の一致率)
出力: data/derived/change_diff.parquet、change_diff_summary.csv、commit_link.csv
実行: docker compose run --rm -T app python analyses/code/change_diff.py
"""
import difflib
import json
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from actions import SPLIT, skeleton  # noqa: E402

C = "'data/swe-chat/conversations.parquet'"
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 == "直させた")].copy()
print("直させた場面:", len(v), v.result_k3.value_counts().to_dict())


def segs(cmd):
    out = []
    for s in SPLIT.split(skeleton(cmd if isinstance(cmd, str) else "")):
        t = s.split()
        while t and (re.match(r"^\w+=", t[0]) or t[0] in ("sudo", "cd", "env", "time")):
            if t[0] == "cd":
                t = []
                break
            t = t[1:]
        if t:
            out.append(t)
    return out


def classify(a, b):
    """止めたコマンド a と、後で実行したコマンド b の違い"""
    tags = set()
    sa, sb = segs(a), segs(b)
    if len(sa) != len(sb):
        tags.add("steps")
    for x, y in zip(sa, sb):
        if x[0] != y[0]:
            tags.add("program")
            continue
        wx = [w for w in x[1:] if not w.startswith("-")]
        wy = [w for w in y[1:] if not w.startswith("-")]
        if wx[:1] != wy[:1]:
            tags.add("subcmd")
        if sorted(w for w in x if w.startswith("-")) != sorted(w for w in y if w.startswith("-")):
            tags.add("flags")
        if wx[1:] != wy[1:]:
            tags.add("targets")
    if not tags and " ".join(str(a).split()) != " ".join(str(b).split()):
        tags.add("message")
    return tags


rows = []
bash = v[v.tool_name == "Bash"]
for r in bash.itertuples():
    if r.result_k3 == "作業を挟んでそのまま実行":
        tags = {"work_before"}
    else:
        tags = classify(r.command, r.follow_cmd_k3)
    rows.append(dict(tool_call_id=r.tool_call_id, act=r.act, tags=sorted(tags)))
bt = pd.DataFrame(rows)
TAGS = ["program", "subcmd", "flags", "targets", "message", "steps", "work_before"]
for t in TAGS:
    bt[t] = bt.tags.map(lambda s: t in s)
print(f"\n== Bash の直させた場面 {len(bt)} 件で、何が変わったか(%、重なりあり)")
print((bt[TAGS].mean() * 100).round(1).to_dict())
heavy = bt[bt.act.isin(["git_commit", "git_push", "gh_pr_create", "pkg_install", "delete"])]
print("重い行為だけ:", (heavy[TAGS].mean() * 100).round(1).to_dict(), "n =", len(heavy))
print("行為ごと(件数の多いもの):")
print((bt.groupby("act")[TAGS].mean() * 100).round(0).assign(n=bt.groupby("act").size()).sort_values(
    "n", ascending=False).head(8).to_string())

# よくある変化の具体例(フラグの増減、プログラムの入れ替え)
flag_changes = []
prog_changes = []
for r in bash.merge(bt, on="tool_call_id").itertuples():
    sa, sb = segs(r.command), segs(r.follow_cmd_k3)
    for x, y in zip(sa, sb):
        if x[0] != y[0]:
            prog_changes.append(f"{x[0]} → {y[0]}")
        else:
            fx, fy = {w for w in x if w.startswith("-")}, {w for w in y if w.startswith("-")}
            for f in fx - fy:
                flag_changes.append(f"{x[0]} {f} を外した")
            for f in fy - fx:
                flag_changes.append(f"{x[0]} {f} を足した")
print("\nフラグの変化 上位:", pd.Series(flag_changes).value_counts().head(12).to_dict())
print("プログラムの入れ替え 上位:", pd.Series(prog_changes).value_counts().head(10).to_dict())

# ---- ファイル編集: 次の同じファイルへの編集の、書き換え後の文字列の一致率 ----
fe = v[v.act == "file_edit"]
con = duckdb.connect()
con.register("fe", fe[["session_id", "t", "lag_k3", "file_path"]].assign(t2=lambda x: x.t + x.lag_k3))
ed = con.sql(f"""select fe.session_id, fe.t, a.tool_input_json ja, b.tool_input_json jb
  from fe join {C} a on a.session_id = fe.session_id and a.turn_number = fe.t and a.turn_type = 'tool_use'
  left join {C} b on b.session_id = fe.session_id and b.turn_number = fe.t2 and b.turn_type = 'tool_use'""").df()


def new_text(j):
    try:
        d = json.loads(j)
        return str(d.get("new_string", d.get("content", "")))
    except Exception:
        return None


ratios = []
for ja, jb in zip(ed.ja, ed.jb):
    a, b = new_text(ja), new_text(jb)
    if a is None or b is None:
        continue
    ratios.append(difflib.SequenceMatcher(None, a[:4000], b[:4000]).ratio())
ratios = pd.Series(ratios)
print(f"\n== ファイル編集の直させた場面 {len(fe)} 件(比べられた {len(ratios)} 件): 書き換え後の文字列の一致率")
print("  中央値", round(ratios.median(), 2), " ほぼ同じ(0.9 以上)", round((ratios >= 0.9).mean() * 100, 1), "%",
      " 大きく違う(0.5 未満)", round((ratios < 0.5).mean() * 100, 1), "%")

# ---- commit・push を止めた場面と、コミットの結び付き ----
allv = pd.read_parquet("data/derived/veto_labels.parquet")
cv = allv[~allv.is_entireio.fillna(False) & allv.act.isin(["git_commit", "git_push"])][
    ["session_id", "ts", "act", "label_k3"]]
cps = con.sql("""select s.session_id, unnest(cast(json(s.checkpoint_ids) as varchar[])) checkpoint_pk
                 from 'data/swe-chat/sessions.parquet' s""").df()
cm = con.sql("""select checkpoint_pk, commit_sha, min(commit_date) commit_date, any_value(commit_message) msg,
                       any_value(files_changed) files, any_value(patch is not null) has_patch
                from 'data/swe-chat/commits.parquet' group by 1, 2""").df()
link = cv.merge(cps, on="session_id", how="left").merge(cm, on="checkpoint_pk", how="left")
link["after"] = (link.commit_date >= link.ts) & (link.commit_date <= link.ts + pd.Timedelta(hours=6))
first = link[link.after].sort_values("commit_date").groupby(["session_id", "ts"]).head(1)
cv = cv.merge(first[["session_id", "ts", "commit_sha", "commit_date", "has_patch"]], on=["session_id", "ts"], how="left")
cv["linked"] = cv.commit_sha.notna()
summ = cv.groupby(["act", "label_k3"]).agg(n=("linked", "size"), 結べた割合=("linked", "mean"),
                                          差分あり=("has_patch", lambda s: s.fillna(False).astype(bool).mean()))
summ.to_csv("data/derived/commit_link.csv")
print("\n== commit・push を止めた場面のうち、6 時間以内の同じセッションのコミットに結べた割合")
print(summ.round(2).to_string())
print("全体:", round(cv.linked.mean() * 100, 1), "%(差分の本文つき", round(cv.has_patch.fillna(False).astype(bool).mean() * 100, 1), "%)")
bt.drop(columns="tags").to_parquet("data/derived/change_diff.parquet", index=False)

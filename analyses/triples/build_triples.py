"""P0(docs/plan/2026-12-13_triples/plan.md): 止めの「却下案・通った案・理由」の組を 1 つの表にまとめる。

なぜ
  方向(docs/research/direction_triples.md)は、止めの場面を「却下案・通った案・理由文」の組として使う。
  編集の組(主張 171、analyses/decision/rejected_vs_accepted.py)とコマンドの組(analyses/code/change_diff.py)が
  別々にあり、列も軸も違う。P1〜P4 が同じ表を使えるようにする。既存スクリプトは直さず、出力を読むか同じ定義で作り直す。

定義
  対象  : 拒否(確認画面で No、veto_labels)。中断は実行を止めていないので却下案にならず、ここには入れない。
          entireio/cli を除く。label_k3 が付いているもの。
  却下案: 編集(act = file_edit)は conversations の tool_use の tool_input_json(file_path/old/new)。
          コマンドは veto_labels.command。
  通った案: 編集は同じセッションで後に通った編集のうち、同じファイルへの最初のもの(無ければ最初の編集)。
          軸は主張 171 の出力(rejected_vs_accepted_items.csv)をそのまま付ける。
          コマンドは label_k3 = 直させた の follow_cmd_k3。軸は change_diff.parquet の 7 軸。
  理由文: veto_labels.reason_text。貼り付けの印(said_rules_all.py と同じ PASTE)は理由文なし扱い。
  規則の形: said_rules_all.py と同じ RULE の正規表現。
  重複  : 同じセッションで、同じ理由文(空白を詰めたもの)の止めが 60 秒以内に前にある。

出力
  data/derived/triples.parquet
  data/derived/audit_samples/triples.tsv (読む用 20 件)

再現手順
  docker compose run --rm -T app python analyses/triples/build_triples.py   (約 3 分)
"""
import json
import os
import re

import duckdb
import pandas as pd

OUT = "data/derived"
os.makedirs(f"{OUT}/audit_samples", exist_ok=True)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
PASTE = re.compile(r"teammate-message|tool exec_command result|^\s*(?:#|```|/\w+\b)", re.M)
RULE = re.compile(r"(?i)\b(?:don'?t|do not|never|always|should|must|instead of|rather than)\b"
                  r"|使わ|使って|してから|ではなく|必ず|いつも|やめ")

v = con.sql("""select session_id, user_id, repo_id, ts, tool_name, tool_call_id, act, command, file_path,
                      label_k3, follow_cmd_k3, reason_text, perm_mode
               from 'data/derived/veto_labels.parquet'
               where not coalesce(is_entireio, false) and label_k3 is not null""").df()
v["ts"] = pd.to_datetime(v.ts, utc=True).dt.tz_localize(None)
n0 = len(v)
print(f"拒否(label_k3 あり・entireio 除く) {n0:,} 件・人 {v.user_id.nunique()}")

# user_id を補ったか(sessions に元の user_id が無い)
s = con.sql("select session_id, user_id as uid0 from 'data/swe-chat/sessions.parquet'").df()
assert s.session_id.is_unique
v = v.merge(s, on="session_id", how="left")
assert len(v) == n0
v["補ったuser"] = v.uid0.isna() | (v.uid0 == "")

# ---- 編集: 却下案と通った案
sids = tuple(v[v.act == "file_edit"].session_id.unique())
tu = con.sql(f"""select session_id, tool_call_id, tool_name, tool_input_json, timestamp as ts
                 from 'data/swe-chat/conversations.parquet'
                 where turn_type = 'tool_use' and session_id in {sids}
                   and tool_input_json is not null and timestamp is not null
                   and tool_name in ('Edit','Write','MultiEdit')""").df()
tu["ts"] = pd.to_datetime(tu.ts, utc=True).dt.tz_localize(None)
tu = tu.sort_values("ts").drop_duplicates(["session_id", "tool_call_id"]).reset_index(drop=True)


def parse(x):
    try:
        j = json.loads(x)
    except Exception:
        return ("", "", "")
    fp = str(j.get("file_path", ""))
    if "content" in j:
        return fp, "", str(j.get("content", ""))
    if isinstance(j.get("edits"), list) and j["edits"]:
        e = j["edits"][0]
        return fp, str(e.get("old_string", "")), str(e.get("new_string", ""))
    return fp, str(j.get("old_string", "")), str(j.get("new_string", ""))


tu[["fp", "old", "new"]] = pd.DataFrame([parse(x) for x in tu.tool_input_json], index=tu.index)
stopped = set(zip(v.session_id, v.tool_call_id))
tu["止め"] = pd.Series(list(zip(tu.session_id, tu.tool_call_id)), index=tu.index).isin(stopped)
BY = {k: g for k, g in tu[~tu.止め].groupby("session_id")}
rej = tu[tu.止め].set_index(["session_id", "tool_call_id"])

rows = []
for r in v.itertuples():
    d = {"rej_tool": r.tool_name, "rej_path": None, "rej_old": None, "rej_new": None, "rej_cmd": None,
         "acc_tool": None, "acc_path": None, "acc_old": None, "acc_new": None, "acc_cmd": None}
    if r.act == "file_edit":
        k = (r.session_id, r.tool_call_id)
        if k in rej.index:
            x = rej.loc[k]
            d.update(rej_path=x.fp, rej_old=x.old, rej_new=x.new)
            g = BY.get(r.session_id)
            if g is not None:
                nxt = g[g.ts > r.ts].head(20)
                same = nxt[nxt.fp == x.fp]
                y = same.iloc[0] if len(same) else (nxt.iloc[0] if len(nxt) else None)
                if y is not None:
                    d.update(acc_tool=y.tool_name, acc_path=y.fp, acc_old=y.old, acc_new=y.new)
    else:
        d["rej_cmd"] = r.command
        if r.label_k3 == "直させた" and isinstance(r.follow_cmd_k3, str):
            d["acc_cmd"] = r.follow_cmd_k3
    rows.append(d)
t = pd.concat([v.reset_index(drop=True), pd.DataFrame(rows)], axis=1)
assert len(t) == n0

# 編集の軸(主張 171 の出力)
ax = pd.read_csv(f"{OUT}/rejected_vs_accepted_items.csv")
assert not ax.duplicated(["session_id", "tool_call_id"]).any()
t = t.merge(ax[["session_id", "tool_call_id", "軸"]].rename(columns={"軸": "edit_axis"}),
            on=["session_id", "tool_call_id"], how="left")
assert len(t) == n0
# コマンドの 7 軸(change_diff は tool_call_id だけなので、一意なものだけ付ける)
cd = pd.read_parquet(f"{OUT}/change_diff.parquet")
dup = cd.tool_call_id.duplicated(keep=False)
print(f"change_diff {len(cd)} 行(tool_call_id の重複 {dup.sum()} 行は付けない)")
AX7 = ["program", "subcmd", "flags", "targets", "message", "steps", "work_before"]
cd = cd[~dup][["tool_call_id"] + AX7]
vu = t.tool_call_id.value_counts()
cd = cd[cd.tool_call_id.map(vu).fillna(0) == 1]
t = t.merge(cd, on="tool_call_id", how="left")
assert len(t) == n0
t["cmd_axis_n"] = t[AX7].fillna(False).astype(int).sum(axis=1).where(t.program.notna())

# 理由文・規則の形・重複
rt = t.reason_text.fillna("").astype(str)
t["has_reason"] = (rt.str.strip().str.len() > 0) & ~rt.str.contains(PASTE, regex=True)
t["rule_form"] = t.has_reason & rt.str.contains(RULE, regex=True)
t["norm_reason"] = rt.map(lambda x: " ".join(x.split())[:300])
t = t.sort_values(["session_id", "ts"]).reset_index(drop=True)
prev_ts = t.groupby(["session_id", "norm_reason"]).ts.shift()
t["dup"] = t.has_reason & prev_ts.notna() & ((t.ts - prev_ts).dt.total_seconds() <= 60)

t["kind"] = t.act.where(t.act == "file_edit", "command")
t["has_rej"] = t.rej_new.notna() | t.rej_cmd.notna()
t["has_acc"] = t.acc_new.notna() | t.acc_cmd.notna()
t["triple"] = t.has_rej & t.has_acc & t.has_reason
t.drop(columns=["uid0"]).to_parquet(f"{OUT}/triples.parquet", index=False)

# ---- 再現の確かめ
e = t[(t.act == "file_edit") & t.rej_path.fillna("").ne("")]
print(f"\n編集で却下案あり {len(e)}(主張 171 は 276)・軸つき {e.edit_axis.notna().sum()}")
print(e.edit_axis.value_counts().to_string())
print(f"コマンドで 7 軸つき {t.program.notna().sum()}(change_diff は 723、重複 id は除く)")

print("\n== 組の数 ==")
g = t.groupby("kind").agg(止め=("session_id", "size"), 却下案=("has_rej", "sum"), 通った案=("has_acc", "sum"),
                          理由文=("has_reason", "sum"), 三つそろう=("triple", "sum"), 規則の形=("rule_form", "sum"),
                          重複=("dup", "sum"), 人=("user_id", "nunique"))
print(g.to_string())
tt = t[t.triple & ~t.dup]
print(f"\n三つそろう(重複除く) {len(tt):,}・人 {tt.user_id.nunique()}・補っていない人 {tt[~tt.補ったuser].user_id.nunique()}"
      f"・人×リポジトリ {tt.groupby(['user_id','repo_id']).ngroups}")

a = t[t.triple].sample(20, random_state=0)
cut = lambda x: " ".join(str(x).split())[:160] if isinstance(x, str) else ""  # noqa: E731
pd.DataFrame({"session_id": a.session_id, "kind": a.kind, "label_k3": a.label_k3,
              "理由文": a.reason_text.map(cut),
              "却下案": [cut(c) if isinstance(c, str) else cut(f"{p} :: {n}") for c, p, n in zip(a.rej_cmd, a.rej_path, a.rej_new)],
              "通った案": [cut(c) if isinstance(c, str) else cut(f"{p} :: {n}") for c, p, n in zip(a.acc_cmd, a.acc_path, a.acc_new)],
              "判定(対応が正しいか)": ""}).to_csv(f"{OUT}/audit_samples/triples.tsv", sep="\t", index=False)
print(f"\n{OUT}/triples.parquet・読む用 20 件を書いた")

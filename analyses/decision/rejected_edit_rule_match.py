"""2026-12-12: file_edit の却下案 → 採択案(軸「中身を変えた」)に、理由文の「規則の形」を突き合わせる。

なぜ
  `docs/research/direction_rules_live_in_chat.md` の「次にやること (2)」。
  `rejected_vs_accepted.py`(主張 157 系)は、却下された編集とその後に通った編集を
  やめた/対象を変えた/場所を変えた/中身を変えた/そのまま通した の 5 軸に分けたが、
  理由文は使っていなかった(`rejected_vs_accepted_items.csv` に reason_text は無い)。
  `said_rules_all.py`(主張 177・178)は、理由文から「規則の形」(don't/should/instead of
  などの一般化できる言い回し)を拾ったが、編集の中身(却下案と採択案がどう違うか)とは
  突き合わせていなかった。
  この 2 つを同じ対で結びつけると、「設計の方針は前もって書けないが、後からなら(規則の
  形で)書ける」(3.3 節)を、軸「中身を変えた」の対について 1 件ずつ裏づけられる。

やったこと
  `rejected_vs_accepted.py` と同じ手順で、止められた file_edit 276 件について
  却下案(tool_input_json)と、その後に通った編集を対にして 5 軸に分ける(ロジックを複製。
  既存スクリプトは直さない方針のため)。
  各対の理由文(reason_text)に `said_rules_all.py` と同じ「規則の形」の正規表現を当てる。
  軸ごとに「規則の形」の割合を出し、とくに「中身を変えた」に絞って、
  規則の形の文とそうでない文を並べて読む(audit 用 20 件)。

出力
  data/derived/rejected_edit_rule_match.csv       軸 × 規則の形のクロス集計
  data/derived/audit_samples/rejected_edit_rule_match.tsv  読む用(中身を変えた、20 件)

再現手順
  docker compose run --rm -T app python analyses/decision/rejected_edit_rule_match.py(約 4 分)
"""
import difflib
import json
import os
import re

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
os.makedirs(f"{OUT}/audit_samples", exist_ok=True)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

# said_rules_all.py と同じ「規則の形」の印(主張 177・178)
PASTE = re.compile(r"teammate-message|tool exec_command result|^\s*(?:#|```|/\w+\b)", re.M)
RULE = re.compile(r"(?i)\b(?:don'?t|do not|never|always|should|must|instead of|rather than)\b"
                  r"|使わ|使って|してから|ではなく|必ず|いつも|やめ")

v = con.sql("""select session_id, user_id, tool_call_id, ts, label_k3, reason_text
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null and act = 'file_edit'""").df()
v["ts"] = pd.to_datetime(v.ts, utc=True).dt.tz_localize(None)
sids = tuple(v.session_id.unique())
tu = con.sql(f"""select session_id, tool_call_id, tool_name, tool_input_json, timestamp as ts
                 from 'data/swe-chat/conversations.parquet'
                 where turn_type = 'tool_use' and session_id in {sids}
                   and tool_input_json is not null and timestamp is not null
                   and tool_name in ('Edit','Write','MultiEdit')""").df()
tu["ts"] = pd.to_datetime(tu.ts, utc=True).dt.tz_localize(None)
tu = tu.sort_values("ts").reset_index(drop=True)
stopped = set(zip(v.session_id, v.tool_call_id))
tu["止め"] = pd.Series(list(zip(tu.session_id, tu.tool_call_id)), index=tu.index).isin(stopped)


def parse(s):
    try:
        j = json.loads(s)
    except Exception:
        return None
    fp = str(j.get("file_path", ""))
    if "content" in j:
        return fp, "", str(j.get("content", ""))
    if "edits" in j and isinstance(j["edits"], list) and j["edits"]:
        e = j["edits"][0]
        return fp, str(e.get("old_string", "")), str(e.get("new_string", ""))
    return fp, str(j.get("old_string", "")), str(j.get("new_string", ""))


p = v.merge(tu[tu.止め][["session_id", "tool_call_id", "tool_name", "tool_input_json"]].drop_duplicates(
    ["session_id", "tool_call_id"]), on=["session_id", "tool_call_id"], how="inner")
p[["fp", "old", "new"]] = pd.DataFrame([parse(x) or ("", "", "") for x in p.tool_input_json], index=p.index)
p = p[p.fp != ""].copy()
print(f"== 止められた編集で提案内容のあるもの {len(p):,} 件・人 {p.user_id.nunique():,} ==")

AFTER = tu[~tu.止め].copy()
BY = {s: g for s, g in AFTER.groupby("session_id")}


def _changed_chars(a, b):
    sm = difflib.SequenceMatcher(None, a[:4000], b[:4000])
    return sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal")


def ratio(a, b):
    if not a and not b:
        return 1.0
    return difflib.SequenceMatcher(None, a[:4000], b[:4000]).ratio()


rows = []
for r in p.itertuples():
    g = BY.get(r.session_id)
    nxt = g[g.ts > r.ts].head(20) if g is not None else None
    if nxt is None or len(nxt) == 0:
        rows.append({"軸": "やめた", "変えた文字": np.nan})
        continue
    same = nxt[nxt.tool_input_json.map(lambda s: (parse(s) or ("", "", ""))[0]) == r.fp]
    if len(same) == 0:
        rows.append({"軸": "対象を変えた", "変えた文字": np.nan})
        continue
    _, o2, n2 = parse(same.tool_input_json.iloc[0])
    if ratio(r.old, o2) < 0.6 and r.old and o2:
        rows.append({"軸": "場所を変えた", "変えた文字": _changed_chars(r.new, n2)})
    elif _changed_chars(r.new, n2) < 5:
        rows.append({"軸": "そのまま通した", "変えた文字": _changed_chars(r.new, n2)})
    else:
        rows.append({"軸": "中身を変えた", "変えた文字": _changed_chars(r.new, n2)})
d = pd.concat([p.reset_index(drop=True), pd.DataFrame(rows)], axis=1)
CATS = ["やめた", "対象を変えた", "場所を変えた", "中身を変えた", "そのまま通した"]
print(f"  軸の内訳(確かめ: rejected_vs_accepted.csv と一致するはず):")
print(d.軸.value_counts().reindex(CATS).fillna(0).astype(int).to_string())

# 規則の形(理由文が無い対は規則の形になりえない。以下で明示的に False を入れる)
d["理由文あり"] = d.reason_text.fillna("").str.len().ge(10) & ~d.reason_text.fillna("").str.match(r"\s*[#`]") \
    & ~d.reason_text.fillna("").str.contains(PASTE, regex=True)
d["規則の形"] = d.理由文あり & d.reason_text.fillna("").str.contains(RULE, regex=True)

print("\n== 軸ごとの『規則の形』の割合 ==")
t = pd.DataFrame({
    "件数": d.軸.value_counts().reindex(CATS).fillna(0).astype(int),
    "理由文あり": d[d.理由文あり].軸.value_counts().reindex(CATS).fillna(0).astype(int),
    "規則の形": d[d.規則の形].軸.value_counts().reindex(CATS).fillna(0).astype(int),
})
t["規則の形の割合(理由文ありの中,%)"] = (t.規則の形 / t.理由文あり.replace(0, np.nan) * 100).round(1)
print(t.to_string())

# とくに「中身を変えた」に絞って読む
mid = d[d.軸 == "中身を変えた"].copy()
print(f"\n== 『中身を変えた』{len(mid)} 件のうち理由文あり {mid.理由文あり.sum()} 件・規則の形 {mid.規則の形.sum()} 件 ==")
if mid.理由文あり.sum() > 0:
    print(f"  規則の形の割合(理由文ありの中): {mid[mid.理由文あり].規則の形.mean()*100:.1f}%")

a = mid[mid.理由文あり].copy()
a["人の言葉"] = a.reason_text.map(lambda x: " ".join(str(x).split())[:150])
a["却下案(new)"] = a.new.map(lambda x: " ".join(str(x).split())[:120])
a_n = min(20, len(a))
a_sample = a.sample(a_n, random_state=1) if a_n else a
a_sample = a_sample[["session_id", "変えた文字", "規則の形", "人の言葉", "却下案(new)"]].copy()
a_sample["判定(設計方針か/言われた直しの具体化か/その他)"] = ""
a_sample.to_csv(f"{OUT}/audit_samples/rejected_edit_rule_match.tsv", sep="\t", index=False)
t.to_csv(f"{OUT}/rejected_edit_rule_match.csv")
print(f"\n{OUT}/rejected_edit_rule_match.csv と 読む用 {a_n} 件({OUT}/audit_samples/rejected_edit_rule_match.tsv)を書いた")

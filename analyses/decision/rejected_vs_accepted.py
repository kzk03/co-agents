"""2026-12-12: 却下された編集と、その後に通った編集を対にして「人が何を変えさせたか」を取り出す。

なぜ
  主張 134・135 で「人は情報を足していない(入力は共有されている)」と分かった。
  だが**決定はしている** —— 数ある案から 1 つを選んでいる。
  主張 156・157 で、その決定は**人ごとに一貫している**(規則がある)ところまでは出たが、
  **規則の中身**は取り出せていない。
  止められた編集は実行されていないのに、**提案された中身は `tool_input_json` に丸ごと残っている**
  (止められた `file_edit` 276 件すべて)。
  だから「**却下案**」と「**その後に通った案**」を対にでき、**人が動かした軸**を機械で数えられる。
  コマンド側は `analyses/code/change_diff.py` が 7 軸(program/subcmd/flags/targets/message/steps/work_before)で
  723 対を作っているが、編集側は一致率だけだった。**編集側の語彙をここで作る。**

やったこと
  止められた `file_edit` 276 件について、`conversations` の `tool_use` から提案内容を取る
  (Edit: `file_path`/`old_string`/`new_string`、Write: `file_path`/`content`)。
  同じセッションで**その後に実行された(止められていない)編集**を、時刻順に最大 20 本まで探し、
  次の 5 つに分ける:
    やめた        … その後に編集が 1 本も無い
    対象を変えた   … 次の編集が**別のファイル**(止めたファイルには二度と戻らない)
    場所を変えた   … 同じファイルだが、置き換える**元の文字列が違う**(別の場所を直した)
    中身を変えた   … 同じファイル・同じ場所だが、**書き換え後が違う**(一致率も出す)
    そのまま通した … 同じファイル・同じ場所・書き換え後もほぼ同じ(一致率 0.95 以上)
  あわせて **大きさの向き**(短くなった / 長くなった)も出す。

  **人ごとの一貫性**: 4 対以上ある人について、対を半分に割り、軸の内訳の似かた(コサイン)を見る。
  偶然の水準は**対を人の間で割り直す**(200 回・seed 0)。主張 157 と同じ型。

出力
  data/derived/rejected_vs_accepted.csv        軸の内訳
  data/derived/audit_samples/rejected_vs_accepted.tsv  読む用 20 件

再現手順
  docker compose run --rm -T app python analyses/decision/rejected_vs_accepted.py(約 4 分)
"""
import difflib
import json
import os

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
os.makedirs(f"{OUT}/audit_samples", exist_ok=True)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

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
    if "content" in j:                       # Write
        return fp, "", str(j.get("content", ""))
    if "edits" in j and isinstance(j["edits"], list) and j["edits"]:  # MultiEdit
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
    """2 つの文字列の間で、実際に入れ替わった文字の数(短いほうの打ち切りつき)。"""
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
        rows.append({"軸": "やめた", "一致率": np.nan, "向き": "", "変えた文字": np.nan})
        continue
    same = nxt[nxt.tool_input_json.map(lambda s: (parse(s) or ("", "", ""))[0]) == r.fp]
    if len(same) == 0:
        rows.append({"軸": "対象を変えた", "一致率": np.nan, "向き": "", "変えた文字": np.nan})
        continue
    _, o2, n2 = parse(same.tool_input_json.iloc[0])
    rn = ratio(r.new, n2)
    if ratio(r.old, o2) < 0.6 and r.old and o2:
        rows.append({"軸": "場所を変えた", "一致率": round(rn, 3), "向き": "",
                     "変えた文字": _changed_chars(r.new, n2)})
    elif _changed_chars(r.new, n2) < 5:
        # 2026-12-11: はじめ一致率 0.95 以上を「そのまま通した」としたら、20 件読んで 7 件中 3 件が誤りだった。
        # **長い文字列では 10 文字の直しでも一致率が 0.99 を超える**(autouse=True を外す・-f を外す等)。
        # 一致率ではなく**実際に変わった文字数**で切る。
        rows.append({"軸": "そのまま通した", "一致率": round(rn, 3), "向き": "",
                     "変えた文字": _changed_chars(r.new, n2)})
    else:
        rows.append({"軸": "中身を変えた", "一致率": round(rn, 3),
                     "変えた文字": _changed_chars(r.new, n2),
                     "向き": "短く" if len(n2) < len(r.new) * 0.9 else
                             ("長く" if len(n2) > len(r.new) * 1.1 else "同じ長さ")})
d = pd.concat([p.reset_index(drop=True), pd.DataFrame(rows)], axis=1)
CATS = ["やめた", "対象を変えた", "場所を変えた", "中身を変えた", "そのまま通した"]
t = (d.軸.value_counts(normalize=True).reindex(CATS).fillna(0) * 100).round(1).rename("割合(%)").to_frame()
t["件数"] = d.軸.value_counts().reindex(CATS).fillna(0).astype(int)
print("\n== 却下された編集のあと、何が変わったか ==")
print(t.to_string())
print("\n  『中身を変えた』の一致率 中央値 "
      f"{d[d.軸=='中身を変えた'].一致率.median():.3f}・向き " +
      d[d.軸 == "中身を変えた"].向き.value_counts().to_dict().__str__())
print("\n  参考: 止めのラベル(主張 8 系)との照らし")
print(pd.crosstab(d.軸, d.label_k3).reindex(CATS).fillna(0).astype(int).to_string())

# 人ごとの一貫性
print("\n== 人ごとに同じ軸を繰り返すか(4 対以上の人)==")
n = d.groupby("user_id").size()
keep = n[n >= 4].index
e = d[d.user_id.isin(keep)].copy().reset_index(drop=True)
print(f"  人 {len(keep)}・対 {len(e)}")


def sim(x):
    s = []
    for u, g in x.groupby("user_id"):
        g = g.sort_values("ts")
        h = [pd.get_dummies(g.軸).reindex(columns=CATS, fill_value=0).values[i::2].sum(axis=0) for i in (0, 1)]
        if h[0].sum() < 2 or h[1].sum() < 2:
            continue
        a, b = h[0].astype(float), h[1].astype(float)
        s.append(float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b))))
    return (float(np.mean(s)), len(s)) if s else (np.nan, 0)


real, k = sim(e)
rng = np.random.default_rng(0)
sh = []
for _ in range(200):
    z = e.copy()
    z["user_id"] = rng.permutation(z.user_id.values)
    a, _ = sim(z)
    if np.isfinite(a):
        sh.append(a)
print(f"  半分どうしの内訳の似かた {real:.3f}({k} 人)")
print(f"  対を人の間で割り直すと {np.mean(sh):.3f} [{np.percentile(sh,2.5):.3f}, {np.percentile(sh,97.5):.3f}]")

t.to_csv(f"{OUT}/rejected_vs_accepted.csv")
# 1 件ごとの軸も書き出す(主張 171 の次で人ごとに使うため)
d[["session_id", "user_id", "tool_call_id", "ts", "軸", "一致率", "向き", "label_k3"]].to_csv(
    f"{OUT}/rejected_vs_accepted_items.csv", index=False)
a = d.sample(min(20, len(d)), random_state=1).copy()
a["人の言葉"] = a.reason_text.map(lambda x: " ".join(str(x).split())[:120])
a["却下案"] = a.new.map(lambda x: " ".join(str(x).split())[:120])
a[["session_id", "軸", "一致率", "変えた文字", "向き", "label_k3", "人の言葉", "却下案"]].to_csv(
    f"{OUT}/audit_samples/rejected_vs_accepted.tsv", sep="\t", index=False)
print(f"\n{OUT}/rejected_vs_accepted.csv と 読む用 20 件を書いた")

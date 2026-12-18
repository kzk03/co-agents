"""止めて退けた識別子を、エージェントは同じセッションの後の編集でまた書くか(後戻り、2026-12-14 深夜、B)。

なぜ
  主張 213 は人の側の言い直し(後の止めで同じ名前を言う)を見た。エージェントの側で、退けられた旧の識別子を後の編集で
  また書いていれば、判断が会話の中でも保たれていない。A の retention_aba はコマンドの判断で同じことを見ている。
  ここでは編集の判断(却下の編集 triples_edit_anchor・中断の編集 interrupt_edits)で見る。
定義
  判断: 突き合わせ(段 1・2)で当たった要素のうち、旧の側の識別子(旧I:)。中身が短い(4 文字未満)ものは除く。
        比べのため、同じ対の新の側の識別子(新I:)も数える。
  後の編集: 同じセッションで、止めの時刻より後のエージェントの Edit・Write・MultiEdit(却下されたものも含む)の新しい文
        (Edit は new_string、Write は content、MultiEdit は edits の new_string)。
  後戻り: 旧の識別子が後の編集の新しい文に語として出る(新の案そのものである最初の 1 つを除き、その後の 10 編集まで)。
  偽の対照: 同じセッションの後の編集に、別のセッションの判断の旧の識別子を当てる(100 回)。
  区間は人を単位の bootstrap 2,000 回・seed 0。
出力  data/derived/audit_samples/edit_revert.tsv(後戻りの例 20、判定 列)
再現手順
  docker compose run --rm -T app python analyses/triples_edit/edit_revert.py
"""
import json
import re

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
a = pd.read_parquet(f"{OUT}/triples_edit_anchor.parquet").assign(src="却下")
b = pd.read_parquet(f"{OUT}/interrupt_edits.parquet").assign(src="中断")
d = pd.concat([a[["src", "session_id", "user_id", "ts", "anchor12"]], b[["src", "session_id", "user_id", "ts", "anchor12"]]], ignore_index=True)
d["ts"] = pd.to_datetime(d.ts, utc=True).dt.tz_localize(None)
d["old"] = d.anchor12.map(lambda L: sorted({x[3:] for x in (L if L is not None else []) if x.startswith("旧I:") and len(x[3:]) >= 4}))
d["new"] = d.anchor12.map(lambda L: sorted({x[3:] for x in (L if L is not None else []) if x.startswith("新I:") and len(x[3:]) >= 4}))
d = d[(d.old.map(len) > 0) | (d.new.map(len) > 0)].reset_index(drop=True)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
ss = tuple(set(d.session_id))
e = con.sql(f"""select session_id, any_value(timestamp) ts, any_value(tool_input_json) j from 'data/swe-chat/conversations.parquet'
                where turn_type='tool_use' and tool_name in ('Edit','Write','MultiEdit') and tool_input_json is not null
                  and timestamp is not null and session_id in {ss} group by session_id, tool_call_id""").df()
e["ts"] = pd.to_datetime(e.ts, utc=True).dt.tz_localize(None)


def newtext(s):
    try:
        j = json.loads(s)
    except Exception:
        return ""
    if isinstance(j.get("edits"), list):
        return "\n".join(str(x.get("new_string", "")) for x in j["edits"] if isinstance(x, dict))
    return str(j.get("content") if j.get("content") is not None else j.get("new_string") or "")


e["txt"] = e.j.map(newtext)
E = {s: g.sort_values("ts") for s, g in e.groupby("session_id")}


def later(i):
    g = E.get(d.session_id[i])
    if g is None:
        return []
    return g[g.ts > d.ts[i]].txt.iloc[1:11].tolist()   # 最初の 1 つ(新の案そのもの)は除く


L = [later(i) for i in range(len(d))]


def hit(names, texts):
    pats = [re.compile(r"(?<![\w])" + re.escape(n) + r"(?![\w])") for n in names]
    return [t for t in texts if any(p.search(t) for p in pats)]


d["n_later"] = [len(x) for x in L]
d["old_back"] = [bool(d.old[i]) and bool(hit(d.old[i], L[i])) for i in range(len(d))]
d["new_in"] = [bool(d.new[i]) and bool(hit(d.new[i], L[i])) for i in range(len(d))]
h = d[d.n_later > 0].reset_index(drop=True)
Lh = [L[i] for i in d.index[d.n_later > 0]]
rng = np.random.default_rng(0)


def ci(df, col):
    us = df.user_id.unique()
    G = {u: df.loc[df.user_id == u, col].values.astype(float) for u in us}
    v = [np.concatenate([G[u] for u in rng.choice(us, len(us))]).mean() for _ in range(2000)]
    return f"{df[col].sum()}/{len(df)} = {df[col].mean()*100:.1f}% [{np.percentile(v, 2.5)*100:.1f}, {np.percentile(v, 97.5)*100:.1f}](人 {len(us)})"


ho = h[h.old.map(len) > 0].reset_index(drop=True)
Lo = [Lh[i] for i in h.index[h.old.map(len) > 0]]
hn = h[h.new.map(len) > 0]
print(f"判断(旧か新の識別子がある) {len(d)}・後の編集がある {len(h)}")
print(f"  旧の識別子が後の編集にまた出る: {ci(ho, 'old_back')}")
print(f"  (比べ)新の識別子が後の編集に出る: {ci(hn, 'new_in')}")
fake = []
OLD = ho.old.tolist()
S = ho.session_id.values
for it in range(100):
    r2 = np.random.default_rng(it)
    c = 0
    for i in range(len(ho)):
        j = r2.integers(len(ho))
        while S[j] == S[i]:
            j = r2.integers(len(ho))
        c += bool(hit(OLD[j], Lo[i]))
    fake.append(c / len(ho))
print(f"  偽の対照(別のセッションの旧を当てる、100 回): 平均 {np.mean(fake)*100:.1f}%(範囲 {min(fake)*100:.1f}〜{max(fake)*100:.1f})")
for k, g in ho.groupby("src"):
    print(f"  {k}: 旧が戻る {g.old_back.sum()}/{len(g)}")
q = ho[ho.old_back].sample(min(20, ho.old_back.sum()), random_state=0)
q.assign(旧=q.old.map(" ".join), 戻った文=[(hit(r.old, Lo[i]) or [""])[0][:300].replace("\n", " ⏎ ") for i, r in zip(q.index, q.itertuples())], 判定="")[
    ["src", "session_id", "user_id", "旧", "戻った文", "判定"]].to_csv(f"{OUT}/audit_samples/edit_revert.tsv", sep="\t", index=False)

# 向きを読むための書き出し(結果の列は付けない。2026-12-14 朝、主張 216 の掘り直し)
ho.assign(旧=ho.old.map(" ".join), 新=ho.new.map(" ".join))[["src", "session_id", "user_id", "ts", "旧", "新"]].to_parquet(f"{OUT}/edit_revert_old.parquet")
pd.DataFrame({"session_id": ho.session_id, "ts": ho.ts, "old_back": ho.old_back}).to_parquet(f"{OUT}/edit_revert_outcome.parquet")

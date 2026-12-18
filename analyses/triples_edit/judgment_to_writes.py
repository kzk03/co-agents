"""取れた判断は、その後のエージェントの md・メモリへの書き込みに入ったか(2026-12-14 夜、B)。

なぜ
  主張 195・200 はリポジトリの定義ファイル(git にあるもの)だけを見た。エージェントはメモリ(~/.claude/.../memory/)にも書くが、
  それは git に無い。ログに残るエージェントの書き込み(md_writes: CLAUDE.md・AGENTS.md・MEMORY.md・memory/ の下)で、
  止めの判断が後で書き込まれたかを見る。

定義
  判断: 突き合わせで取れた判断(却下 triples_judgment_map 184 + 中断 interrupt_judgment_map 358)。止めの位置(turn)は record_request.parquet から
        (セッション・発話の文で引く)。
  名前: 当たった要素の名前。3 人以上の判断で出るありふれた名前は除く(repeat_across.py と同じ)。名前が残らない判断は数えない。
  書き込みに入った: md_writes の text に名前が語として出る。
     同じセッション = 止めの turn より後の書き込み。後のセッション = 同じ人×リポジトリで、止めのセッションより後に始まったセッションの書き込み。
  比べ(偶然の水準): 判断の名前を、同じ数の書き込みを持つ別の人の判断の名前と入れ替えて同じ数え方をする(100 回)。
  区間は人を単位の bootstrap 2,000 回・seed 0。
出力
  data/derived/audit_samples/judgment_to_writes.tsv(入った判断と書き込みの文、判定 列)
再現手順
  docker compose run --rm -T app python analyses/triples_edit/judgment_to_writes.py
"""
import re

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
a = pd.read_parquet(f"{OUT}/triples_judgment_map.parquet").assign(src="却下", say=lambda z: z.norm_reason)
b = pd.read_parquet(f"{OUT}/interrupt_judgment_map.parquet").assign(src="中断", say=lambda z: z.reason)
cols = ["src", "session_id", "user_id", "repo_id", "kind", "items", "names", "say"]
d = pd.concat([a[cols], b[cols]], ignore_index=True)
rr = pd.read_parquet(f"{OUT}/record_request.parquet")[["session_id", "say", "turn", "req"]].drop_duplicates(["session_id", "say"])
n0 = len(d)
d = d.merge(rr, on=["session_id", "say"], how="left", validate="many_to_one")
assert len(d) == n0
print(f"判断 {len(d)}・止めの位置が分からない {d.turn.isna().sum()}")
d = d.dropna(subset=["turn"])
x = d.assign(name=d.names.str.lower().str.split()).explode("name").dropna(subset=["name"])
common = set(x.groupby("name").user_id.nunique().loc[lambda s: s >= 3].index)
d["nm"] = d.names.str.lower().str.split().map(lambda L: sorted({n for n in (L or []) if n not in common and len(n.strip("-")) >= 3}))
d = d[d.nm.map(len) > 0].reset_index(drop=True)
print(f"ありふれた名前を除いて名前が残る判断 {len(d)}・人 {d.user_id.nunique()}")

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
w = pd.read_parquet(f"{OUT}/md_writes.parquet")[["session_id", "t", "kind", "text", "頼まれた"]]
st = con.sql("""select session_id, any_value(user_id) user_id, any_value(repo_id) repo_id, min(timestamp) start
                from 'data/derived/tool_calls_cond.parquet' where timestamp is not null group by session_id""").df()
w = w.merge(st, on="session_id", how="left")
SS = st.set_index("session_id").start
W_same = {s: g for s, g in w.groupby("session_id")}
W_ur = {k: g for k, g in w.groupby(["user_id", "repo_id"])}


def found(nm, texts):
    pats = [re.compile(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])") for n in nm]
    return [t for t in texts if any(p.search(t.lower()) for p in pats)]


rows = []
for r in d.itertuples():
    g = W_same.get(r.session_id)
    same = g[g.t > r.turn] if g is not None else w.iloc[:0]
    h = W_ur.get((r.user_id, r.repo_id))
    s0 = SS.get(r.session_id)
    later = h[(h.session_id != r.session_id) & (h.start > s0)] if (h is not None and pd.notna(s0)) else w.iloc[:0]
    fs, fl = found(r.nm, same.text.fillna("")), found(r.nm, later.text.fillna(""))
    rows.append({"n_same": len(same), "in_same": bool(fs), "n_later": len(later), "in_later": bool(fl),
                 "txt": (fs + fl)[:2], "kinds": sorted(set(same[same.text.fillna("").isin(fs)].kind) | set(later[later.text.fillna("").isin(fl)].kind))})
d = pd.concat([d, pd.DataFrame(rows)], axis=1)
d["in_any"] = d.in_same | d.in_later
rng = np.random.default_rng(0)


def ci(df, col, B=2000):
    us = df.user_id.unique()
    G = {u: df.loc[df.user_id == u, col].values.astype(float) for u in us}
    v = [np.concatenate([G[u] for u in rng.choice(us, len(us))]).mean() for _ in range(B)]
    return f"{df[col].mean()*100:.1f}% [{np.percentile(v, 2.5)*100:.1f}, {np.percentile(v, 97.5)*100:.1f}](n={len(df)}・人 {len(us)})"


print(f"\n同じセッションの後に書き込みがある判断 {(d.n_same > 0).sum()}・後のセッションに書き込みがある {(d.n_later > 0).sum()}")
print(f"  判断の名前が同じセッションの後の書き込みに出る: 全体 {ci(d, 'in_same')}・書き込みがある判断だけ {ci(d[d.n_same > 0], 'in_same')}")
print(f"  後のセッションの書き込みに出る: 全体 {ci(d, 'in_later')}・書き込みがある判断だけ {ci(d[d.n_later > 0], 'in_later')}")
print(f"  どちらか: {ci(d, 'in_any')}・依頼あり {d[d.req == True].in_any.sum()}/{(d.req == True).sum()}")  # noqa: E712
print("  入った書き込みの種類:", pd.Series([k for L in d[d.in_any].kinds for k in L]).value_counts().to_dict())

# 偽の対照: 名前を別の人の判断の名前と入れ替える(書き込みの側はそのまま)
fake = []
NM = d.nm.tolist()
users = d.user_id.values
for it in range(100):
    r2 = np.random.default_rng(it)
    perm = r2.permutation(len(d))
    cnt = 0
    for i in range(len(d)):
        j = perm[i]
        tries = 0
        while users[j] == users[i] and tries < 20:
            j = r2.integers(len(d))
            tries += 1
        g = W_same.get(d.session_id[i])
        same = g[g.t > d.turn[i]] if g is not None else w.iloc[:0]
        cnt += bool(found(NM[j], same.text.fillna("")))
    fake.append(cnt / len(d))
print(f"\n偽の対照(名前を別の人の判断と入れ替え、同じセッション、100 回): 平均 {np.mean(fake)*100:.1f}%(範囲 {np.min(fake)*100:.1f}〜{np.max(fake)*100:.1f})"
      f"・本物 {d.in_same.mean()*100:.1f}%")
q = d[d.in_any]
q.assign(say=q.say.fillna("").map(lambda s: " ".join(s.split())[:200]), 名前=q.nm.map(" ".join),
         書き込み=q.txt.map(lambda L: " ⏎ ".join(" ".join(t.split())[:200] for t in L)), 判定="")[
    ["src", "kind", "session_id", "user_id", "req", "in_same", "in_later", "say", "名前", "書き込み", "判定"]].to_csv(
    f"{OUT}/audit_samples/judgment_to_writes.tsv", sep="\t", index=False)
print(f"読む用 {len(q)}")

# 後のセッションの書き込みにも偽の対照(2026-12-14 深夜に足した。名前を別の人の判断と入れ替える、30 回)
fake_l = []
for it in range(30):
    r2 = np.random.default_rng(1000 + it)
    cnt = 0
    for i in range(len(d)):
        j = r2.integers(len(d))
        while users[j] == users[i]:
            j = r2.integers(len(d))
        h = W_ur.get((d.user_id[i], d.repo_id[i]))
        s0 = SS.get(d.session_id[i])
        if h is None or pd.isna(s0):
            continue
        later = h[(h.session_id != d.session_id[i]) & (h.start > s0)]
        cnt += bool(found(NM[j], later.text.fillna("")))
    fake_l.append(cnt / len(d))
print(f"偽の対照(後のセッション、30 回): 平均 {np.mean(fake_l)*100:.1f}%(範囲 {np.min(fake_l)*100:.1f}〜{np.max(fake_l)*100:.1f})・本物 {d.in_later.mean()*100:.1f}%")

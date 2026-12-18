"""B2(docs/plan/2026-12-13_triples/tasks_overnight.md): 突き合わせで取れた判断の地図。

なぜ
  言葉と差の突き合わせで、人が指した判断の対象を取り出せるようになった(コマンド 主張 193、編集 主張 194)。
  取れた判断が「何についての判断か」「人はどんな言い方で止めたか」「その判断は止めた時点の md に書かれていたか」を並べ、
  「判断は md に残らない」を、取り出し方つきで(人が指した要素の名前で)言い直す。

定義(決まった規則。人や LLM の判定は使わない)
  対象: コマンド = triples_word_anchor2.parquet の stage > 0(段 1・2、108)。編集 = triples_edit_anchor.parquet の stage12 > 0(76)。
  軸 1 何についての判断か: 当たった要素(人の言葉に名前が出た差の要素)の種類
        道具 P・サブコマンド S・フラグ F・対象 T・識別子 I・ファイル D。1 つの対が複数の種類を持つときは種類ごとに 1 回数える。
        側: 当たった要素が 旧(却下案にだけある)だけ / 新(通った案にだけある)だけ / 両方。
  軸 2 人の言葉の役割: triples_completion.parquet の role(analyses/triples/judgment_completion.py の規則:
        許可・続行 / 中身を言う / 理解を求める / 根拠を言う / 空)。
  軸 3 止めた時点の md に名前があったか: 止めのあったセッションの開始時の定義ファイル(session_defs の commit と def_files を
        data/repos から git show。md_and_return.py と同じ取り方をここにコピーした)の本文に、**当たった要素の名前**が語として出るか。
        名前 = P:bun → bun、S:git checkout → checkout、F:git --force → --force、T・I・D はそのもの。3 文字以上。
        「md なし」(定義ファイルが無い)/「md あり・名前なし」/「md あり・名前あり」/「分からない」(session_defs に無い)。
        参考に、後のセッション(同じ人×リポジトリで止めより後に始まった最後のセッション)の md に名前が出るかも出す。
        ※ 名前が語として出るだけで「その判断が規則として書かれた」とは限らない。名前ありの止めは md の該当行を読んで確かめる。
  md に無かった判断の割合 = (md なし + md あり・名前なし)/(分からないを除く)。区間は人を単位の bootstrap 2,000 回・seed 0。

出力
  data/derived/triples_judgment_map.parquet   1 行 = 取れた判断(kind・types・side・role・md_state・md_later)
  data/derived/audit_samples/triples_judgment_map_md.tsv   md に名前があった止めと、md の該当行(読む用)
  data/derived/audit_samples/triples_judgment_map_cells.tsv  各ますの例

再現手順
  docker compose run --rm -T app python analyses/triples/word_diff_anchor2.py   (前提)
  docker compose run --rm -T app python analyses/triples/judgment_completion.py (前提)
  docker compose run --rm -T app python analyses/triples_edit/edit_anchor.py
  docker compose run --rm -T app python analyses/triples_edit/judgment_map.py   (1〜2 分、git show を使う)
"""
import re
import subprocess

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
KEY = ["session_id", "tool_call_id"]

# ---- 取れた判断を 1 つの表に
c = pd.read_parquet(f"{OUT}/triples_word_anchor2.parquet")
c = c[c.stage > 0].copy()
c["items"] = c.anchor.map(lambda s: [x.strip() for x in re.split(r" (?=[旧新][PSFTID]:)", s) if x.strip()])
c["kind"] = "command"
e = pd.read_parquet(f"{OUT}/triples_edit_anchor.parquet")
e = e[e.stage12 > 0].copy()
e["items"] = e.anchor12.map(list)
e["kind"] = "file_edit"
d = pd.concat([c[KEY + ["user_id", "kind", "items"]], e[KEY + ["user_id", "kind", "items"]]], ignore_index=True)
assert d["items"].map(len).gt(0).all()
assert all(re.match(r"^[旧新][PSFTID]:", x) for L in d["items"] for x in L)

t = pd.read_parquet(f"{OUT}/triples.parquet")
t = t.drop_duplicates(KEY)[KEY + ["repo_id", "ts", "norm_reason", "has_reason", "補ったuser", "dup"]]
n0 = len(d)
d = d.merge(t, on=KEY, how="left", validate="many_to_one")
assert len(d) == n0 and d.repo_id.notna().all()
comp = pd.read_parquet(f"{OUT}/triples_completion.parquet")[KEY + ["role"]]
assert not comp.duplicated(KEY).any()
d = d.merge(comp, on=KEY, how="left", validate="many_to_one")
assert len(d) == n0
print(f"取れた判断 {len(d)}(コマンド {(d.kind == 'command').sum()}・編集 {(d.kind == 'file_edit').sum()})・人 {d.user_id.nunique()}"
      f"・役割が無い行 {d.role.isna().sum()}")
assert d[KEY].drop_duplicates().shape[0] == len(d)

TYPE = {"P": "道具", "S": "サブコマンド", "F": "フラグ", "T": "対象", "I": "識別子", "D": "ファイル"}
d["types"] = d["items"].map(lambda L: sorted({TYPE[x[1]] for x in L}))
d["side"] = d["items"].map(lambda L: "両方" if {x[0] for x in L} == {"旧", "新"} else ("旧だけ" if L[0][0] == "旧" else "新だけ"))


def ename(x):
    """当たった要素の名前(md と照合する語)。"""
    v = x[1:]          # 側を落とす
    body = v[2:].split()
    if not body:
        return None
    n = body[-1].strip()
    if v[0] == "S":
        n = body[-1]
    return n if len(n.strip("-")) >= 3 else None


d["names"] = d["items"].map(lambda L: sorted({n for n in map(ename, L) if n}))

# ---- md の本文(md_and_return.py の取り方をコピー)
sd = pd.read_parquet(f"{OUT}/session_defs.parquet")
assert not sd.session_id.duplicated().any()
SD = sd.set_index("session_id")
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


def md_of(sid):
    if sid not in SD.index:
        return None
    r = SD.loc[sid]
    if not r.n_def or pd.isna(r.n_def):
        return ""
    return def_text(r.repo_id, r.commit, r.def_files)


def lines_with(text, names):
    out = []
    for L in (text or "").split("\n"):
        low = L.lower()
        if any(re.search(r"(?<![\w-])" + re.escape(n.lower()) + r"(?![\w-])", low) for n in names):
            out.append(L.strip()[:200])
    return out


con = duckdb.connect()
con.sql("set enable_progress_bar=false")
calls = con.sql("""select session_id, user_id, repo_id, min(timestamp) as start
                   from 'data/derived/tool_calls_cond.parquet' where timestamp is not null group by all""").df()
calls["start"] = pd.to_datetime(calls.start, utc=True).dt.tz_localize(None)
calls = calls.drop_duplicates("session_id")

rows = []
for r in d.itertuples():
    md0 = md_of(r.session_id)
    if md0 is None:
        state, hitl = "分からない", []
    elif md0 == "":
        state, hitl = "md なし", []
    else:
        hitl = lines_with(md0, r.names)
        state = "md あり・名前あり" if hitl else "md あり・名前なし"
    u = calls[(calls.user_id == r.user_id) & (calls.repo_id == r.repo_id) & (calls.start > pd.Timestamp(r.ts))
              & (calls.session_id != r.session_id)].sort_values("start")
    md1 = md_of(u.session_id.iloc[-1]) if len(u) else None
    later = None if md1 is None else bool(lines_with(md1, r.names))
    rows.append({"md_state": state, "md_lines": hitl[:5], "md_later": later, "n_later_sessions": len(u)})
d = pd.concat([d.reset_index(drop=True), pd.DataFrame(rows)], axis=1)
d["md_absent"] = d.md_state.isin(["md なし", "md あり・名前なし"])

rng = np.random.default_rng(0)


def ci(df, col, B=2000):
    df = df[df[col].notna()]
    us = df.user_id.unique()
    G = {u: df.loc[df.user_id == u, col].values.astype(float) for u in us}
    v = [np.concatenate([G[u] for u in rng.choice(us, len(us))]).mean() for _ in range(B)]
    return f"{df[col].astype(float).mean()*100:.1f}% [{np.percentile(v, 2.5)*100:.1f}, {np.percentile(v, 97.5)*100:.1f}](n={len(df)}・人 {len(us)})"


# ---- 軸 1
print("\n== 軸 1: 何についての判断か(種類 × 側。1 つの対が複数の種類を持てば種類ごとに数える)==")
x = d.explode("types").reset_index(drop=True)
print(pd.crosstab([x.kind, x.types], x.side, margins=True).to_string())
print("\n  対ごとの側:", pd.crosstab(d.kind, d.side, margins=True).to_string().replace("\n", "\n  "))

# ---- 軸 2
print("\n== 軸 2: 人の言葉の役割 ==")
print(pd.crosstab(d.role.fillna("(無し)"), d.kind, margins=True).to_string())
print("\n  役割 × 側:")
print(pd.crosstab(d.role.fillna("(無し)"), d.side, margins=True).to_string())

# ---- 軸 3
print("\n== 軸 3: 止めた時点の md に、当たった要素の名前があったか ==")
print(pd.crosstab(d.md_state, d.kind, margins=True).to_string())
k = d[d.md_state != "分からない"].copy()
print(f"\n  md に無かった判断の割合(分からないを除く): 全体 {ci(k, 'md_absent')}")
for kd in ["command", "file_edit"]:
    print(f"    {kd}: {ci(k[k.kind == kd], 'md_absent')}")
k2 = k[k.md_state != "md なし"].copy()
print(f"  md がある止めだけ: 名前なし {ci(k2, 'md_absent')}")
print(f"  補っていない人だけ: {ci(k[~k.補ったuser], 'md_absent')}")
print("\n  役割 × md:")
print(pd.crosstab(k.role.fillna("(無し)"), k.md_state, margins=True).to_string())
print("\n  種類 × md(種類ごとに数える):")
xk = k.explode("types").reset_index(drop=True)
print(pd.crosstab(xk.types, xk.md_state, margins=True).to_string())

print("\n== 参考: 後のセッションの md に名前が出るか(止めの時点に無かった判断)==")
z = k[k.md_absent & k.md_later.notna()].copy()
z["md_later_b"] = z.md_later.astype(bool)
print(f"  止めの時点に無く、後のセッションがある {len(z)}: 後の md に名前あり {z.md_later_b.sum()}({ci(z, 'md_later_b')})")

# ---- 書き出し
d.drop(columns=["md_lines"]).assign(items=d["items"].map(" ".join), types=d.types.map(" ".join),
                                    names=d.names.map(" ".join)).to_parquet(f"{OUT}/triples_judgment_map.parquet", index=False)
m = d[d.md_state == "md あり・名前あり"]
m.assign(理由=m.norm_reason.fillna("").map(lambda s: " ".join(s.split())[:200]), 要素=m["items"].map(" ".join),
         md_の行=m.md_lines.map(lambda L: " ⏎ ".join(L)[:400]), 判定="")[
    ["session_id", "kind", "role", "理由", "要素", "md_の行", "md_later", "判定"]].to_csv(
    f"{OUT}/audit_samples/triples_judgment_map_md.tsv", sep="\t", index=False)
ex = []
for (ty, sd_), g in d.explode("types").groupby(["types", "side"]):
    for r in g.sample(min(2, len(g)), random_state=0).itertuples():
        ex.append({"軸": "種類×側", "ます": f"{ty}・{sd_}", "kind": r.kind, "理由": " ".join(str(r.norm_reason).split())[:160],
                   "要素": " ".join(r.items)[:160], "md": r.md_state})
for (ro, ms), g in d.groupby([d.role.fillna("(無し)"), "md_state"]):
    for r in g.sample(min(2, len(g)), random_state=0).itertuples():
        ex.append({"軸": "役割×md", "ます": f"{ro}・{ms}", "kind": r.kind, "理由": " ".join(str(r.norm_reason).split())[:160],
                   "要素": " ".join(r.items)[:160], "md": r.md_state})
pd.DataFrame(ex).to_csv(f"{OUT}/audit_samples/triples_judgment_map_cells.tsv", sep="\t", index=False)
print(f"\n{OUT}/triples_judgment_map.parquet・audit_samples/triples_judgment_map_{{md,cells}}.tsv(md に名前あり {len(m)})")

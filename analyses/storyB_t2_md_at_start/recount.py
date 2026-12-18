"""T2-1 止めた時点の md で「md に判断の名前が無い」を測り直す(2026-12-15、トラック 2)。

背景: 主張 195・200・220 は session_defs の md(時刻 t がほぼセッションの終わり)で数えていた。
  止めた後にセッションの中で md が作られた・書き足されたなら、「止めた時点の md」より名前が出やすい側に偏っている。
何をしたか: 3 つの md を同じ数え方で並べる。
  古い = session_defs(共有の表)/ 最初 = storyB_defs_at_first_call(t = セッションの最初の呼び出し)/
  止め = storyB_t2_defs_at_stop(t = 止めた呼び出しの時刻)。どれも build_defs.py で作り、選び方は defs_at_session.py と同じ。
  md の本文は commit:def_files を git show(judgment_map.py と同じ取り方)。名前は judgment_map の names 列(3 文字以上の要素名)、
  語として出るか(前後が英数字・_・- でない)で判定。状態は md なし / md あり・名前なし / md あり・名前あり。
  対象: 却下 184(triples_judgment_map、主張 195)・中断 358(interrupt_judgment_map、主張 200)・
       取れた判断 729 対(triples_judgments_all、an 列の名前。主張 228 等の母数)。
  主張 220 の基準(同じ対の指さなかった差の要素)は md_baseline.py の差の作り方をコピーし、各版の「md あり」で比べる。
  読んだ判定(audit_samples/triples_judgment_map_md.tsv・interrupt_judgment_map_md.tsv の「判断が書かれている」等)が、止めた時点の md でも名前ありに残るか。
  区間は人単位 bootstrap 2,000・seed 0。
  確かめ: 古い md で数えた状態が judgment_map の md_state と全件一致することを assert する(数え方の写しが合っているか)。
  judgment_map は clone の無いセッションを「md なし」に数えていた。ここでは「分からない」に分け、写しの確かめだけ古い規則に合わせる。
  check_same.py: t を古い t に戻すと commit・def_files が session_defs と全件一致する(clone あり 17,024)。
データ: data/derived/session_defs・storyB_defs_at_first_call・storyB_t2_defs_at_stop・triples_judgment_map・interrupt_judgment_map・
  triples_judgments_all・triples・triples_edit_anchor・interrupt_edits・interrupt_corrections・triples_judgment_sort・triples_noacc_pool.parquet、data/repos/*.git
出力: data/derived/storyB_t2_md_recount.parquet(1 判断 1 行、版ごとの状態)・標準出力
再現: build_defs.py の後に nice -n 10 docker compose run --rm -T app python analyses/storyB_t2_md_at_start/recount.py
"""
import re
import subprocess
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
from elements import cmd_elements  # noqa: E402

OUT = "data/derived"
KEY = ["session_id", "tool_call_id"]
st = pd.read_csv("data/repos/_status.csv").set_index("repo_id").path.to_dict()
old = pd.read_parquet(f"{OUT}/session_defs.parquet").set_index("session_id")
first = pd.read_parquet(f"{OUT}/storyB_defs_at_first_call.parquet").set_index("session_id")
stop = pd.read_parquet(f"{OUT}/storyB_t2_defs_at_stop.parquet").set_index(KEY)
assert first.index.is_unique and stop.index.is_unique
cache = {}


def def_text(repo, commit, files):
    key = (repo, commit, files)
    if key not in cache:
        path, out = st.get(repo), []
        for f in re.split(r"[,;|\n]\s*", files if isinstance(files, str) else ""):
            if f and path and commit:
                out.append(subprocess.run(["git", "-C", path, "show", f"{commit}:{f}"], capture_output=True, text=True,
                                          errors="replace").stdout)
        cache[key] = "\n".join(out)
    return cache[key]


def md_row(r):
    """None = 分からない、"" = md なし、文字列 = md の本文"""
    if r is None or not r.get("cloned", False) or pd.isna(r.get("commit")) and not r.get("n_def"):
        return None if r is None or not r.get("cloned", False) else ""
    if not r["n_def"] or pd.isna(r["n_def"]):
        return ""
    return def_text(r["repo_id"], r["commit"], r["def_files"])


def md_ver(ver, sid, tcid):
    if ver == "古い":
        return md_row(old.loc[sid].to_dict()) if sid in old.index else None
    if ver == "最初":
        if sid not in first.index or pd.isna(first.loc[sid, "t"]):
            return None
        return md_row(first.loc[sid].to_dict())
    k = (sid, tcid)
    return md_row(stop.loc[k].to_dict()) if k in stop.index else None


def inmd(n, md):
    return bool(re.search(r"(?<![\w-])" + re.escape(n.lower()) + r"(?![\w-])", md.lower()))


def state(md, names):
    if md is None:
        return "分からない"
    if md == "":
        return "md なし"
    return "md あり・名前あり" if any(inmd(n, md) for n in names) else "md あり・名前なし"


def ename(x):
    v = x[1:] if x[0] in "旧新" else x
    body = v[2:].split()
    if not body:
        return None
    n = body[-1].strip()
    return n if len(n.strip("-")) >= 3 else None


VERS = ["古い", "最初", "止め"]
rng = np.random.default_rng(0)


def ci(df, col, B=2000):
    df = df[df[col].notna()]
    us = df.user_id.unique()
    G = {u: df.loc[df.user_id == u, col].values.astype(float) for u in us}
    v = [np.concatenate([G[u] for u in rng.choice(us, len(us))]).mean() for _ in range(B)]
    return f"{df[col].astype(float).mean()*100:.1f}% [{np.percentile(v, 2.5)*100:.1f}, {np.percentile(v, 97.5)*100:.1f}](n={len(df)}・人 {len(us)})"


def ci_diff(df, a, b, B=2000):
    us = df.user_id.unique()
    G = {u: (df.loc[df.user_id == u, a].values.astype(float), df.loc[df.user_id == u, b].values.astype(float)) for u in us}
    v = []
    for _ in range(B):
        s = rng.choice(us, len(us))
        v.append(np.concatenate([G[u][0] for u in s]).mean() - np.concatenate([G[u][1] for u in s]).mean())
    return f"{(df[a].astype(float).mean() - df[b].astype(float).mean())*100:+.1f}pt [{np.percentile(v, 2.5)*100:+.1f}, {np.percentile(v, 97.5)*100:+.1f}]"


# ---- 対象をまとめる
a = pd.read_parquet(f"{OUT}/triples_judgment_map.parquet").assign(set="却下 184")
b = pd.read_parquet(f"{OUT}/interrupt_judgment_map.parquet").assign(set="中断 358")
J = pd.concat([x[KEY + ["user_id", "kind", "items", "names", "md_state", "set"]] for x in (a, b)], ignore_index=True)
J["names"] = J.names.map(lambda s: s.split() if isinstance(s, str) else list(s))
P = pd.read_parquet(f"{OUT}/triples_judgments_all.parquet")
K3 = ["session_id", "norm_reason", "rej_cmd"]


def keyed(d):
    d = d.copy()
    for k in K3:
        d[k] = d[k].map(str)
    return d[K3 + ["tool_call_id"]].drop_duplicates(K3)


SRC = {"却下・差あり": keyed(pd.read_parquet(f"{OUT}/triples_judgment_sort.parquet")),
       "中断・C あり": keyed(pd.read_parquet(f"{OUT}/interrupt_corrections.parquet"))}
SRC["中断・C なし"] = SRC["中断・C あり"]
q = pd.read_parquet(f"{OUT}/triples_noacc_pool.parquet")
SRC["却下・通った案なし"] = keyed(q[q.rej_cmd.notna()])
parts = []
for src, g in P.assign(**{k: P[k].map(str) for k in K3}).groupby("source"):
    m = g.merge(SRC[src], on=K3, how="left")
    assert len(m) == len(g)
    parts.append(m)
P2 = pd.concat(parts, ignore_index=True)
P2["names"] = P2.an.map(lambda L: sorted({n for n in map(ename, L) if n}))
P2 = P2.assign(set="取れた判断 729", kind=None, items=None, md_state=None)[KEY + ["user_id", "kind", "items", "names", "md_state", "set", "source"]]
D = pd.concat([J, P2], ignore_index=True)

for v in VERS:
    D[v] = [state(md_ver(v, r.session_id, r.tool_call_id), r.names) for r in D.itertuples()]
# 写しの確かめ
chk = D[D.set != "取れた判断 729"]
# judgment_map は clone の無いセッション(n_def が空)を「md なし」に数えていた。写しの確かめではその規則に合わせる
unc = chk.session_id.map(lambda x: x in old.index and not old.loc[x, "cloned"])
cmp_ = np.where(unc & (chk["古い"] == "分からない"), "md なし", chk["古い"])
bad = chk[cmp_ != chk.md_state]
print(f"clone が無く、judgment_map で「md なし」に入っていた判断 {int(unc.sum())}(この分析では「分からない」に分ける)")
print(f"古い md の状態が judgment_map の md_state と食い違う {len(bad)} / {len(chk)}")
assert len(bad) == 0, bad[["set", "session_id", "md_state", "古い"]].head()

for s, g in D.groupby("set", sort=False):
    print(f"\n== {s}(人 {g.user_id.nunique()})==")
    print(pd.crosstab(g["古い"], g["止め"], margins=True).to_string().replace("\n", "\n  "))
    for v in VERS:
        k = g[g[v] != "分からない"].assign(absent=lambda x: x[v].isin(["md なし", "md あり・名前なし"]))
        vc = k[v].value_counts()
        print(f"  {v}: md なし {vc.get('md なし', 0)}・名前なし {vc.get('md あり・名前なし', 0)}・名前あり {vc.get('md あり・名前あり', 0)}・分からない {(g[v] == '分からない').sum()}"
              f" → md に名前なし {ci(k, 'absent')}")
    k = g[(g["古い"] != "分からない") & (g["止め"] != "分からない")].copy()
    k["a_old"] = k["古い"].isin(["md なし", "md あり・名前なし"])
    k["a_stop"] = k["止め"].isin(["md なし", "md あり・名前なし"])
    print(f"  止め − 古い(両方分かる {len(k)}): {ci_diff(k, 'a_stop', 'a_old')}・md あり→md なしに変わる {((k['古い'] != 'md なし') & (k['止め'] == 'md なし')).sum()}")

# ---- 読んだ判定が止めた時点でも名前ありに残るか
print("\n== 読んだ判定(古い md で名前ありだったもの)の、止めた時点の状態 ==")
for f, s, col in [("triples_judgment_map_md", "却下 184", "要素"), ("interrupt_judgment_map_md", "中断 358", "要素")]:
    au = pd.read_csv(f"{OUT}/audit_samples/{f}.tsv", sep="\t")
    g = D[D.set == s].copy()
    g["要素"] = g["items"].map(lambda v: v if isinstance(v, str) else " ".join(v))
    gg = g[["session_id", "要素", "古い", "止め", "最初"]]
    print(f"    (session_id・要素 が重なる行 {gg.duplicated(['session_id', '要素']).sum()}、状態も同じものは寄せる)")
    gg = gg.drop_duplicates()
    m = au.drop_duplicates(["session_id", "要素"]).merge(gg, on=["session_id", "要素"], how="left")
    assert len(m) == len(au.drop_duplicates(['session_id', '要素'])), len(m)
    print(f"  {s}: 読んだ {len(au)}・結べた {m['止め'].notna().sum()}")
    print("   ", pd.crosstab(m["判定"], m["止め"].fillna("結べない")).to_string().replace("\n", "\n    "))

# ---- 主張 220 の基準
t = pd.read_parquet(f"{OUT}/triples.parquet").drop_duplicates(KEY)
diff = {}
for r in t.itertuples():
    if isinstance(r.rej_cmd, str) and isinstance(r.acc_cmd, str):
        x, y = set(cmd_elements(r.rej_cmd)), set(cmd_elements(r.acc_cmd))
        diff[(r.session_id, r.tool_call_id)] = ([f"旧{e}" for e in x - y], [f"新{e}" for e in y - x])
for f, rc, ac in [("triples_edit_anchor", "removed", "added"), ("interrupt_edits", "removed", "added"), ("interrupt_corrections", "R", "A")]:
    x = pd.read_parquet(f"{OUT}/{f}.parquet")
    for r in x.itertuples():
        R, A = getattr(r, rc), getattr(r, ac)
        R = [] if R is None else list(R)
        A = [] if A is None else list(A)
        diff[(r.session_id, r.tool_call_id)] = ([v if v[0] in "旧新" else f"旧{v}" for v in R], [v if v[0] in "旧新" else f"新{v}" for v in A])
print("\n== 主張 220 の基準:md がある判断で、指した名前 − 同じ対の指さなかった名前(md に出る割合)==")
J2 = D[D.set != "取れた判断 729"].copy()
J2["items_l"] = J2["items"].map(lambda v: [x.strip() for x in re.split(r" (?=[旧新][PSFTID]:)", v) if x.strip()] if isinstance(v, str) else list(v))
for v in VERS:
    rows = []
    for r in J2[J2[v].isin(["md あり・名前あり", "md あり・名前なし"])].itertuples():
        k = (r.session_id, r.tool_call_id)
        if k not in diff:
            continue
        R, A = diff[k]
        hit = set(r.items_l)
        named = {(x[1], ename(x)) for x in hit if ename(x)}
        nn = {n for _, n in named}
        other = {(x[1], ename(x)) for x in R + A if x not in hit and ename(x) and ename(x) not in nn}
        if not named or not other:
            continue
        md = md_ver(v, r.session_id, r.tool_call_id)
        rows.append({"user_id": r.user_id, "p_named": np.mean([inmd(n, md) for _, n in named]), "p_other": np.mean([inmd(n, md) for _, n in other])})
    e = pd.DataFrame(rows)
    print(f"  {v}(n={len(e)}・人 {e.user_id.nunique()}): 指した {e.p_named.mean()*100:.1f}%・指さなかった {e.p_other.mean()*100:.1f}%・差 {ci_diff(e, 'p_named', 'p_other')}")

D.drop(columns=["items"]).assign(names=D.names.map(" ".join)).to_parquet(f"{OUT}/storyB_t2_md_recount.parquet", index=False)
print(f"\n{OUT}/storyB_t2_md_recount.parquet")

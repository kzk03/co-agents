"""主張 195・200「人が名前で指した判断は止めた時点の md にほとんど無い」の基準の水準(2026-12-14 朝、B)。

なぜ
  「78% が md に無い」は、比べる相手が無いと高いか低いか分からない。差の要素はそもそも md に出にくいものかもしれない。
  同じ対の差のうち、人が名前で指さなかった要素(同じ場面・同じ md で、判断ではない要素)を基準にする。
  md が人の判断を前もって書いているなら、指した要素は指さなかった要素より md に出やすいはず。
定義
  判断: 主張 195 の却下 184(triples_judgment_map)と主張 200 の中断 358(interrupt_judgment_map)のうち、止めた時点の md がある(md あり)もの。
  指した要素: 当たった要素(items)の名前(judgment_map.py の ename)。
  指さなかった要素: 同じ対の差(旧にだけ・新にだけある要素)のうち当たっていないものの名前。
     差はコマンドの却下 = cmd_elements(却下案) と cmd_elements(通った案) の対称差、中断のコマンド = interrupt_corrections の R・A、
     編集 = triples_edit_anchor・interrupt_edits の removed・added。
  名前が 3 文字未満・どちらの側にも 1 つも無い判断は除く。
  md に出る: md の本文(session_defs の commit・def_files を git show、judgment_map.py と同じ取り方をコピー)に名前が語として出る。
  比べ: 判断ごとに「指した名前のうち md に出る割合」−「指さなかった名前のうち md に出る割合」。人を単位の bootstrap 2,000 回・seed 0。
  感度: 指さなかった要素から、指した要素と同じ種類(P/S/F/T/I/D)のものだけを使う版。
再現手順
  judgment_map.py・judgment_map_interrupt.py の後に docker compose run --rm -T app python analyses/triples_edit/md_baseline.py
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


def ename(x):
    v = x[1:] if x[0] in "旧新" else x
    body = v[2:].split()
    if not body:
        return None
    n = body[-1].strip()
    return n if len(n.strip("-")) >= 3 else None


# ---- 差(R・A)を対ごとに
t = pd.read_parquet(f"{OUT}/triples.parquet").drop_duplicates(KEY)
diff = {}
for r in t.itertuples():
    if isinstance(r.rej_cmd, str) and isinstance(r.acc_cmd, str):
        a, b = set(cmd_elements(r.rej_cmd)), set(cmd_elements(r.acc_cmd))
        diff[(r.session_id, r.tool_call_id)] = ([f"旧{x}" for x in a - b], [f"新{x}" for x in b - a])
for f, rc, ac in [("triples_edit_anchor", "removed", "added"), ("interrupt_edits", "removed", "added"), ("interrupt_corrections", "R", "A")]:
    x = pd.read_parquet(f"{OUT}/{f}.parquet")
    for r in x.itertuples():
        R, A = getattr(r, rc), getattr(r, ac)
        R = [] if R is None else list(R)
        A = [] if A is None else list(A)
        R = [v if v[0] in "旧新" else f"旧{v}" for v in R]
        A = [v if v[0] in "旧新" else f"新{v}" for v in A]
        diff[(r.session_id, r.tool_call_id)] = (R, A)

a = pd.read_parquet(f"{OUT}/triples_judgment_map.parquet").assign(src="却下")
b = pd.read_parquet(f"{OUT}/interrupt_judgment_map.parquet").assign(src="中断")
d = pd.concat([a[KEY + ["src", "user_id", "repo_id", "kind", "items", "md_state"]], b[KEY + ["src", "user_id", "repo_id", "kind", "items", "md_state"]]],
              ignore_index=True)
d = d[d.md_state.isin(["md あり・名前あり", "md あり・名前なし"])].reset_index(drop=True)
d["items"] = d["items"].map(lambda v: [x.strip() for x in re.split(r" (?=[旧新][PSFTID]:)", v) if x.strip()] if isinstance(v, str) else list(v))
assert all(re.match(r"^[旧新][PSFTID]:", x) for L in d["items"] for x in L)
print(f"md がある判断 {len(d)}(却下 {(d.src == '却下').sum()}・中断 {(d.src == '中断').sum()})")
miss = [k for k in zip(d.session_id, d.tool_call_id) if k not in diff]
print(f"差が引けない判断 {len(miss)}")

# ---- md の本文
sd = pd.read_parquet(f"{OUT}/session_defs.parquet").set_index("session_id")
st = pd.read_csv("data/repos/_status.csv").set_index("repo_id").path.to_dict()
cache = {}


def md_of(sid):
    r = sd.loc[sid]
    key = (r.repo_id, r.commit)
    if key not in cache:
        path, out = st.get(r.repo_id), []
        for f in re.split(r"[,;|\n]\s*", r.def_files if isinstance(r.def_files, str) else ""):
            if f and path and r.commit:
                out.append(subprocess.run(["git", "-C", path, "show", f"{r.commit}:{f}"], capture_output=True, text=True, errors="replace").stdout)
        cache[key] = "\n".join(out).lower()
    return cache[key]


def inmd(n, md):
    return bool(re.search(r"(?<![\w-])" + re.escape(n.lower()) + r"(?![\w-])", md))


rows = []
for r in d.itertuples():
    k = (r.session_id, r.tool_call_id)
    if k not in diff:
        continue
    R, A = diff[k]
    hit = set(r.items)
    named = {(x[1], ename(x)) for x in hit if ename(x)}
    nn = {n for _, n in named}
    other = {(x[1], ename(x)) for x in R + A if x not in hit and ename(x) and ename(x) not in nn}
    if not named or not other:
        continue
    md = md_of(r.session_id)
    types = {t for t, _ in named}
    same = {o for o in other if o[0] in types}
    rows.append({"src": r.src, "user_id": r.user_id, "kind": r.kind,
                 "p_named": np.mean([inmd(n, md) for _, n in named]), "p_other": np.mean([inmd(n, md) for _, n in other]),
                 "p_same": np.mean([inmd(n, md) for _, n in same]) if same else np.nan,
                 "n_named": len(named), "n_other": len(other)})
e = pd.DataFrame(rows)
print(f"比べられる判断 {len(e)}(人 {e.user_id.nunique()})・指した名前 中央 {e.n_named.median():.0f}・指さなかった名前 中央 {e.n_other.median():.0f}")
rng = np.random.default_rng(0)


def boot(df, f):
    us = df.user_id.unique()
    U = {u: df[df.user_id == u] for u in us}
    v = [f(pd.concat([U[u] for u in rng.choice(us, len(us))])) for _ in range(2000)]
    return f"{f(df)*100:+.1f}pt [{np.percentile(v, 2.5)*100:+.1f}, {np.percentile(v, 97.5)*100:+.1f}]"


for lab, g in [("全体", e), ("却下", e[e.src == "却下"]), ("中断", e[e.src == "中断"]), ("コマンド", e[e.kind == "command"]), ("編集", e[e.kind == "file_edit"])]:
    print(f"{lab}(n={len(g)}): 指した {g.p_named.mean()*100:.1f}%・指さなかった {g.p_other.mean()*100:.1f}%・差 {boot(g, lambda x: (x.p_named - x.p_other).mean())}")
s = e.dropna(subset=["p_same"])
print(f"同じ種類だけ(n={len(s)}): 指した {s.p_named.mean()*100:.1f}%・同じ種類の指さなかった {s.p_same.mean()*100:.1f}%・差 {boot(s, lambda x: (x.p_named - x.p_same).mean())}")

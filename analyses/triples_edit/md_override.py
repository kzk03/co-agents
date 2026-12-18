"""md に書かれた方針にエージェントが従い、それを人が止めた場面を集める(2026-12-14 夜、B)。

なぜ
  主張 200 の読みで、md と逆の止めが 4 件見つかった(md「developer-centric な例は使わない」を人が外させた 等)。
  人の役割として「書かれた方針をその場で外す判断」があるなら、それは md に書くだけでは置き換えられない。
  突き合わせで取れた判断の中だけでなく、却下・中断の対の全体から、同じ形の場面を規則で集めて数と中身を見る。

定義
  対象: 却下のコマンドの対 485(triples_judgment_sort)・却下の編集の対 190(triples_edit_anchor)・
        中断のコマンドの対(interrupt_corrections の has_C で差あり)・中断の編集の対(interrupt_edits の同じファイル・差あり)。
  旧の要素 = 却下された案・中断された案にだけある要素(人が止めた側)。名前は judgment_map.py と同じ。
  md の方針の行 = 止めたセッションの開始時の md の行のうち、方針の語(always・never・must・should・use・prefer・do not・don't・
        required・mandatory・only・instead・必ず・しない・使う・禁止)を含む行。
  候補 = 旧の要素の名前が、md の方針の行に語として出る(3 人以上の対で出るありふれた名前は除く)。
  確かめ: 候補を 20 件(seed 0)読み、「エージェントの止められた案が md の方針に従っていて、人がそれを外させた」ものを数える。
  比べ: 新の要素(人が止めた後に通った側)で同じ数え方をした割合(偶然 md の方針の行に名前が出る水準の目安)。

出力
  data/derived/md_override.parquet・audit_samples/md_override.tsv
再現手順
  docker compose run --rm -T app python analyses/triples_edit/md_override.py   (数分、git show を使う)
"""
import re
import subprocess

import numpy as np
import pandas as pd

OUT = "data/derived"
RULE = re.compile(r"(?i)\b(always|never|must|should|use|prefer|do not|don'?t|required|mandatory|only|instead)\b|必ず|しない|使う|禁止|使わ")

# ---- 対
s = pd.read_parquet(f"{OUT}/triples_judgment_sort.parquet")
A1 = pd.DataFrame({"src": "却下", "kind": "command", "session_id": s.session_id, "user_id": s.user_id, "repo_id": s.repo_id,
                   "reason": s.norm_reason, "R": s.R.map(list), "A": s.A.map(list)})
e = pd.read_parquet(f"{OUT}/triples_edit_anchor.parquet")
A2 = pd.DataFrame({"src": "却下", "kind": "file_edit", "session_id": e.session_id, "user_id": e.user_id, "repo_id": e.repo_id,
                   "reason": e.reason, "R": e.removed.map(list), "A": e.added.map(list)})
ic = pd.read_parquet(f"{OUT}/interrupt_corrections.parquet")
ic = ic[ic.has_C & (ic.R.map(len) + ic.A.map(len) > 0)]
A3 = pd.DataFrame({"src": "中断", "kind": "command", "session_id": ic.session_id, "user_id": ic.user_id, "repo_id": ic.repo_id,
                   "reason": ic.norm_reason, "R": ic.R.map(list), "A": ic.A.map(list)})
ie = pd.read_parquet(f"{OUT}/interrupt_edits.parquet")
ie = ie[ie.same_file & ie.has_diff]
A4 = pd.DataFrame({"src": "中断", "kind": "file_edit", "session_id": ie.session_id, "user_id": ie.user_id, "repo_id": ie.repo_id,
                   "reason": ie.reason, "R": ie.removed.map(list), "A": ie.added.map(list)})
d = pd.concat([A1, A2, A3, A4], ignore_index=True)
print(f"対 {len(d)}・人 {d.user_id.nunique()}")


def ename(v):
    body = v[2:].split()
    if not body:
        return None
    n = body[-1].strip().lower()
    return n if len(n.strip("-")) >= 3 else None


d["nR"] = d.R.map(lambda L: sorted({n for n in map(ename, L) if n}))
d["nA"] = d.A.map(lambda L: sorted({n for n in map(ename, L) if n}))
u = pd.concat([d[["user_id", "nR"]].rename(columns={"nR": "n"}), d[["user_id", "nA"]].rename(columns={"nA": "n"})]).explode("n").dropna()
common = set(u.groupby("n").user_id.nunique().loc[lambda x: x >= 3].index)
print(f"ありふれた名前(3 人以上) {len(common)}")

# ---- md
SD = pd.read_parquet(f"{OUT}/session_defs.parquet").set_index("session_id")
st = pd.read_csv("data/repos/_status.csv").set_index("repo_id").path.to_dict()
cache = {}


def rule_lines(sid):
    if sid not in SD.index:
        return None
    r = SD.loc[sid]
    if not r.n_def or pd.isna(r.n_def):
        return []
    key = (r.repo_id, r.commit)
    if key not in cache:
        path, out = st.get(r.repo_id), []
        for f in re.split(r"[,;|\n]\s*", r.def_files if isinstance(r.def_files, str) else ""):
            if f and path and r.commit:
                out.append(subprocess.run(["git", "-C", path, "show", f"{r.commit}:{f}"], capture_output=True, text=True,
                                          errors="replace").stdout)
        cache[key] = [L.strip() for L in "\n".join(out).split("\n") if RULE.search(L)]
    return cache[key]


def hits(lines, names):
    out = []
    for n in names:
        if n in common:
            continue
        pat = re.compile(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])")
        out += [(n, L[:220]) for L in lines if pat.search(L.lower())]
    return out


rows = []
for r in d.itertuples():
    L = rule_lines(r.session_id)
    if L is None:
        rows.append((None, [], []))
        continue
    rows.append((bool(L), hits(L, r.nR), hits(L, r.nA)))
d["md_rules"] = [x[0] for x in rows]
d["hitR"] = [x[1] for x in rows]
d["hitA"] = [x[2] for x in rows]
k = d[d.md_rules == True].copy()  # noqa: E712
k["candR"] = k.hitR.map(len) > 0
k["candA"] = k.hitA.map(len) > 0
print(f"md に方針の行がある対 {len(k)}(人 {k.user_id.nunique()})・md 不明 {d.md_rules.isna().sum()}")
rng = np.random.default_rng(0)


def ci(df, col, B=2000):
    us = df.user_id.unique()
    G = {x: df.loc[df.user_id == x, col].values.astype(float) for x in us}
    v = [np.concatenate([G[x] for x in rng.choice(us, len(us))]).mean() for _ in range(B)]
    return f"{df[col].mean()*100:.1f}% [{np.percentile(v, 2.5)*100:.1f}, {np.percentile(v, 97.5)*100:.1f}]"


print(f"  止めた側(旧)の名前が md の方針の行に出る: {k.candR.sum()}({ci(k, 'candR')})・人 {k[k.candR].user_id.nunique()}")
print(f"  通った側(新)の名前が md の方針の行に出る: {k.candA.sum()}({ci(k, 'candA')})")
print(pd.crosstab([k.src, k.kind], k.candR).to_string())
d.drop(columns=["R", "A"]).assign(hitR=d.hitR.map(str), hitA=d.hitA.map(str)).to_parquet(f"{OUT}/md_override.parquet", index=False)
c = k[k.candR].sample(min(20, k.candR.sum()), random_state=0)
c.assign(reason=c.reason.fillna("").map(lambda t: " ".join(str(t).split())[:220]),
         md_の方針の行=c.hitR.map(lambda H: " ⏎ ".join(f"[{n}] {L}" for n, L in H[:3])[:500]),
         旧=c.R.map(lambda L: " ".join(L[:6])[:150]), 新=c.A.map(lambda L: " ".join(L[:6])[:150]), 判定="")[
    ["src", "kind", "session_id", "user_id", "reason", "旧", "新", "md_の方針の行", "判定"]].to_csv(
    f"{OUT}/audit_samples/md_override.tsv", sep="\t", index=False)
print(f"\n読む用 {len(c)} 件")

"""判断の地図を中断の直しで確かめる(2026-12-14 夜、B)。

なぜ
  主張 195「人が名前で指した判断の大半は、止めた時点の md に名前すら無い(78.8%)」は却下の対だけで測った。
  却下と別の印である中断(人がエージェントを止めて言い直した)で取れた判断でも同じかを見る。

定義
  対象: コマンドの中断 = interrupt_corrections.parquet(A)の has_C かつ anchor あり(190)。
        編集の中断 = interrupt_edits.parquet(B)の same_file・has_diff・stage12 > 0(168)。
  軸 3(md)・軸 1(種類・側)は judgment_map.py と同じ。md は中断のあったセッションの開始時の定義ファイル。
  軸 2(言葉の役割)は judgment_completion.py の role の規則をここにコピーして発話に当てた。
  区間は人を単位の bootstrap 2,000 回・seed 0。却下(主張 195)の値と並べ、差も同じ bootstrap で出す。
  名前があった判断は md の該当行を書き出して読む(判断が書かれているか)。

出力
  data/derived/interrupt_judgment_map.parquet・audit_samples/interrupt_judgment_map_md.tsv

再現手順
  docker compose run --rm -T app python analyses/triples/interrupt_corrections.py   (前提、A)
  docker compose run --rm -T app python analyses/triples_edit/interrupt_edits.py
  docker compose run --rm -T app python analyses/triples_edit/judgment_map.py
  docker compose run --rm -T app python analyses/triples_edit/judgment_map_interrupt.py
"""
import re
import subprocess

import numpy as np
import pandas as pd

OUT = "data/derived"
# ---- 役割(judgment_completion.py からコピー)
PERMIT = re.compile(r"(?i)^\s*(ok(ay)?|yes|yep|y|sure|continue|go ahead|proceed|please (go ahead|continue|proceed)|"
                    r"lgtm|done|go|do it|carry on|keep going|はい|ok\s*進めて|進めて|続けて|お願いします|いいよ)[\s.!。]*$")
DIRECT = re.compile(r"(?i)\b(don'?t|do not|never|instead|use|switch|only|just|remove|add|keep|skip|revert|rename|move|"
                    r"should|must|stop|wait|rather|change|replace|put|let'?s|we need|i want|no\b|not\b|avoid|undo)"
                    r"|ではなく|使って|使わ|して|しないで|やめ|戻して|変えて|消して|追加|削除")
QUESTION = re.compile(r"(?i)[?？]\s*$|^\s*(why|what|how|is|are|does|do you|did|can you explain|explain|where|which|"
                      r"isn'?t|aren'?t|should we)\b|なぜ|なんで|何|どう|ですか|ますか")


def role(x):
    x = (x or "").strip()
    if not x:
        return "空"
    if len(x.split()) <= 5 and PERMIT.search(x):
        return "許可・続行"
    if DIRECT.search(x):
        return "中身を言う"
    if QUESTION.search(x):
        return "理解を求める"
    return "根拠を言う"


# ---- 対象
ic = pd.read_parquet(f"{OUT}/interrupt_corrections.parquet")
ic = ic[ic.has_C & ic.anchor.map(len).gt(0)].copy()
ic["items"] = ic.anchor.map(list)
ic["kind"] = "command"
ie = pd.read_parquet(f"{OUT}/interrupt_edits.parquet")
ie = ie[ie.same_file & ie.has_diff & (ie.stage12 > 0)].copy()
ie["items"] = ie.anchor12.map(list)
ie["kind"] = "file_edit"
ic = ic.rename(columns={"norm_reason": "reason"})
cols = ["session_id", "tool_call_id", "user_id", "repo_id", "ts", "kind", "items", "reason"]
d = pd.concat([ic[cols], ie[cols]], ignore_index=True)
assert all(re.match(r"^[旧新][PSFTID]:", x) for L in d["items"] for x in L)
print(f"中断で取れた判断 {len(d)}(コマンド {(d.kind == 'command').sum()}・編集 {(d.kind == 'file_edit').sum()})・人 {d.user_id.nunique()}")
d["role"] = d.reason.map(role)
TYPE = {"P": "道具", "S": "サブコマンド", "F": "フラグ", "T": "対象", "I": "識別子", "D": "ファイル"}
d["types"] = d["items"].map(lambda L: sorted({TYPE[x[1]] for x in L}))
d["side"] = d["items"].map(lambda L: "両方" if {x[0] for x in L} == {"旧", "新"} else ("旧だけ" if L[0][0] == "旧" else "新だけ"))


def ename(x):
    body = x[3:].split()
    if not body:
        return None
    n = body[-1].strip()
    return n if len(n.strip("-")) >= 3 else None


d["names"] = d["items"].map(lambda L: sorted({n for n in map(ename, L) if n}))

# ---- md(judgment_map.py と同じ取り方)
SD = pd.read_parquet(f"{OUT}/session_defs.parquet").set_index("session_id")
st = pd.read_csv("data/repos/_status.csv").set_index("repo_id").path.to_dict()
cache = {}


def md_of(sid):
    if sid not in SD.index:
        return None
    r = SD.loc[sid]
    if not r.n_def or pd.isna(r.n_def):
        return ""
    key = (r.repo_id, r.commit)
    if key not in cache:
        path, out = st.get(r.repo_id), []
        for f in re.split(r"[,;|\n]\s*", r.def_files if isinstance(r.def_files, str) else ""):
            if f and path and r.commit:
                out.append(subprocess.run(["git", "-C", path, "show", f"{r.commit}:{f}"], capture_output=True, text=True,
                                          errors="replace").stdout)
        cache[key] = "\n".join(out)
    return cache[key]


def lines_with(text, names):
    return [L.strip()[:200] for L in (text or "").split("\n")
            if any(re.search(r"(?<![\w-])" + re.escape(n.lower()) + r"(?![\w-])", L.lower()) for n in names)]


st_, ln_ = [], []
for r in d.itertuples():
    md0 = md_of(r.session_id)
    if md0 is None:
        st_.append("分からない"), ln_.append([])
    elif md0 == "":
        st_.append("md なし"), ln_.append([])
    else:
        L = lines_with(md0, r.names)
        st_.append("md あり・名前あり" if L else "md あり・名前なし"), ln_.append(L[:5])
d["md_state"], d["md_lines"] = st_, ln_
d["md_absent"] = d.md_state.isin(["md なし", "md あり・名前なし"])

rng = np.random.default_rng(0)


def ci(df, col, B=2000):
    df = df[df.md_state != "分からない"]
    us = df.user_id.unique()
    G = {u: df.loc[df.user_id == u, col].values.astype(float) for u in us}
    v = [np.concatenate([G[u] for u in rng.choice(us, len(us))]).mean() for _ in range(B)]
    return f"{df[col].mean()*100:.1f}% [{np.percentile(v, 2.5)*100:.1f}, {np.percentile(v, 97.5)*100:.1f}](n={len(df)}・人 {len(us)})"


print("\n== 軸 3: 中断の時点の md ==")
print(pd.crosstab(d.md_state, d.kind, margins=True).to_string())
print(f"\n  md に無かった判断の割合: 全体 {ci(d, 'md_absent')}")
for k in ["command", "file_edit"]:
    print(f"    {k}: {ci(d[d.kind == k], 'md_absent')}")
print(f"  md がある中断だけ: {ci(d[d.md_state != 'md なし'], 'md_absent')}")

# 却下(主張 195)と並べる。人を単位に両方を同じ bootstrap で引く
m = pd.read_parquet(f"{OUT}/triples_judgment_map.parquet")
m = m[m.md_state != "分からない"]
a = pd.concat([m[["user_id", "md_absent"]].assign(src="却下"), d[d.md_state != "分からない"][["user_id", "md_absent"]].assign(src="中断")])
us = a.user_id.unique()
G = {u: g for u, g in a.groupby("user_id")}
diff = []
for _ in range(2000):
    b = pd.concat([G[u] for u in rng.choice(us, len(us))])
    diff.append(b[b.src == "中断"].md_absent.mean() - b[b.src == "却下"].md_absent.mean())
obs = d[d.md_state != "分からない"].md_absent.mean() - m.md_absent.mean()
print(f"  却下 {m.md_absent.mean()*100:.1f}%(n={len(m)})との差 中断 − 却下 {obs*100:+.1f}pt "
      f"[{np.nanpercentile(diff, 2.5)*100:+.1f}, {np.nanpercentile(diff, 97.5)*100:+.1f}]")

print("\n== 軸 1・2 ==")
x = d.explode("types").reset_index(drop=True)
print(pd.crosstab(x.types, x.side, margins=True).to_string())
print(pd.crosstab(d.role, d.kind, margins=True).to_string())

d.drop(columns=["md_lines"]).assign(items=d["items"].map(" ".join), types=d.types.map(" ".join), names=d.names.map(" ".join)).to_parquet(
    f"{OUT}/interrupt_judgment_map.parquet", index=False)
w = d[d.md_state == "md あり・名前あり"]
w.assign(発話=w.reason.map(lambda s: " ".join(str(s).split())[:200]), 要素=w["items"].map(" ".join),
         md_の行=w.md_lines.map(lambda L: " ⏎ ".join(L)[:400]), 判定="")[["session_id", "kind", "role", "発話", "要素", "md_の行", "判定"]].to_csv(
    f"{OUT}/audit_samples/interrupt_judgment_map_md.tsv", sep="\t", index=False)
print(f"\n名前あり {len(w)} を audit_samples/interrupt_judgment_map_md.tsv に")

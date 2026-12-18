"""T2-3・T2-4 判断の型を 200 件で見る/前もって書けそうな判断か(2026-12-15、トラック 2)。

背景: 主張 223 の型の分け(E 69% など)は 100 件(seed 0)を 1 回読んだだけ。RQ3 で「md に無い」と言うとき、
  「書けるのに書いていない」と「そもそも前もって書けない」を分けていない。
何をしたか:
  T2-3: dump.py の新しい 100(seed 202)を、前の 100(judgment_kinds.py)と同じ基準で読んだ(Claude 1 人):
    当たり(出た要素のどれかが人の判断の対象か)・種類(Kruchten: E 誰が・どの道具・どこで・どの順で / P 規則・品質 / X 何を作る・消す・名づける)・
    E の下位(t 道具・方法 / w 場所・環境 / o 順序・時機 / s 範囲 / h 人がやる / k その他)・役割(中身・根拠・理解を求める・許可)。
    前の 100 の判定は judgment_kinds.py の文字列をそのまま読む(書き直さない)。割合は当たった対で、人単位 bootstrap 2,000・seed 0。
    層:却下/中断、名前がそのリポジトリの判断にしか出ないか(主張 228 と同じ:指した名前のすべてが、729 対の中で 1 本のリポジトリの判断にしか出ない)。
  T2-4: 200 件すべてに「前もって書けるか」を付けた:W = 同じ種類の場面が来れば同じ判断になり、規則・事実の文として前もって書ける
    (例: use bun、ssh sandman、commit は一行で、テストを足してから)/ L = その場の状態・その作業の中身による(例: この PR を閉じる、このブランチ名)。
    書けそうな判断の手がかりとして、同じリポジトリの後のセッション(止めた時刻より後、別のセッション)の 729 対の中に、同じ名前を指した判断がまた出るかを機械で数える。
    W のうち止めた時点の md・md 以外に名前が出る割合(T2-1 の止めの md、T2-2 の段)。
データ: data/derived/triples_judgments_all.parquet・storyB_t2_elsewhere.parquet、audit_samples/storyB_t2_kinds_{new,old}100.tsv、analyses/triples_spec/judgment_kinds.py(前の判定)
出力: data/derived/storyB_t2_kinds.csv(200 件と判定)・標準出力
再現: docker compose run --rm -T app python analyses/storyB_t2_kinds/dump.py → docker compose run --rm -T app python analyses/storyB_t2_kinds/kinds.py
"""
import ast
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/storyB_t2_md_at_start")
from pairs import load_pairs  # noqa: E402

OUT = "data/derived"
# ---- 前の 100 の判定(judgment_kinds.py から読む)
src = open("analyses/triples_spec/judgment_kinds.py").read()
Ls = re.search(r'L = """(.*?)"""', src, re.S).group(1)
old_lab = pd.DataFrame([x.split() for x in Ls.replace("\n", "").split("|")], columns=["i", "ok", "K", "role"]).astype({"i": int, "ok": int})
sub_txt = re.search(r'for c, I in (\{.*?\})\.items\(\)', src, re.S).group(1)
old_sub = {i: c for c, I in ast.literal_eval(sub_txt).items() for i in I}
old_lab["SUB"] = old_lab.i.map(old_sub)

# ---- 新しい 100 の判定(i 当たり 種類 下位 役割)
NEW = """0 1 P - 中|1 1 E w 理|2 1 E t 中|3 1 E w 根|4 0 X - 中|5 1 E t 中|6 0 E - 根|7 1 E o 理|8 1 X - 根|9 1 E s 中|
10 0 E - 根|11 1 E t 中|12 1 E o 中|13 1 X - 根|14 1 E t 中|15 0 P - 根|16 1 E h 根|17 1 E t 理|18 1 E w 中|19 1 E t 中|
20 1 E w 中|21 1 E o 中|22 1 E t 中|23 0 X - 中|24 1 X - 中|25 1 E h 中|26 1 E s 中|27 1 E w 中|28 1 E t 中|29 1 E s 許|
30 0 E - 理|31 1 X - 中|32 1 E t 中|33 1 E o 中|34 1 E t 中|35 1 E t 根|36 1 E s 中|37 1 E t 中|38 0 E - 中|39 1 X - 中|
40 1 E w 中|41 1 E s 中|42 1 E o 許|43 1 E w 根|44 1 P - 中|45 1 E w 中|46 1 X - 中|47 1 E t 中|48 1 E s 中|49 1 E t 中|
50 1 E t 中|51 1 X - 中|52 0 X - 中|53 1 E t 中|54 1 E o 中|55 1 E t 理|56 0 X - 根|57 1 P - 中|58 1 X - 中|59 1 E o 中|
60 1 E t 中|61 1 E t 中|62 1 X - 中|63 0 X - 中|64 1 P - 中|65 1 E w 中|66 1 E o 許|67 1 E w 中|68 0 E - 根|69 1 E o 中|
70 0 E - 理|71 1 E s 中|72 1 E o 中|73 0 X - 理|74 1 E w 中|75 0 X - 中|76 1 E h 根|77 1 E o 中|78 1 E w 中|79 1 X - 中|
80 1 X - 根|81 1 E s 中|82 1 E o 中|83 1 E h 中|84 1 E h 根|85 1 E t 中|86 1 E s 中|87 1 X - 中|88 1 E h 根|89 1 X - 中|
90 0 E - 中|91 1 E w 中|92 1 E t 理|93 1 E w 中|94 1 X - 中|95 1 E h 中|96 1 E o 中|97 0 E - 中|98 1 E o 中|99 1 E t 中"""
new_lab = pd.DataFrame([x.split() for x in NEW.replace("\n", "").split("|")], columns=["i", "ok", "K", "SUB", "role"]).astype({"i": int, "ok": int})
new_lab["SUB"] = new_lab.SUB.replace("-", None)
assert len(new_lab) == 100 and (new_lab.i.values == np.arange(100)).all()
assert ((new_lab.K == "E") & (new_lab.ok == 1)).sum() == new_lab.SUB.notna().sum()

# ---- T2-4 前もって書けるか(W の番号。ほかは L)
W_NEW = {0, 2, 3, 7, 12, 13, 16, 18, 22, 23, 26, 27, 33, 34, 37, 39, 40, 41, 43, 44, 49, 50, 52, 53, 57, 60, 64, 65, 67, 74, 77, 78, 85, 93, 96, 98, 99}
W_OLD = {1, 3, 4, 5, 15, 17, 18, 19, 22, 24, 26, 29, 30, 31, 34, 35, 38, 39, 41, 48, 49, 51, 52, 54, 57, 61, 69, 76, 83, 86, 88, 91, 97}
new_lab["W"] = new_lab.i.isin(W_NEW)
old_lab["W"] = old_lab.i.isin(W_OLD)

P = load_pairs()
oldd = pd.read_csv(f"{OUT}/audit_samples/storyB_t2_kinds_old100.tsv", sep="\t")
newd = pd.read_csv(f"{OUT}/audit_samples/storyB_t2_kinds_new100.tsv", sep="\t")
z0 = P.sample(100, random_state=0).reset_index(drop=True)
assert (z0.pid.values == oldd.pid.values).all()
A = pd.concat([oldd.assign(set="前の 100", **old_lab.drop(columns="i").to_dict("list")),
               newd.assign(set="新しい 100", **new_lab.drop(columns="i").to_dict("list"))], ignore_index=True)
assert not A.pid.duplicated().any()
A = A.merge(P[["pid", "repo_id", "ts", "an"]], on="pid", how="left")
A["stop"] = np.where(A.source.str.startswith("却下"), "却下", "中断")


def ename(x):
    body = x[1:][2:].split()
    if not body:
        return None
    n = body[-1].strip()
    return n.lower() if len(n.strip("-")) >= 3 else None


P["names"] = P.an.map(lambda L: {n for n in map(ename, L) if n})
nrepo = {}
for r in P.itertuples():
    for n in r.names:
        nrepo.setdefault(n, set()).add(r.repo_id)
P["only_here"] = P.names.map(lambda S: bool(S) and all(len(nrepo[n]) == 1 for n in S))
# 同じリポジトリの後のセッションで同じ名前の判断がまた出るか
P["ts"] = pd.to_datetime(P.ts, utc=True)
again = []
for r in P.itertuples():
    q = P[(P.repo_id == r.repo_id) & (P.session_id != r.session_id) & (P.ts > r.ts)]
    again.append(bool(r.names) and any(r.names & s for s in q.names))
P["again"] = again
P["later_any"] = [((P.repo_id == r.repo_id) & (P.session_id != r.session_id) & (P.ts > r.ts)).any() for r in P.itertuples()]
A = A.merge(P[["pid", "only_here", "again", "later_any"]], on="pid", how="left")
E2 = pd.read_parquet(f"{OUT}/storyB_t2_elsewhere.parquet")[["pid", "level"]]
A = A.merge(E2, on="pid", how="left")
assert len(A) == 200

rng = np.random.default_rng(0)


def ci(df, f, B=2000):
    us = df.user_id.unique()
    G = {u: df[df.user_id == u] for u in us}
    v = [f(pd.concat([G[u] for u in rng.choice(us, len(us))])) for _ in range(B)]
    return f"{f(df)*100:.1f}% [{np.nanpercentile(v, 2.5)*100:.1f}, {np.nanpercentile(v, 97.5)*100:.1f}]"


def ci_d(a, b, f, B=2000):
    ua, ub = a.user_id.unique(), b.user_id.unique()
    Ga, Gb = {u: a[a.user_id == u] for u in ua}, {u: b[b.user_id == u] for u in ub}
    v = [f(pd.concat([Ga[u] for u in rng.choice(ua, len(ua))])) - f(pd.concat([Gb[u] for u in rng.choice(ub, len(ub))])) for _ in range(B)]
    return f"{(f(a) - f(b))*100:+.1f}pt [{np.percentile(v, 2.5)*100:+.1f}, {np.percentile(v, 97.5)*100:+.1f}]"


print("== T2-3 判断の型 ==")
for s, g in [("前の 100", A[A.set == "前の 100"]), ("新しい 100", A[A.set == "新しい 100"]), ("200", A)]:
    h = g[g.ok == 1]
    print(f"{s}: 人 {g.user_id.nunique()}・当たり {len(h)}/{len(g)}・" + "・".join(f"{k} {ci(h, lambda x, k=k: (x.K == k).mean())}" for k in "EPX"))
    e = h[h.K == "E"]
    print("    E の下位: " + "・".join(f"{k} {v}({v/len(e)*100:.0f}%)" for k, v in e.SUB.value_counts().items()) +
          "  役割: " + "・".join(f"{k} {v}" for k, v in h.role.value_counts().items()))
hn, ho = A[(A.set == "新しい 100") & (A.ok == 1)], A[(A.set == "前の 100") & (A.ok == 1)]
for k in "EPX":
    print(f"  新 − 前 {k}: {ci_d(hn, ho, lambda x, k=k: (x.K == k).mean())}")
H = A[A.ok == 1]
print("\n層(200 件の当たった対):")
for col, vals in [("stop", ["却下", "中断"]), ("only_here", [True, False])]:
    for v in vals:
        g = H[H[col] == v]
        print(f"  {col}={v}(n={len(g)}・人 {g.user_id.nunique()}): " + "・".join(f"{k} {(g.K == k).mean()*100:.0f}%" for k in "EPX"))
    a, b = H[H[col] == vals[0]], H[H[col] == vals[1]]
    print(f"    E の差 {vals[0]} − {vals[1]}: {ci_d(a, b, lambda x: (x.K == 'E').mean())}")

print("\n== T2-4 前もって書けるか ==")
print(f"当たった 200 中 {len(H)}: 書ける W {ci(H, lambda x: x.W.mean())}(前の 100 {ho.W.mean()*100:.0f}%・新しい 100 {hn.W.mean()*100:.0f}%)")
for k in "EPX":
    g = H[H.K == k]
    print(f"  {k}(n={len(g)}): W {g.W.mean()*100:.0f}%")
e = H[H.K == "E"]
print("  E の下位ごとの W: " + "・".join(f"{k} {g.W.mean()*100:.0f}%(n={len(g)})" for k, g in e.groupby("SUB")))
print(f"  却下 W {H[H.stop == '却下'].W.mean()*100:.0f}%・中断 W {H[H.stop == '中断'].W.mean()*100:.0f}%")
L2 = H[H.later_any]
print(f"\n後のセッションがある {len(L2)}(人 {L2.user_id.nunique()}): 同じ名前の判断がまた出る W {L2[L2.W].again.mean()*100:.1f}%(n={L2.W.sum()})・L {L2[~L2.W].again.mean()*100:.1f}%(n={(~L2.W).sum()})"
      f"・差 {ci_d(L2[L2.W], L2[~L2.W], lambda x: x.again.mean())}")
Pl = P[P.later_any]
print(f"  参考 729 対全体で後のセッションがある {len(Pl)}: また出る {Pl.again.mean()*100:.1f}%(人 {Pl.user_id.nunique()})")
print("\nW の置き場所の段(T2-2、名前が出るか):")
for w, g in H.groupby("W"):
    print(f"  {'W' if w else 'L'}(n={len(g)}): " + "・".join(f"{k} {v}" for k, v in g.level.fillna('commit なし').value_counts().items()))
A.drop(columns=["an"]).to_csv(f"{OUT}/storyB_t2_kinds.csv", index=False)
print(f"\n{OUT}/storyB_t2_kinds.csv")

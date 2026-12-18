"""git の操作を指した判断の向きは、人どうしでそろうか(2026-12-14 午後、A)。

背景: 主張 228 で、複数のリポジトリで横断的に指される名前は git の操作(commit・push・add・branch)に偏っていた。
     横断的な規則(md の配布)にできるなら、向きが人どうしでそろうはず。向きの規則(polarity.py)は側だけを超えない(主張 198)ので、読んで付ける。
何をしたか: triples_judgments_all のうち、人が指した要素に git のサブコマンドを含む 133 判断(65 人・68 リポジトリ。_dump_git_dir.py)を Claude が全部読み、
     主な操作ごとに向きを付けた(下の LAB。1 判断に 2 操作あれば両方)。
       する = 今やれ(push it・just commit) / しない = やるな・人がやる(I'll push・do not commit) / 順序 = 先に・後で(commit first・pull first)
       やり方 = どのファイル・メッセージ・ブランチ・フラグで(remove co-authored by・commit the gitignore too) / 話題だけ = その操作の判断ではない(add を別の意味で使う・質問)
     操作ごとに、向きの内訳・人数、「する」と「しない」の両方を言った人の数を出す。
使ったデータ: data/derived/audit_samples/git_direction.tsv(_dump_git_dir.py の出力)
出力: data/derived/git_direction.csv
再現: docker compose run --rm -T app python analyses/repo_groups/_dump_git_dir.py → docker compose run --rm -T app python analyses/repo_groups/git_direction.py
限界: 読み手は Claude 1 人。言葉の短い判断は文脈を見ずに付けた。
"""
import pandas as pd

D, N, O, H, Q = "する", "しない", "順序", "やり方", "話題だけ"
LAB = {0: [("checkout", N)], 1: [("commit", D)], 2: [("merge", N)], 3: [("add", Q)], 4: [("branch", H)], 5: [("branch", O)], 6: [("commit", H)],
       7: [("branch", D)], 8: [("push", D)], 9: [("branch", Q)], 10: [("push", D)], 11: [("push", D)], 12: [("commit", H)], 13: [("config", H)],
       14: [("add", H)], 15: [("commit", D), ("push", D)], 16: [("add", Q)], 17: [("branch", H)], 18: [("commit", H)], 19: [("commit", H)],
       20: [("commit", D), ("push", D)], 21: [("commit", D), ("push", D)], 22: [("merge", D)], 23: [("commit", D)], 24: [("commit", H)],
       25: [("commit", H)], 26: [("stash", D)], 27: [("tag", N)], 28: [("add", H)], 29: [("commit", O), ("push", O)], 30: [("add", D), ("commit", D)],
       31: [("commit", D), ("push", D)], 32: [("commit", Q)], 33: [("commit", Q)], 34: [("merge", D)], 35: [("stash", H)], 36: [("worktree", D)],
       37: [("commit", D)], 38: [("commit", D)], 39: [("commit", D)], 40: [("commit", D)], 41: [("commit", H)], 42: [("stash", N)], 43: [("commit", N)],
       44: [("commit", H)], 45: [("add", Q)], 46: [("add", Q)], 47: [("add", H)], 48: [("branch", D)], 49: [("branch", Q)], 50: [("branch", D)],
       51: [("commit", D)], 52: [("add", H)], 53: [("add", Q)], 54: [("merge", N)], 55: [("commit", O)], 56: [("worktree", D)], 57: [("commit", H)],
       58: [("commit", D)], 59: [("commit", D), ("push", N)], 60: [("commit", H)], 61: [("branch", D)], 62: [("branch", H)], 63: [("rebase", Q)],
       64: [("rebase", H)], 65: [("commit", H)], 66: [("branch", O)], 67: [("commit", Q)], 68: [("commit", D), ("push", D)], 69: [("add", Q)],
       70: [("checkout", D)], 71: [("add", Q)], 72: [("diff", D)], 73: [("push", D)], 74: [("branch", H)], 75: [("stash", D)], 76: [("add", Q)],
       77: [("commit", D), ("push", D)], 78: [("pull", D)], 79: [("branch", Q)], 80: [("commit", H)], 81: [("log", D)], 82: [("add", Q)],
       83: [("diff", D)], 84: [("worktree", Q)], 85: [("tag", D)], 86: [("add", Q)], 87: [("fetch", O)], 88: [("branch", H)], 89: [("rebase", H)],
       90: [("fetch", O), ("merge", O)], 91: [("commit", D)], 92: [("pull", O)], 93: [("commit", H)], 94: [("commit", D)], 95: [("add", Q)],
       96: [("push", H)], 97: [("branch", D)], 98: [("add", Q)], 99: [("branch", H)], 100: [("commit", D)], 101: [("pull", O)], 102: [("commit", D), ("push", N)],
       103: [("pull", O)], 104: [("branch", Q)], 105: [("branch", O)], 106: [("worktree", Q)], 107: [("worktree", D)], 108: [("add", Q)], 109: [("remote", Q)],
       110: [("check-ignore", Q)], 111: [("push", N)], 112: [("commit", N), ("push", N)], 113: [("merge", N)], 114: [("push", Q)], 115: [("commit", Q)],
       116: [("commit", D)], 117: [("commit", D)], 118: [("commit", D)], 119: [("stash", N)], 120: [("commit", N)], 121: [("add", Q)], 122: [("add", Q)],
       123: [("merge", O)], 124: [("commit", O)], 125: [("commit", N)], 126: [("push", N)], 127: [("push", O)], 128: [("commit", Q)], 129: [("push", D)],
       130: [("commit", H)], 131: [("commit", N)], 132: [("commit", D)]}

d = pd.read_csv("data/derived/audit_samples/git_direction.tsv", sep="\t")
assert set(LAB) == set(range(len(d)))
d["dir"] = [";".join(f"{o}:{v}" for o, v in LAB[i]) for i in range(len(d))]
d.to_csv("data/derived/audit_samples/git_direction.tsv", sep="\t", index=False)
x = pd.DataFrame([dict(i=i, user_id=d.user_id[i], repo_id=d.repo_id[i], source=d.source[i], op=o, dir=v) for i in LAB for o, v in LAB[i]])
x = x[x.dir != Q]
print(f"話題だけを除いた 操作×判断 {len(x)}(判断 {x.i.nunique()}・人 {x.user_id.nunique()})。話題だけ {sum(v == Q for l in LAB.values() for _, v in l)}")
order = [D, N, O, H]
t = pd.crosstab(x.op, x.dir).reindex(columns=order, fill_value=0)
t["計"] = t.sum(axis=1)
t["人"] = x.groupby("op").user_id.nunique()
t = t.sort_values("計", ascending=False)
print(t.to_string())
print("\n人の単位(操作ごとに、その人が言った向きの集合):")
for op in ["commit", "push", "branch", "add"]:
    p = x[x.op == op].groupby("user_id").dir.agg(lambda s: frozenset(s))
    both = p[p.map(lambda s: D in s and N in s)]
    print(f"  {op}: 人 {len(p)}、する を言った人 {p.map(lambda s: D in s).sum()}、しない を言った人 {p.map(lambda s: N in s).sum()}、"
          f"両方言った人 {len(both)} {list(both.index)}")
print("\n「しない」の中身(commit・push):")
for r in d.itertuples():
    if any(o in ("commit", "push") and v == N for o, v in LAB[r.Index]):
        print(f"  [{r.user_id[:12]}] {str(r.words)[:110]!r}")
print("\n却下/中断別(commit・push の する・しない):")
y = x[x.op.isin(["commit", "push"]) & x.dir.isin([D, N])]
print(pd.crosstab(y.source.str[:2], y.dir).to_string())
t.to_csv("data/derived/git_direction.csv")
print("\n同じ人の中で 2 回以上「する/しない」を言った人(commit・push):")
z = y.groupby(["user_id", "op"]).dir.agg(list)
z = z[z.map(len) >= 2]
print(z.to_string())

# 人かプロジェクトか: 同じ人の別プロジェクト、同じプロジェクトの別の人
print("\n■ 単位を分けられるか(commit・push の する/しない)")
yy = y.dropna(subset=["repo_id"])
pr = yy.groupby("user_id").repo_id.nunique()
print(f"  複数のプロジェクトで する/しない を言った人: {(pr >= 2).sum()} / {len(pr)}")
for u in pr[pr >= 2].index:
    print("   ", u, yy[yy.user_id == u].groupby(["repo_id", "op"]).dir.agg(list).to_dict())
rp = yy.groupby("repo_id").user_id.nunique()
print(f"  複数の人が する/しない を言ったプロジェクト: {(rp >= 2).sum()} / {len(rp)}")
rr = yy.groupby(["repo_id", "op"]).dir.agg(list)
rr = rr[rr.map(len) >= 2]
print("  プロジェクト×操作で 2 回以上:", rr.to_dict())

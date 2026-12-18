"""T1-9 フォーク・重複リポジトリの群を作り、データと主張にどれだけ響くかを見る(2026-12-15、トラック 1)。

背景: ユーザーが、フォークや重複したリポジトリがあることに気づいた。プロジェクト単位の主張(判断の名前が 1 本のリポジトリだけに出る 主張 228、
  別のリポジトリを偶然の水準にした 主張 235、repo 単位の bootstrap)は、同じプロジェクトが別の repo_id で数えられると数え方がずれる。
何をしたか(下調べ。共有の表は直さない):
  root 共有: roots.py の最初の commit を 1 つでも共有する repo_id を同じ群にする(union-find)。
  名前の重なり: owner を除いた名前が同じ repo_id の組(root を共有しないものも別に数える)。
  群の性質: 群の中で owner が同じか(同じ人の別名・移転)/違うか(フォーク・テンプレート)、名前が同じか。
  響き: 群に入る repo_id が持つセッション(sessions.parquet、entireio を除く)・止めの判断の対(triples_judgments_all を元の表に結んで repo_id を取る)の数。
       主張 228 の「指した名前が 1 本のリポジトリだけ」を、群を 1 つのプロジェクトにまとめて数え直したときの変化は judgment_common_md 側の表が要るので、
       ここでは「止めの判断の対のうち、群に入る repo の対」の数と、主張 235 の偶然の水準で付け替え先が同じ群だった割合の上限だけ出す。
データ: data/derived/storyB_t1_repo_roots.csv、data/swe-chat/sessions.parquet、data/derived/triples_judgments_all ほか
出力: data/derived/storyB_t1_repo_groups.csv(repo_id・群 id・群の大きさ・群の種類)
再現: roots.py → docker compose run --rm -T app python analyses/storyB_t1_forks/groups.py
"""
import pandas as pd

R = pd.read_csv("data/derived/storyB_t1_repo_roots.csv").dropna()
par = {}


def find(a):
    par.setdefault(a, a)
    while par[a] != a:
        par[a] = par[par[a]]; a = par[a]
    return a


def union(a, b):
    par[find(a)] = find(b)


for root, g in R.groupby("root"):
    ids = list(g.repo_id.unique())
    for b in ids[1:]:
        union(ids[0], b)
allr = pd.read_csv("data/repos/_status.csv")
allr = allr[allr.status == "ok"].repo_id.unique()
G = pd.DataFrame({"repo_id": allr}); G["grp"] = G.repo_id.map(find)
G["n"] = G.groupby("grp").repo_id.transform("size")
G["owner"] = G.repo_id.str.split("/").str[0]; G["name"] = G.repo_id.str.split("/").str[1].str.lower()


def kind(g):
    if len(g) == 1:
        return "単独"
    same_owner = g.owner.nunique() == 1; same_name = g["name"].nunique() == 1
    return ("同じ owner・" if same_owner else "別の owner・") + ("同じ名前" if same_name else "別の名前")


K = G.groupby("grp").apply(kind, include_groups=False).rename("種類")
G = G.merge(K, left_on="grp", right_index=True)
G.to_csv("data/derived/storyB_t1_repo_groups.csv", index=False)
multi = G[G.n > 1]
print("clone 済み", len(G), "群に入る repo", len(multi), "群", multi.grp.nunique())
print(multi.drop_duplicates("grp").種類.value_counts().to_string())
# 名前だけ同じで root を共有しない組
nm = G.groupby("name").filter(lambda g: len(g) > 1 and g.grp.nunique() > 1)
print("名前が同じだが root を共有しない repo", len(nm), "名前", nm.name.nunique())
print("群の例:")
for grp, g in multi.groupby("grp"):
    print("  ", g.種類.iloc[0], "|", ", ".join(sorted(g.repo_id)))
# セッション・判断の対への響き
import duckdb  # noqa: E402
S = duckdb.sql("select repo_id, count(*) n from 'data/swe-chat/sessions.parquet' where repo_id != 'entireio/cli' group by 1").df()
S = S.merge(G[["repo_id", "n"]].rename(columns={"n": "gn"}), on="repo_id", how="left")
print("セッション", int(S.n.sum()), "うち群に入る repo", int(S[S.gn > 1].n.sum()), f"({100*S[S.gn > 1].n.sum()/S.n.sum():.1f}%)")

# ---- 止めの判断の対(729)への響き
import sys  # noqa: E402
sys.path.insert(0, "analyses/storyB_t1_default")
P = pd.read_csv("data/derived/storyB_t1_default.csv")  # T1-4 で 729 対に repo_id を付けた表(同じ順)
J = pd.read_parquet("data/derived/triples_judgments_all.parquet")
assert len(P) == len(J) == 729
J = J.assign(repo_id=P.repo_id.values)
J = J.merge(G[["repo_id", "grp", "n", "種類"]], on="repo_id", how="left")
J["grp"] = J.grp.fillna(J.repo_id); J["n"] = J.n.fillna(1)
cli = G[G.repo_id == "entireio/cli"].grp.iloc[0]
print("判断の対 729: 群に入る repo の対", int((J.n > 1).sum()), "うち entireio/cli のフォーク群", int((J.grp == cli).sum()),
      "| repo", J.repo_id.nunique(), "→ 群でまとめると", J.grp.nunique())
print("entireio/cli のフォーク群にいる人", J[J.grp == cli].user_id.nunique(), "repo", J[J.grp == cli].repo_id.nunique())
# 主張 228 の「指した名前が 1 本のリポジトリだけ」を、repo と群で数え直す
E = J[["an", "repo_id", "grp"]].explode("an").dropna()
E["el"] = E.an.str[1:]
per = E.groupby("el").agg(nrepo=("repo_id", "nunique"), ngrp=("grp", "nunique"))
print("指した要素", len(per), "1 本の repo だけ", f"{100*(per.nrepo == 1).mean():.1f}%", "→ 群でまとめて 1 群だけ", f"{100*(per.ngrp == 1).mean():.1f}%")
per_j = J.assign(one_repo=[all(per.loc[a[1:], "nrepo"] == 1 for a in an) for an in J.an],
                 one_grp=[all(per.loc[a[1:], "ngrp"] == 1 for a in an) for an in J.an])
print("判断のうち指した名前がすべて 1 本の repo だけ", f"{100*per_j.one_repo.mean():.1f}%", "→ 群で", f"{100*per_j.one_grp.mean():.1f}%")
# 主張 235 の偶然の水準: 付け替え先(前の呼び出しが 10 以上の場面のリポジトリ)が同じ群の別 repo になる確率
U = J[P.n_prior.values >= 10]
pool = U.repo_id.values; pg = U.grp.values
p_same = [((pg == g) & (pool != r)).sum() / (pool != r).sum() for r, g in zip(pool, pg)]
print(f"主張 235 の付け替えで同じ群の別 repo を引く確率の平均 {100*sum(p_same)/len(p_same):.2f}%")
# 群ごとのセッション数の上位
top = S[S.gn > 1].merge(G[["repo_id", "grp"]], on="repo_id").groupby("grp").n.sum().sort_values(ascending=False).head(5)
print("セッションの多い群(群の代表 repo とセッション数):", top.to_dict())

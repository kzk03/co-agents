"""案 C の一部: 主張 229(git の判断の向きはプロジェクトで分かれ、プロジェクトの中ではそろう。人とプロジェクトは分けられない)を、
フォーク・別名の群(storyB_t1_repo_groups.csv)でまとめても同じかを見る(2026-12-15、トラック 1)。
何をしたか: git_direction.tsv の判断(repo_id・user_id)に群を付け、群の中に複数の人がいるか、群でまとめると 1 人が複数の群にまたがるかを数える。
  git_direction.py は直さず、出力の tsv を読むだけ。
再現: docker compose run --rm -T app python analyses/storyB_t1_forkcheck/git_dir_groups.py"""
import pandas as pd
d = pd.read_csv("data/derived/audit_samples/git_direction.tsv", sep="\t").dropna(subset=["repo_id"])
G = pd.read_csv("data/derived/storyB_t1_repo_groups.csv")[["repo_id", "grp", "n"]]
d = d.merge(G, on="repo_id", how="left"); d["grp"] = d.grp.fillna(d.repo_id)
print("判断", len(d), "repo", d.repo_id.nunique(), "→ 群", d.grp.nunique(), "| 群に入る repo の判断", int((d.n > 1).sum()))
print("複数の人がいる repo", int((d.groupby("repo_id").user_id.nunique() > 1).sum()), "→ 複数の人がいる群", int((d.groupby("grp").user_id.nunique() > 1).sum()))
m = d.groupby("grp").filter(lambda g: g.user_id.nunique() > 1)
print(m[["grp", "repo_id", "user_id"]].drop_duplicates().to_string(index=False) if len(m) else "(なし)")

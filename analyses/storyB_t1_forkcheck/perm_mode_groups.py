"""案 C の一部: 主張 227(md の有無で、止めの言葉が差を名指しする割合が違う、モードで標準化、repo 単位の bootstrap)を、
bootstrap の単位をフォーク・別名の群に替えて流し直す(2026-12-15、トラック 1)。
analyses/repo_groups/perm_mode_md.py は直さず、その本文を読み、単位の行と出力先だけを置き換えて実行する。
出力: data/derived/storyB_t1_perm_mode_groups.csv
再現: docker compose run --rm -T app python analyses/storyB_t1_forkcheck/perm_mode_groups.py"""
import pandas as pd
src = open("analyses/repo_groups/perm_mode_md.py").read()
old_unit = 'c["user_id"] = c[UNIT]'
old_out = """f"data/derived/repo_groups_perm_mode{'' if UNIT == 'person' else '_repo'}.csv\""""
assert src.count(old_unit) == 1 and src.count(old_out) == 1
G = pd.read_csv("data/derived/storyB_t1_repo_groups.csv").set_index("repo_id").grp.to_dict()
src = src.replace(old_unit, 'c["user_id"] = c.repo_id.map(G).fillna(c.repo_id); UNIT = "repo_id"')
src = src.replace(old_out, '"data/derived/storyB_t1_perm_mode_groups.csv"')
exec(compile(src, "perm_mode_md(群単位)", "exec"), {"G": G, "__name__": "__main__"})

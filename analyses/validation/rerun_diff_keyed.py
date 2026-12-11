"""2026-12-08: outcome_power.csv・required_n.csv を、行の名前(節・比べ・版)で前後に突き合わせ、論文の表の行の差・区間・MDE・要る人数の前後を出す。
前 = backups/derived_before_fullrun_2026-12-08、後 = data/derived(runaway_outcomes.py の結び付けを決まった順にした後)。
再現: docker compose run --rm -T app python analyses/validation/rerun_diff_keyed.py
"""
import pandas as pd
B, D = "backups/derived_before_fullrun_2026-12-08/", "data/derived/"
pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 60)
for name, cols in [("outcome_power.csv", ["差", "lo95", "hi95", "MDE", "同等の最小幅"]), ("required_n.csv", ["MDE相対", "要る人数_25", "人"])]:
    a, b = pd.read_csv(B + name), pd.read_csv(D + name)
    key = ["節", "比べ", "版"]
    m = a.merge(b, on=key, suffixes=("_前", "_後"))
    use = [c for c in cols if c + "_前" in m]
    mv = m[(m[[c + "_前" for c in use]].to_numpy() != m[[c + "_後" for c in use]].to_numpy()).any(axis=1)]
    print(f"== {name}: 突き合わせ {len(m)} 行、動いた {len(mv)} 行")
    print(mv[key + [c + s for c in use for s in ("_前", "_後")]].round(2).to_string(index=False))

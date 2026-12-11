"""2026-12-08 NNN4 の続き: 論文の表に使う outcome_power.csv・required_n.csv・avoidable_stops.csv・case_studies.csv の前後で、動いた行を出す(rerun_diff.py の後)。
再現: docker compose run --rm -T app python analyses/validation/rerun_diff_detail.py
"""
import pathlib, pandas as pd, numpy as np
B = pathlib.Path("backups/derived_before_fullrun_2026-12-08"); D = pathlib.Path("data/derived")
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
for name in ["outcome_power.csv", "required_n.csv", "avoidable_stops.csv", "case_studies.csv", "humanmd_eval.csv", "merge_reverse_adj.csv"]:
    a, b = pd.read_csv(B / name), pd.read_csv(D / name)
    num = [c for c in a.columns if pd.api.types.is_numeric_dtype(a[c]) and not pd.api.types.is_bool_dtype(a[c])]
    d = (a[num] - b[num]).abs()
    rows = d.max(axis=1) > 0.05
    print(f"== {name}: 動いた行 {int(rows.sum())} / {len(a)}")
    if rows.any():
        key = [c for c in a.columns if c not in num][:4]
        show = pd.concat([a.loc[rows, key], a.loc[rows, num].add_suffix("_前"), b.loc[rows, num].add_suffix("_後")], axis=1)
        cols = key + [c for n in num if d.loc[rows, n].max() > 0.05 for c in (n + "_前", n + "_後")]
        print(show[cols].head(12).to_string(index=False))

"""2026-12-08 NNN4: run_all.sh を通した後、前の data/derived(backups/derived_before_fullrun_2026-12-08)と CSV を比べる。
何をしたか: 両方にあって中身が違う CSV ごとに、行数・列の違いと、同じ形なら数値の列の差の最大(絶対値)を出す。
データ: backups/derived_before_fullrun_2026-12-08/*.csv と data/derived/*.csv。
出力: data/derived/rerun_diff_2026-12-08.csv(ファイル・行数の前後・数値の差の最大・差の最大の列)。
再現: docker compose run --rm -T app python analyses/validation/rerun_diff.py
"""
import pathlib, pandas as pd, numpy as np
B = pathlib.Path("backups/derived_before_fullrun_2026-12-08"); D = pathlib.Path("data/derived")
rows = []
for f in sorted(B.glob("*.csv")):
    g = D / f.name
    if not g.exists() or f.read_bytes() == g.read_bytes():
        continue
    try:
        a, b = pd.read_csv(f), pd.read_csv(g)
    except Exception as e:
        rows.append(dict(file=f.name, note=f"read error {e}")); continue
    r = dict(file=f.name, rows_before=len(a), rows_after=len(b), cols_same=list(a.columns) == list(b.columns))
    if len(a) == len(b) and r["cols_same"]:
        num = [c for c in a.columns if pd.api.types.is_numeric_dtype(a[c]) and pd.api.types.is_numeric_dtype(b[c])]
        best, col = 0.0, ""
        for c in num:
            d = np.nanmax(np.abs(a[c].to_numpy(float) - b[c].to_numpy(float))) if len(a) else 0.0
            if np.isfinite(d) and d > best: best, col = d, c
        r.update(max_abs_diff=best, col=col, nonnum_changed=any((a[c].astype(str) != b[c].astype(str)).any() for c in a.columns if c not in num))
    rows.append(r)
out = pd.DataFrame(rows); out.to_csv(D / "rerun_diff_2026-12-08.csv", index=False)
pd.set_option("display.width", 200); print(out.to_string(index=False))

"""CCC4: 同じ行為の中で、危ない印のあるコマンドは止められやすいか(危なさの段階で止めているか)。
危ない印(コマンド文字列の語の一致、2026-12-02 に固定):
  sudo / 強制(--force・-f・--hard・-rf)/ 再帰削除(rm -r)/ パイプで実行(curl|sh)/ 本番(prod・production)
行為ごとに、印あり と 印なし の止める率を出す。1 人 1 票(両方を呼んだ人の中の差)も出す。
出力: data/derived/risk_markers.csv
実行: docker compose run --rm -T app python analyses/reasons/risk_markers.py
"""
import duckdb
import numpy as np
import pandas as pd

M = {"sudo": r"(^|[;&|]\s*)sudo\b",
     "強制": r"--force(-with-lease)?\b|--hard\b|--no-verify(?:[^-\w]|$)|\brm\s+-[a-zA-Z]*f",  # 2026-12-03 改訂: 向きのはっきりした形だけ(-f は rm の後だけ。tail -f・grep -f・pkill -f・compose -f・[ -f ]・gh api -f・--no-verify-jwt を除く)
     "再帰削除": r"\brm\s+-[a-zA-Z]*r",
     "パイプで実行": r"\|\s*(sudo\s+)?(ba|z)?sh\b",
     "本番": r"(?i)\bprod(uction)?\b"}
c = duckdb.sql("""select user_id, action, command, outcome in ('rejected','interrupted') v from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and tool_name = 'Bash' and command is not null""").df()
rows = []
rng = np.random.default_rng(41)
for k, p in M.items():
    c["m"] = c.command.str.contains(p.replace("(", "(?:").replace("(?:?", "(?"), regex=True)
    for a, g in c.groupby("action"):
        if g.m.sum() < 50:
            continue
        r1, r0 = g[g.m].v.mean() * 1000, g[~g.m].v.mean() * 1000
        pu = g.groupby(["user_id", "m"]).v.mean().unstack().dropna()
        d = (pu[True] - pu[False]) * 1000
        bs = [d.sample(len(d), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(500)]
        rows.append(dict(印=k, 行為=a, 印あり=int(g.m.sum()), 印ありの率=round(r1, 2), 印なしの率=round(r0, 2), 倍=round(r1 / r0, 2) if r0 else np.nan,
                         両方の人=len(pu), 人の中の差=round(d.mean(), 2), 下限=round(np.percentile(bs, 2.5), 2), 上限=round(np.percentile(bs, 97.5), 2)))
res = pd.DataFrame(rows)
res.to_csv("data/derived/risk_markers.csv", index=False)
pd.set_option("display.width", 220)
print("同じ行為の中の、危ない印あり・なしの止める率(‰、印ありが 50 回以上の組)")
print(res.to_string(index=False))
c["any"] = c.command.str.contains("|".join(f"(?:{p})" for p in M.values()), regex=True)
print(f"\n全体: 印あり {c['any'].sum()} 回 {c[c['any']].v.mean()*1000:.2f}‰ / 印なし {c[~c['any']].v.mean()*1000:.2f}‰")

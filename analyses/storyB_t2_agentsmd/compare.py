"""案 K の比べ:AGENTS.md が Claude Code に読まれない群と読まれる群で、Bash の止め率は違うか(2026-12-15、トラック 2)。

何をしたか: groups.py の群で、
  主の比べ = 「AGENTS.md だけ(読まれない)」対「両方・取り込む(CLAUDE.md が AGENTS.md をリンク・@ で読む)」。どちらも AGENTS.md の中身はあり、届くかだけが違う。
  補助 = 「両方・取り込みなし」対「両方・取り込む」(どちらも CLAUDE.md は読まれ、AGENTS.md が届くかだけが違う)。
  差(読まれない − 読まれる)の区間は、人単位 bootstrap 2,000・seed 0(群ごとに人を引き直す)。MDE = 2.8 × 標準誤差。
  同じ人の中:両方の群のセッションがある人で、人ごとの率の差の平均(呼び出しの少ない人に引かれないよう、両方で Bash 20 以上)。
  負の対照:読み込みと関係が無いはずの指標(Bash のうち action が git の割合)を同じ比べにかける。
データ: data/derived/storyB_t2_agentsmd_groups.parquet・tool_calls_cond.parquet
再現: groups.py の後に docker compose run --rm -T app python analyses/storyB_t2_agentsmd/compare.py
"""
import duckdb
import numpy as np
import pandas as pd

G = pd.read_parquet("data/derived/storyB_t2_agentsmd_groups.parquet")
c = duckdb.sql("""select session_id, sum((action like 'git%')::int) git from 'data/derived/tool_calls_cond.parquet'
                  where tool_name='Bash' and not coalesce(is_entireio,false) and not coalesce(user_inferred,false) group by 1""").df()
G = G.merge(c, on="session_id", how="left").fillna({"git": 0})
print("action の値の例:", duckdb.sql("select action, count(*) from 'data/derived/tool_calls_cond.parquet' where tool_name='Bash' group by 1 order by 2 desc limit 8").fetchall())
rng = np.random.default_rng(0)


def rate(d, num):
    return d[num].sum() / d.n.sum()


def diff(a, b, num, B=2000):
    pa, pb = a.groupby("user_id")[[num, "n"]].sum().to_numpy(), b.groupby("user_id")[[num, "n"]].sum().to_numpy()
    v = []
    for _ in range(B):
        xa, xb = pa[rng.integers(0, len(pa), len(pa))], pb[rng.integers(0, len(pb), len(pb))]
        v.append(xa[:, 0].sum() / xa[:, 1].sum() - xb[:, 0].sum() / xb[:, 1].sum())
    d = rate(a, num) - rate(b, num)
    return d, np.percentile(v, 2.5), np.percentile(v, 97.5), 2.8 * np.std(v)


for la, lb in [("AGENTS.md だけ(読まれない)", "両方・取り込む"), ("両方・取り込みなし", "両方・取り込む"), ("AGENTS.md だけ(読まれない)", "両方・取り込みなし")]:
    a, b = G[G.群 == la], G[G.群 == lb]
    d, lo, hi, mde = diff(a, b, "stop")
    print(f"\n{la}(人 {a.user_id.nunique()}・repo {a.repo_id.nunique()})− {lb}(人 {b.user_id.nunique()}・repo {b.repo_id.nunique()})")
    print(f"  止め率の差 {d*1000:+.2f}‰ [{lo*1000:+.2f}, {hi*1000:+.2f}]・MDE {mde*1000:.2f}‰")
    d, lo, hi, mde = diff(a, b, "git")
    print(f"  負の対照 git の割合 {rate(a, 'git')*100:.1f}% 対 {rate(b, 'git')*100:.1f}%・差 {d*100:+.1f}pt [{lo*100:+.1f}, {hi*100:+.1f}]")
    both = set(a.user_id) & set(b.user_id)
    rows = []
    for u in both:
        x, y = a[a.user_id == u], b[b.user_id == u]
        if x.n.sum() >= 20 and y.n.sum() >= 20:
            rows.append(rate(x, "stop") - rate(y, "stop"))
    if rows:
        r = np.array(rows)
        v = [rng.choice(r, len(r)).mean() for _ in range(2000)]
        print(f"  同じ人の中({len(r)} 人): {r.mean()*1000:+.2f}‰ [{np.percentile(v, 2.5)*1000:+.2f}, {np.percentile(v, 97.5)*1000:+.2f}]")
    else:
        print("  同じ人の中: 両方の群に Bash 20 以上の人がいない")

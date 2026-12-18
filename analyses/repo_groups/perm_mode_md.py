"""md の無いセッションは「全部 AI 任せ」で止めないのか: 許可モード(perm_mode)をそろえて md の有無を比べる(2026-12-14 午後、A)。

背景: 主張 226 で止め率は md の有無で変わらなかった。ユーザーの仮説「md が無いほうは全部 AI 任せだから止められない」。
     ざっと見ると md なしは bypassPermissions(確認画面を出さず全部通す)が多く、確認するモードでは逆に多く止めていた(打ち消し合いの疑い)。
何をしたか:
  (1) 任せ度: 人ごとに、Bash の呼び出しのうち bypassPermissions の割合(perm_mode が記録された行だけ)。md あり/なしの群で人の平均を比べ、
      同じ人の中(両方のセッションがある人)でも差を出す。
  (2) モードごとの却下・中断率(1,000 呼び出しあたり)を md あり/なしで比べる。人を単位の bootstrap 2,000 回(群ごとに独立に引き直す)。
  (3) 止めのうち判断が取れた割合(主張 226 で md あり 58% 対 なし 40%)を、セッションの主なモード(Bash の呼び出しで最も多いモード、空は「記録なし」)
      で層に分けて直接標準化(重み = 両群合わせた層の止めの数)。英語以外の言葉を書いた人を除いた版。
使ったデータ: data/derived/tool_calls_cond.parquet・session_defs.parquet・triples_judgments_all.parquet・interrupt_corrections.parquet・veto_labels.parquet
出力: data/derived/repo_groups_perm_mode.csv
再現: docker compose run --rm -T app python analyses/repo_groups/perm_mode_md.py(プロジェクト単位は -e UNIT=repo_id を足す → repo_groups_perm_mode_repo.csv)
"""
import os

import duckdb
import numpy as np
import pandas as pd

c = duckdb.sql("""select session_id, user_id as person, repo_id, perm_mode, outcome from 'data/derived/tool_calls_cond.parquet'
 where tool_name = 'Bash' and not coalesce(is_entireio, false) and not coalesce(user_inferred, false)""").df()
sd = pd.read_parquet("data/derived/session_defs.parquet", columns=["session_id", "n_def"])
UNIT = os.environ.get("UNIT", "person")  # person = 人、repo_id = プロジェクト
c["user_id"] = c[UNIT]
print(f"単位: {UNIT}")
n0 = len(c)
c = c.merge(sd.dropna(), on="session_id", how="inner")
assert len(c) <= n0
c["md"] = np.where(c.n_def > 0, "md あり", "md なし")
c["rej"] = c.outcome.eq("rejected")
c["int"] = c.outcome.eq("interrupted")
c["stop"] = c.rej | c.int
c["bypass"] = c.perm_mode.eq("bypassPermissions")
B = 2000
out = []


def boot_mean_diff(a, b, seed):
    rng = np.random.default_rng(seed)
    a, b = np.asarray(a), np.asarray(b)
    return np.array([a[rng.integers(0, len(a), len(a))].mean() - b[rng.integers(0, len(b), len(b))].mean() for _ in range(B)])


# (1) 任せ度
k = c[c.perm_mode.notna()]
pu = k.groupby(["md", "user_id"]).bypass.mean().unstack(0)
a, b = pu["md あり"].dropna(), pu["md なし"].dropna()
d = boot_mean_diff(a, b, 0)
print("■ (1) 人ごとの bypass の割合(perm_mode が記録された Bash の呼び出し)")
print(f"  md あり {len(a)} 人 平均 {100*a.mean():.1f}%(bypass を一度でも使った人 {(a>0).mean()*100:.0f}%)")
print(f"  md なし {len(b)} 人 平均 {100*b.mean():.1f}%(同 {(b>0).mean()*100:.0f}%)")
print(f"  差 なし − あり {100*(b.mean()-a.mean()):+.1f}pt [{-100*np.percentile(d, 97.5):+.1f}, {-100*np.percentile(d, 2.5):+.1f}]")
both = pu.dropna()
dd = both["md なし"] - both["md あり"]
rng = np.random.default_rng(1)
bb = [dd.iloc[rng.integers(0, len(dd), len(dd))].mean() for _ in range(B)]
print(f"  同じ人の中({len(both)} 人) なし − あり {100*dd.mean():+.1f}pt [{100*np.percentile(bb, 2.5):+.1f}, {100*np.percentile(bb, 97.5):+.1f}]、"
      f"bypass の割合が違う人 {(dd != 0).sum()} 人")
out.append(dict(項目="bypass 割合 なし−あり", 点=b.mean() - a.mean(), lo=-np.percentile(d, 97.5), hi=-np.percentile(d, 2.5), 人=f"{len(a)}/{len(b)}"))
out.append(dict(項目="bypass 割合 同じ人の中", 点=dd.mean(), lo=np.percentile(bb, 2.5), hi=np.percentile(bb, 97.5), 人=len(both)))

# (2) モードごとの率
print("\n■ (2) モードごとの止め率(‰、プール)と md なし − あり の差(人を単位)")
c["mode"] = c.perm_mode.fillna("記録なし")
for m, g in c.groupby("mode"):
    for col, nm in [("rej", "却下"), ("int", "中断")]:
        s = g.groupby(["md", "user_id"]).agg(n=(col, "size"), k=(col, "sum"))
        if not {"md あり", "md なし"} <= set(s.index.get_level_values(0)):
            continue
        sa, sb = s.loc["md あり"], s.loc["md なし"]
        ra, rb = 1000 * sa.k.sum() / sa.n.sum(), 1000 * sb.k.sum() / sb.n.sum()
        rng = np.random.default_rng(2)
        bs = []
        for _ in range(B):
            xa = sa.iloc[rng.integers(0, len(sa), len(sa))]
            xb = sb.iloc[rng.integers(0, len(sb), len(sb))]
            bs.append(1000 * (xb.k.sum() / xb.n.sum() - xa.k.sum() / xa.n.sum()))
        lo, hi = np.percentile(bs, [2.5, 97.5])
        print(f"  {m:18s} {nm}: あり {ra:5.2f}({len(sa)} 人・{int(sa.k.sum())} 件) なし {rb:5.2f}({len(sb)} 人・{int(sb.k.sum())} 件) 差 {rb-ra:+.2f} [{lo:+.2f}, {hi:+.2f}]")
        out.append(dict(項目=f"{m} {nm} なし−あり", 点=rb - ra, lo=lo, hi=hi, 人=f"{len(sa)}/{len(sb)}"))

# (3) 判断が取れた割合をモードで標準化
ic = pd.read_parquet("data/derived/interrupt_corrections.parquet", columns=["user_id", "norm_reason"])
vu = pd.read_parquet("data/derived/veto_labels.parquet", columns=["user_id", "reason_text"]).rename(columns={"reason_text": "norm_reason"})
w = pd.concat([ic, vu]).dropna()
nonen = set(w[w.norm_reason.str.contains(r"[぀-ヿ一-鿿가-힯]")].user_id)
jn = pd.read_parquet("data/derived/triples_judgments_all.parquet", columns=["session_id"]).groupby("session_id").size()
smode = c.groupby("session_id").mode.agg(lambda x: x.value_counts().index[0])
s = c[~c.person.isin(nonen)].groupby(["session_id", "user_id", "md"]).stop.sum().reset_index()
s["判断"] = s.session_id.map(jn).fillna(0)
s["層"] = s.session_id.map(smode).replace({"acceptEdits": "その他", "plan": "その他", "default": "その他"})
s = s[s.stop > 0]


def std_share(x, wts):
    t = x.groupby(["md", "層"])[["stop", "判断"]].sum()
    r = (t.判断 / t.stop).unstack(0)
    r = r.reindex(wts.index)
    return {m: (r[m] * wts).sum() / wts[r[m].notna()].sum() for m in ["md あり", "md なし"]}, r


wts = s.groupby("層").stop.sum()
pt, r = std_share(s, wts)
print("\n■ (3) 止めのうち判断が取れた割合(英語以外を書いた人を除く)。層 = セッションの主なモード")
t = s.groupby(["層", "md"]).agg(セッション=("stop", "size"), 止め=("stop", "sum"), 判断=("判断", "sum"))
t["割合"] = (100 * t.判断 / t.止め).round(1)
print(t.to_string())
raw = s.groupby("md")[["stop", "判断"]].sum()
raw = raw.判断 / raw.stop
users = s.user_id.unique()
ug = {u: g for u, g in s.groupby("user_id")}
rng = np.random.default_rng(3)
bs = []
for _ in range(B):
    x = pd.concat([ug[u] for u in rng.choice(users, len(users))])
    p, _ = std_share(x, wts)
    bs.append(p["md あり"] - p["md なし"])
lo, hi = np.nanpercentile(bs, [2.5, 97.5])
print(f"  素の割合: あり {100*raw['md あり']:.1f}% なし {100*raw['md なし']:.1f}%")
print(f"  モードで標準化: あり {100*pt['md あり']:.1f}% なし {100*pt['md なし']:.1f}% 差 {100*(pt['md あり']-pt['md なし']):+.1f}pt [{100*lo:+.1f}, {100*hi:+.1f}]")
out.append(dict(項目="判断が取れた割合 モード標準化 あり−なし", 点=pt["md あり"] - pt["md なし"], lo=lo, hi=hi, 人=len(users)))
pd.DataFrame(out).to_csv(f"data/derived/repo_groups_perm_mode{'' if UNIT == 'person' else '_repo'}.csv", index=False)

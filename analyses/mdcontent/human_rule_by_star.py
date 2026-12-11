"""2026-12-10: claim #60(鋳型色は star が低いほど濃い)× claim #61(本物の規則はテンプレ側に多い)から導ける予測
「人に確認させる規則(human_rule)の行の割合は、star の低いリポジトリほど高いか」を確かめる。

背景
  claim #60: md に足された行は、star が低いリポジトリほど鋳型(よそでも見る行)色が濃い(star 1-9 の固有率 69.9% に対し
  star 1000+ は 94.4%)。claim #61: human_rule(人に確認させる規則)行は、固有(1 リポジトリだけ)側より鋳型側の方が
  「本物の規則」らしい(精度が高い)。この 2 つを combine すると、human_rule の行自体の割合(行数に対する比率)も
  star が低いリポジトリで高くなるはず——というのが、まだ直接確かめていない予測([[代表性の感度分析(CCC5)]]
  の次の問いの一部)。

何をしたか
  claims #60/#61 の md_template.py と同じ前処理(fork を除く、norm で見出し・箇条書きの印を落として 15 文字未満を
  捨てる、同じ (repo_id, file, line) の重複を畳む)を複製し、human_rule フラグは def_additions.parquet にすでに
  付いている列をそのまま使う(新しいマーカーは作らない)。
  リポジトリごとに「human_rule 行数 / 全行数」を出し、repositories.parquet の star で 3 層(0 / 1-9 / 10+)に分けて
  比べた。単位はリポジトリ(444 リポジトリ)、リポジトリを単位の bootstrap 2000 回・seed 0(star ごとに自分のリポジトリ
  から resample、行は repo の中で相関するため repo を単位にする)。
  (a) 行で重みづけた割合(star 層全体の human_rule 行数 / 全行数)と、(b) リポジトリ単位の平均(各リポジトリの比率を
  リポジトリ数で平均、大きいリポジトリに引かれない版)の両方を出す。

使ったデータ
  data/derived/def_additions.parquet、data/swe-chat/repositories.parquet

出力
  data/derived/human_rule_by_star_cmp.csv

再現手順
  docker compose run --rm -T app python analyses/mdcontent/human_rule_by_star.py(数分)
"""
import json
import re

import duckdb
import numpy as np
import pandas as pd

SEED, B, K_MDE = 0, 2000, 1.96 + 0.84
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

WS = re.compile(r"\s+")
MARK = re.compile(r"^\s*(?:#{1,6}\s+|[-*+]\s+|\d+[.)]\s+|>\s+)")
ALNUM = re.compile(r"[^\W_]", re.UNICODE)


def norm(t):
    """md_template.py の norm をそのまま複製(2026-12-09 に固定した定義を変えない)。"""
    if not isinstance(t, str):
        return None
    s = t.strip()
    if s.startswith("```"):
        return None
    s = MARK.sub("", s).strip()
    s = WS.sub(" ", s)
    if len(s) < 15 or not ALNUM.search(s):
        return None
    return s


# ---------------------------------------------------------------- 前処理(md_template.py と同じ: fork 除く・norm・重複畳む)
d = con.sql("""select repo_id, file, text, human_rule, row_number() over () rn
               from 'data/derived/def_additions.parquet'""").df()
rp = con.sql("""select repo_id, is_fork, repo_github_metadata m from 'data/swe-chat/repositories.parquet'""").df()
rp["star"] = rp.m.map(lambda x: (json.loads(x) or {}).get("stargazers_count") if isinstance(x, str) else None)
forks = set(rp.loc[rp.is_fork.fillna(False), "repo_id"])
print(f"行 {len(d):,}・リポジトリ {d.repo_id.nunique()}(fork {len(forks)} を除く)", flush=True)
d = d[~d.repo_id.isin(forks)].copy()
d["line"] = d.text.map(norm)
d = d[d.line.notna()].copy()
d = d.sort_values("rn").drop_duplicates(["repo_id", "file", "line"], keep="first")
d["human_rule"] = d.human_rule.fillna(False)
print(f"使える行(重複畳んだ後) {len(d):,}・リポジトリ {d.repo_id.nunique()}・human_rule {d.human_rule.sum()}", flush=True)

rp["star_tier"] = pd.cut(rp.star.fillna(-1), [-2, -1, 0, 9, 10 ** 9], labels=["na", "0", "1-9", "10+"])
d = d.merge(rp[["repo_id", "star_tier"]], on="repo_id", how="left")
d = d[d.star_tier.isin(["0", "1-9", "10+"])].copy()
print(f"star 層が付いた行 {len(d):,}・リポジトリ {d.repo_id.nunique()}", flush=True)

repo_agg = d.groupby(["repo_id", "star_tier"], observed=True).agg(n=("human_rule", "size"), k=("human_rule", "sum")).reset_index()
repo_agg["率"] = repo_agg.k / repo_agg.n
print(repo_agg.groupby("star_tier", observed=True).agg(リポジトリ=("repo_id", "nunique"), 行=("n", "sum"), human_rule行=("k", "sum")), flush=True)


def boot_two(tierA, tierB):
    """2 つの star 層の human_rule 率を、リポジトリを単位の bootstrap で比べる(cmp 系とは別: 層ごとに別リポジトリなので
    層内で resample する素直な二群比較)。(a) 行で重みづけ、(b) リポジトリ単位の平均、両方を返す。"""
    a = repo_agg[repo_agg.star_tier == tierA]
    b = repo_agg[repo_agg.star_tier == tierB]
    nA, nB = len(a), len(b)
    an, ak, av = a.n.to_numpy(), a.k.to_numpy(), a.率.to_numpy()
    bn, bk, bv = b.n.to_numpy(), b.k.to_numpy(), b.率.to_numpy()

    def one(idxA, idxB):
        wa_line = ak[idxA].sum() / an[idxA].sum()
        wb_line = bk[idxB].sum() / bn[idxB].sum()
        wa_repo = av[idxA].mean()
        wb_repo = bv[idxB].mean()
        return wa_line - wb_line, wa_repo - wb_repo, wa_line, wb_line, wa_repo, wb_repo

    pt = one(np.arange(nA), np.arange(nB))
    reps = np.array([one(rng.integers(0, nA, nA), rng.integers(0, nB, nB)) for _ in range(B)])
    return pt, reps, nA, nB


rows = []
for tierA, tierB in (("0", "1-9"), ("1-9", "10+"), ("0", "10+")):
    pt, reps, nA, nB = boot_two(tierA, tierB)
    for j, (label, pt_v) in enumerate([("行で重みづけ", pt[0]), ("リポジトリ単位の平均", pt[1])]):
        bd = reps[:, j]
        se = bd.std(ddof=1)
        lo, hi = np.percentile(bd, 2.5), np.percentile(bd, 97.5)
        row = dict(比べ=f"star {tierA} − star {tierB}", 版=label, star_A=tierA, star_B=tierB,
                   率_A=pt[2 + j * 2], 率_B=pt[3 + j * 2], 差=pt_v, lo95=lo, hi95=hi, SE=se,
                   MDE=K_MDE * se, リポジトリ_A=nA, リポジトリ_B=nB)
        rows.append(row)
        print(f"  {row['比べ']}({label}): {row['率_A']*100:.3f}% 対 {row['率_B']*100:.3f}% 差 {pt_v*100:+.3f}pt "
              f"[{lo*100:+.3f}, {hi*100:+.3f}] MDE {row['MDE']*100:.3f}pt (n={nA}/{nB})", flush=True)

pd.DataFrame(rows).to_csv("data/derived/human_rule_by_star_cmp.csv", index=False)
print("done", flush=True)

"""QQQ2-3: 時間で分けた確認。各 repo の履歴をコミット時刻の中央値で前半/後半に分け、
前半に「人が理解しようとした跡」がある領域(repo × area)では、後半のエージェント書き込み(agent_only)の負債が少ないかを見る。

やったこと
  1. repo の中央時刻: data/swe-chat/commits.parquet(status='ok'、entireio/cli 除外、sha 重複除去)の commit_date の中央値
     (debt_churn.py の half 列と同じ定義)。
  2. 前半(中央時刻以前)の、領域ごとの理解の手間の代理(どれも人の行動ログから機械的に):
       rej     : エージェントのファイル編集(tool_calls_cond.action='file_edit')を人が拒否・中断した(outcome != 'ok')回数。
                 file_path(絶対パス)は、その repo のコミットに出たパスと後ろから一致させて repo 内パスに直す。
       mention : 人の発話(conversations の user_prompt、全エージェント)に、その領域のファイル名が出た回数。
                 「a/b.ts」のようなパスは後ろ一致、裸のファイル名は repo 内で 1 つの領域にしか無い名前だけ数える。
       mixed   : 前半のコミットで、その領域のファイルが mixed(人とエージェントの両方が書いた)だった回数。
       effort  : 上のどれかが 1 回以上。
     比べる対象は、前半に 1 回以上コミットで触られた領域だけ(後半に初めて出た領域は除く)。
  3. 後半の agent_only 書き込み単位(debt_churn.parquet、half='second')の負債率(debt_any / churn / bug_msg)を、
     effort あり領域と無し領域で比べる。repo を単位にした bootstrap(2000 回、seed 0)で差の 95% CI。
     前半の活動量(前半にその領域へ触れたコミット数)で 2 層に分けた比較と、effort あり/なしが両方ある repo の中だけの比較も出す。

使うデータ
  data/derived/debt_churn.parquet(debt_churn.py の出力)
  data/swe-chat/commits.parquet : commit_sha, repo_id, commit_date, status
  data/derived/file_attr.parquet : repo_id, commit_sha, commit_date, path, attr(7,465,796 行)
  data/derived/tool_calls_cond.parquet : action='file_edit' の repo_id, timestamp, file_path, outcome, is_entireio
  data/swe-chat/conversations.parquet : user_prompt の repo_id, timestamp, content

出力
  data/derived/debt_vs_effort.csv

再現(順番どおり)
  docker compose run --rm -T app python analyses/understanding/debt_churn.py
  docker compose run --rm -T app python analyses/understanding/debt_vs_effort.py
"""
import re
import sys
from collections import defaultdict

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/understanding")
from debt_churn import area_of  # noqa: E402

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
med = con.sql("""select repo_id, to_timestamp(median(epoch(commit_date))) med from
                 (select distinct on (commit_sha) commit_sha, repo_id, commit_date from 'data/swe-chat/commits.parquet'
                  where status='ok' and repo_id <> 'entireio/cli') group by 1""").df()
med["med"] = pd.to_datetime(med.med, utc=True)
MED = dict(zip(med.repo_id, med.med))

fa = con.sql("""select distinct repo_id, commit_sha, commit_date, path, attr from 'data/derived/file_attr.parquet'
                where repo_id <> 'entireio/cli'""").df()
fa["commit_date"] = pd.to_datetime(fa.commit_date, utc=True)
fa["area"] = fa.path.map(area_of)
fa["first"] = fa.commit_date <= fa.repo_id.map(MED)
print("file_attr 行:", len(fa))

# repo ごとのパス集合・ファイル名 → 領域
paths = fa.groupby("repo_id").path.apply(lambda s: set(s)).to_dict()
base2area = {}
for r, ps in paths.items():
    d = defaultdict(set)
    for p in ps:
        d[p.rsplit("/", 1)[-1].lower()].add(area_of(p))
    base2area[r] = d


def to_rel(repo, ap):
    ps = paths.get(repo)
    if not ps or not ap:
        return None
    parts = ap.replace("\\", "/").split("/")
    for i in range(len(parts)):
        c = "/".join(parts[i:])
        if c in ps:
            return c
    return None


# 1) 前半の活動量と mixed
f1 = fa[fa["first"]]
act = f1.groupby(["repo_id", "area"]).commit_sha.nunique().rename("first_commits")
mixed = f1[f1.attr == "mixed"].groupby(["repo_id", "area"]).size().rename("mixed")

# 2) 拒否・中断
tc = con.sql("""select repo_id, timestamp, file_path, outcome from 'data/derived/tool_calls_cond.parquet'
                where action = 'file_edit' and not is_entireio and file_path is not null""").df()
tc["timestamp"] = pd.to_datetime(tc.timestamp, utc=True)
tc = tc[tc.repo_id.isin(MED.keys())]
tc = tc[tc.timestamp <= tc.repo_id.map(MED)]
tc["rel"] = [to_rel(r, p) for r, p in zip(tc.repo_id, tc.file_path)]
print("前半の file_edit:", len(tc), " repo 内パスに直せた:", tc.rel.notna().sum())
tc = tc[tc.rel.notna()]
tc["area"] = tc.rel.map(area_of)
rej = tc[tc.outcome != "ok"].groupby(["repo_id", "area"]).size().rename("rej")
edits1 = tc.groupby(["repo_id", "area"]).size().rename("edits_first")

# 3) 発話でのファイル名
up = con.sql("""select repo_id, timestamp, left(content, 4000) content from 'data/swe-chat/conversations.parquet'
                where turn_type='user_prompt' and repo_id <> 'entireio/cli'
                  and content not like '[Request interrupted%' and content not like '<%'""").df()
up["timestamp"] = pd.to_datetime(up.timestamp, utc=True)
up = up[up.repo_id.isin(MED.keys())]
up = up[up.timestamp <= up.repo_id.map(MED)]
TOK = re.compile(r"[\w@./-]*[\w-]\.[A-Za-z0-9]{1,6}\b")
men = defaultdict(int)
n_hit = 0
for r, txt in zip(up.repo_id, up.content):
    b2a = base2area.get(r)
    if not b2a:
        continue
    seen = set()
    for t in TOK.findall(txt or ""):
        t = t.strip("./").lower()
        b = t.rsplit("/", 1)[-1]
        areas = b2a.get(b)
        if not areas:
            continue
        if "/" in t:
            cand = {area_of(p) for p in paths[r] if p.lower().endswith(t)}
            areas = cand or areas
        if len(areas) == 1:
            seen |= areas
    for a in seen:
        men[(r, a)] += 1
        n_hit += 1
mention = pd.Series(men, name="mention", dtype=float)
mention.index = mention.index.set_names(["repo_id", "area"])
print("前半の人の発話:", len(up), " ファイル名で領域に当たった (発話×領域):", n_hit)

ar = pd.concat([act, mixed, rej, edits1, mention], axis=1).fillna(0).reset_index()
ar = ar[ar.first_commits > 0]
ar["effort"] = (ar.rej > 0) | (ar.mention > 0) | (ar["mixed"] > 0)

# 後半の agent_only 書き込み
w = pd.read_parquet("data/derived/debt_churn.parquet")
w = w[(w.attr == "agent_only") & (w.half == "second")]
w = w.merge(ar, on=["repo_id", "area"], how="inner")
print("後半の agent_only 書き込み(前半にもあった領域):", len(w), " repo:", w.repo_id.nunique(), " 領域:", w.groupby(['repo_id', 'area']).ngroups)
w["act_hi"] = w.first_commits >= w.first_commits.median()

rng = np.random.default_rng(0)
B = 2000
repos = w.repo_id.unique()
by_repo = {r: g for r, g in w.groupby("repo_id")}


def diff(d, flag, y):
    a, b = d[d[flag]][y], d[~d[flag]][y]
    return (a.mean() - b.mean()) if len(a) and len(b) else np.nan


rows = []
for flag in ["effort", "rej_f", "mention_f", "mixed_f"]:
    if flag != "effort":
        w[flag] = w[flag.split("_")[0]] > 0
    for strat, d0 in [("全体", w), ("前半の活動 多", w[w.act_hi]), ("前半の活動 少", w[~w.act_hi]),
                      ("両方ある repo の中", w[w.repo_id.isin(w.groupby("repo_id")[flag].nunique().pipe(lambda s: s[s == 2].index))])]:
        for y in ["debt_any", "debt_strict", "churn"]:
            est = diff(d0, flag, y)
            # repo ごとの件数に集約し、repo を復元抽出した回数で重みづけ(repo 単位の bootstrap)
            g = d0.groupby(["repo_id", flag])[y].agg(["size", "sum"]).unstack(fill_value=0)
            R = len(g)

            def col(stat, f):
                return g[(stat, f)].to_numpy(float) if (stat, f) in g.columns else np.zeros(R)
            nW, kW, nO, kO = col("size", True), col("sum", True), col("size", False), col("sum", False)
            C = np.stack([np.bincount(rng.integers(0, R, R), minlength=R) for _ in range(B)]).astype(float)
            with np.errstate(invalid="ignore", divide="ignore"):
                bs = (C @ kW) / (C @ nW) - (C @ kO) / (C @ nO)
            bs = bs[np.isfinite(bs)]
            rows.append({"proxy": flag, "strata": strat, "outcome": y,
                         "n_with": int(d0[flag].sum()), "repos_with": d0[d0[flag]].repo_id.nunique(),
                         "areas_with": d0[d0[flag]].groupby(["repo_id", "area"]).ngroups,
                         "rate_with": round(100 * d0[d0[flag]][y].mean(), 2),
                         "n_without": int((~d0[flag]).sum()), "repos_without": d0[~d0[flag]].repo_id.nunique(),
                         "areas_without": d0[~d0[flag]].groupby(["repo_id", "area"]).ngroups,
                         "rate_without": round(100 * d0[~d0[flag]][y].mean(), 2),
                         "diff_pt": round(100 * est, 2),
                         "ci_lo": round(100 * np.percentile(bs, 2.5), 2) if len(bs) else np.nan,
                         "ci_hi": round(100 * np.percentile(bs, 97.5), 2) if len(bs) else np.nan})
res = pd.DataFrame(rows)
res.to_csv("data/derived/debt_vs_effort.csv", index=False)
pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 200)
print(res.to_string())

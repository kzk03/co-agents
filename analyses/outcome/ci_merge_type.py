"""2026-12-10: 「merge を人が持つ・任せる」(claim #34)と、実際の CI 失敗率は結びつくか——本物の GitHub CI 結果で確かめる。

背景
  claim #34(practice_vs_debt.py)は、merge を人が持つリポジトリ(17)と任せるリポジトリ(11)で、エージェントの
  コードの後の負債(自己申告の問題の印)に差が見えないと示した(素 6.1% 対 3.4%、そろえて −0.2pt)。
  claims #81〜83(本物の GitHub CI 結果)で作った安全な取得の基盤を、まだ試していない「merge の型」という
  問いに当てる。claim 81 の教訓(リポジトリでそろえてから信じる)・claim 83 の教訓(そろえた版も内訳を見る)を
  両方踏まえる。

何をしたか
  1. self_merge_prs.csv で、practice_vs_debt.py と同じ基準(PR 6 本以上、前半の human_merged が 0.8 以上を
     「持つ」・0.2 以下を「任せる」)でリポジトリを分類した(持つ 26・任せる 24 リポジトリ)。
  2. これらのリポジトリでの成功した git_commit(短い SHA あり)から、両群それぞれ最大 1,200 件を無作為に抜き、
     GitHub の commits/{sha}/check-runs を取得(claims #81〜83 と同じ安全な型。368 リポジトリ分のキャッシュと
     一部重なるので再利用)。
  3. 「CI 失敗」= 1 つでも conclusion が failure の check run がある commit。
  4. (a) 素の比べ、(b) リポジトリでそろえた比べ、の両方を人を単位の bootstrap 2000・seed 0 で出した。
     (b) では、どのリポジトリが差に効いているかも内訳で確かめた(claim 83 の教訓)。

使ったデータ
  data/derived/self_merge_prs.csv、data/derived/tool_calls_cond.parquet、
  data/swe-chat/conversations.parquet(tool_result)。
  外部: GitHub REST API v3、取得日 2026-12-10(claims #81〜83 のキャッシュを一部再利用)。

出力
  data/derived/ci_merge_type_{sample,cmp,result}.csv

再現手順
  docker compose run --rm -T app python analyses/outcome/ci_merge_type.py(数分〜十数分)
  NO_FETCH=1 docker compose run --rm -T -e NO_FETCH=1 app python analyses/outcome/ci_merge_type.py(キャッシュだけ)
"""
import json
import os
import re
import time
import urllib.error
import urllib.request

import duckdb
import numpy as np
import pandas as pd

NO_FETCH = os.environ.get("NO_FETCH") == "1"
SEED, B, K_MDE = 0, 2000, 1.96 + 0.84
MAX_PER_GROUP = 1200
RAW = "data/raw/github_checks"
os.makedirs(RAW, exist_ok=True)
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

SHA_RE = re.compile(r"\[\S+\s+([0-9a-f]{7,40})\]")
FAIL_CONCL = {"failure"}

# ---------------------------------------------------------------- 1. リポジトリの型(practice_vs_debt.py と同じ基準)
sm = pd.read_csv("data/derived/self_merge_prs.csv")
sm = sm.sort_values(["repo", "merged_at"])
sm["half"] = sm.groupby("repo").cumcount() < sm.groupby("repo").repo.transform("size") / 2
cnt = sm.groupby("repo").size().rename("n")
first_half_frac = sm[sm.half].groupby("repo").human_merged.mean()
rt = pd.DataFrame({"n": cnt, "human_frac": first_half_frac}).dropna()
rt = rt[rt.n >= 6].copy()
rt["grp"] = pd.cut(rt.human_frac, [-0.01, 0.2, 0.8, 1.01], labels=["任せる", "混", "持つ"])
rt = rt[rt.grp != "混"].copy()
print(f"リポジトリの型: {rt.grp.value_counts().to_dict()}", flush=True)
repo_grp = rt["grp"].to_dict()

# ---------------------------------------------------------------- 2. これらのリポジトリでの commit
c = con.sql("""select t.tool_call_id, t.session_id, t.user_id, t.repo_id, t.turn_number, r.content
               from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                 on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
               where t.action = 'git_commit' and not t.is_entireio and t.outcome = 'ok'
               order by t.session_id, t.turn_number, t.tool_call_id""").df()
c["sha"] = c.content.map(lambda s: m.group(1) if (m := SHA_RE.search(s or "")) else None)
c = c[c.sha.notna() & c.repo_id.notna()].copy()
c["grp"] = c.repo_id.map(repo_grp)
c = c[c.grp.notna()].copy()
print(f"対象の commit {len(c):,}(持つ {int((c.grp=='持つ').sum())}・任せる {int((c.grp=='任せる').sum())}、"
      f"リポジトリ 持つ {c[c.grp=='持つ'].repo_id.nunique()}・任せる {c[c.grp=='任せる'].repo_id.nunique()})", flush=True)

# ---------------------------------------------------------------- 3. 両群から抜く
samp = []
for v in ("持つ", "任せる"):
    g = c[c.grp == v]
    n = min(MAX_PER_GROUP, len(g))
    samp.append(g.sample(n=n, random_state=SEED))
samp = pd.concat(samp, ignore_index=True)
samp.to_csv("data/derived/ci_merge_type_sample.csv", index=False)
print(f"抜いた commit {len(samp):,}", flush=True)

# ---------------------------------------------------------------- 4. GitHub check-runs(claims #81〜83 と同じ安全な型)
TOKEN = os.environ.get("GITHUB_TOKEN") or ""
HDR = {"User-Agent": "co-agents-research", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
if TOKEN:
    HDR["Authorization"] = f"Bearer {TOKEN}"
calls = 0


def _sleep_if_low(h):
    rem, reset = h.get("X-RateLimit-Remaining"), h.get("X-RateLimit-Reset")
    if rem is not None and reset and int(rem) < 50:
        wait = max(0, int(reset) - time.time()) + 5
        print(f"  残り {rem}。{wait / 60:.1f} 分眠る", flush=True)
        time.sleep(wait)


def get(url):
    global calls
    for attempt in range(6):
        try:
            calls += 1
            with urllib.request.urlopen(urllib.request.Request(url, headers=HDR), timeout=20) as r:
                body = json.loads(r.read())
                _sleep_if_low(r.headers)
                return r.status, body
        except urllib.error.HTTPError as e:
            h = e.headers
            if e.code in (403, 429):
                if h.get("X-RateLimit-Remaining") == "0" and h.get("X-RateLimit-Reset"):
                    wait = max(0, int(h["X-RateLimit-Reset"]) - time.time()) + 5
                elif h.get("Retry-After"):
                    wait = int(h["Retry-After"]) + 1
                elif e.code == 403 and attempt >= 2:
                    return e.code, None
                else:
                    wait = 60 * 2 ** attempt
                print(f"  {e.code}。{wait / 60:.1f} 分待つ", flush=True)
                time.sleep(wait)
                continue
            if e.code >= 500:
                time.sleep(5 * 2 ** attempt)
                continue
            return e.code, None
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as e:
            print(f"  通信の失敗 {type(e).__name__}。やり直す", flush=True)
            time.sleep(5 * 2 ** attempt)
    return None, None


def fname(repo, sha):
    return f"{RAW}/{repo.replace('/', '__')}__{sha}.json"


rows = []
for i, r in enumerate(samp.itertuples(), 1):
    fn = fname(r.repo_id, r.sha)
    if os.path.exists(fn):
        with open(fn, encoding="utf-8") as f:
            runs = json.load(f)
    elif NO_FETCH:
        runs = None
    else:
        status, body = get(f"https://api.github.com/repos/{r.repo_id}/commits/{r.sha}/check-runs?per_page=100")
        if status == 200 and body is not None:
            runs = [{"name": x.get("name"), "status": x.get("status"), "conclusion": x.get("conclusion"),
                     "started_at": x.get("started_at"), "completed_at": x.get("completed_at")}
                    for x in body.get("check_runs", [])]
            with open(fn, "w", encoding="utf-8") as f:
                json.dump(runs, f)
        elif status in (404, 422):
            runs = []
            with open(fn, "w", encoding="utf-8") as f:
                json.dump(runs, f)
        else:
            runs = None
    if runs is None:
        continue
    concl = {x.get("conclusion") for x in runs}
    rows.append(dict(repo_id=r.repo_id, sha=r.sha, user_id=r.user_id, grp=r.grp,
                      n_checks=len(runs), ci_fail=bool(concl & FAIL_CONCL) if runs else None))
    if i % 100 == 0:
        print(f"  {i}/{len(samp)}(呼び出し {calls} 回)", flush=True)

res = pd.DataFrame(rows, columns=["repo_id", "sha", "user_id", "grp", "n_checks", "ci_fail"])
print(f"\n取得できた commit {len(res):,}(呼び出し {calls} 回)", flush=True)
if len(res):
    print(f"CI が付いている {int((res.n_checks > 0).sum())}・無い {int((res.n_checks == 0).sum())}", flush=True)
res.to_csv("data/derived/ci_merge_type_cmp.csv", index=False)


# ---------------------------------------------------------------- 5. 比べ((a) 素・(b) リポジトリでそろえる)
def cmp(d, y, g, stratum, cluster, name):
    d = d[d[y].notna() & d[g].notna() & d[stratum].notna() & d[cluster].notna()].copy()
    d = d.sort_values([cluster, stratum, g])
    a = d.groupby([cluster, stratum, g])[y].agg(["size", "sum"]).reset_index()
    if a.empty:
        print(f"  {name}: 件数が足りないので出さない", flush=True)
        return None
    used0 = a.groupby(stratum)[g].transform("nunique") == 2
    if a.loc[used0 & (a[g].astype(int) == 1), "size"].sum() < 10 or \
       a.loc[used0 & (a[g].astype(int) == 0), "size"].sum() < 10:
        print(f"  {name}: 件数が足りないので出さない", flush=True)
        return None
    ci = pd.factorize(a[cluster], sort=True)[0]
    si = pd.factorize(a[stratum], sort=True)[0]
    gi = a[g].astype(int).to_numpy() == 1
    nC, nS = ci.max() + 1, si.max() + 1
    n, s = a["size"].to_numpy(float), a["sum"].to_numpy(float)

    def est(wc):
        w = wc[ci]
        n1 = np.bincount(si[gi], (n * w)[gi], nS); s1 = np.bincount(si[gi], (s * w)[gi], nS)
        n0 = np.bincount(si[~gi], (n * w)[~gi], nS); s0 = np.bincount(si[~gi], (s * w)[~gi], nS)
        okk = (n1 > 0) & (n0 > 0)
        if not okk.any():
            return np.nan, np.nan
        ww = n1[okk] * n0[okk] / (n1[okk] + n0[okk])
        return (float((ww * (s1[okk] / n1[okk] - s0[okk] / n0[okk])).sum() / ww.sum()),
                float((ww * (s0[okk] / n0[okk])).sum() / ww.sum()))

    pt, base = est(np.ones(nC))
    if not np.isfinite(pt):
        print(f"  {name}: 層が足りないので出さない", flush=True)
        return None
    bs = np.array([est(rng.multinomial(nC, np.ones(nC) / nC).astype(float)) for _ in range(B)])
    bd = bs[:, 0][~np.isnan(bs[:, 0])]
    se = bd.std(ddof=1)
    au = a[used0]
    row = dict(比べ=name, n_1=int(au[au[g].astype(int) == 1]["size"].sum()), n_0=int(au[au[g].astype(int) == 0]["size"].sum()),
               人=int(a.loc[used0, cluster].nunique()), 層=int(a.loc[used0, stratum].nunique()),
               もとの率=base * 100, 差=pt * 100, lo95=np.percentile(bd, 2.5) * 100, hi95=np.percentile(bd, 97.5) * 100,
               比=1 + pt / base if base > 0 else np.nan, SE=se * 100, MDE=K_MDE * se * 100)
    print(f"  {name}: もと {row['もとの率']:.2f}% 差 {row['差']:+.2f} [{row['lo95']:+.2f}, {row['hi95']:+.2f}] "
          f"比 {row['比']:.2f} MDE {row['MDE']:.2f} n {row['n_1']}/{row['n_0']} 人 {row['人']} 層 {row['層']}", flush=True)
    return row


d = res[res.n_checks > 0].copy() if len(res) else res
OUT = []
if len(d):
    d["g"] = (d.grp == "持つ").astype(int)
    d["st_all"] = "全体"
    print("\n=== (a) 素の比べ ===", flush=True)
    r1 = cmp(d, "ci_fail", "g", "st_all", "user_id", "持つ 対 任せる(素)")
    print("\n=== (b) リポジトリでそろえた比べ ===", flush=True)
    r2 = cmp(d, "ci_fail", "g", "repo_id", "user_id", "持つ 対 任せる(リポジトリでそろえる)")
    OUT = [r for r in (r1, r2) if r]
    # claim 83 の教訓: リポジトリでそろえた版の内訳も出す
    both = d.groupby("repo_id").grp.nunique()
    reps = both[both == 2].index
    if len(reps):
        print(f"\n両方の群を持つリポジトリ {len(reps)}。内訳:", flush=True)
        print(d[d.repo_id.isin(reps)].groupby(["repo_id", "grp"]).agg(n=("ci_fail", "size"), fail=("ci_fail", "sum")), flush=True)
pd.DataFrame(OUT).to_csv("data/derived/ci_merge_type_result.csv", index=False)
print("done", flush=True)

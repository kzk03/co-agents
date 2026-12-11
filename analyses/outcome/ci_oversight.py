"""2026-12-10: 人の介入(拒否・中断)があったセッションの commit は、無かったセッションより実際の CI 失敗率が
低いか——WWW4・claims #37・#41 の核心(人の見張りはコードの質と結びつくか)を、本物の GitHub CI 結果で初めて確かめる。

背景
  WWW4([[人の介入は危なさに向いているか]])は、人の中断・拒否がエージェント自身の記録から測った「危なさ」とは
  結びつかないと示した。claims #37・#41(file_rework 系)は、人のやり方と後の負債の結びつきを 16〜17 版通じて
  決められなかった。[[正の対照を本物の CI 結果で確かめ直す]](主張 81)で、本物の外部記録(CI)を使う道具
  (SHA 抽出・check-runs API)を作った。ここではその道具を使い、「セッションの中で人が一度でも介入した(拒否・
  中断した)ことがある」ことが、そのセッションで書かれたコードの実際の CI 結果と結びつくかを初めて確かめる。
  主張 81 の教訓(素の比べだけでは基本の交絡=リポジトリの選ばれ方を見落とす)を踏まえ、最初からリポジトリで
  そろえた比べも並べて出す。

何をしたか
  1. 成功した git_commit(短い SHA が取れるもの)ごとに、同じセッションでその commit より前に人の介入
     (outcome が rejected・interrupted、plan_approval は別種の判断として除く)が 1 回でもあったか(had_veto)を決めた。
  2. 両群(had_veto=True・False)から commit を無作為に抜き(ci_posctrl.py と同じ型。True 群は 2,520 件中最大
     1,200 件、False 群も最大 1,200 件)、GitHub の commits/{sha}/check-runs を取得(新規。ci_posctrl.py のキャッシュに
     同じ commit があればそれを再利用し、新しい呼び出しはしない)。
  3. 「CI 失敗」= 1 つでも conclusion が failure の check run がある commit(plan_approval は除いた「拒否」の定義、
     FAIL_CONCL は ci_posctrl.py の「failureのみ」版と同じ)。
  4. (a) 素の比べ、(b) リポジトリでそろえた比べ、の両方を人を単位の bootstrap 2000・seed 0 で出した。

使ったデータ
  data/derived/tool_calls_cond.parquet、data/swe-chat/conversations.parquet(tool_result)。
  外部: GitHub REST API v3(api.github.com)、取得日 2026-12-10。ci_posctrl.py のキャッシュ(data/raw/github_checks/)を再利用。

出力
  data/derived/ci_oversight_sample.csv、data/derived/ci_oversight_cmp.csv

再現手順
  docker compose run --rm -T app python analyses/outcome/ci_oversight.py(十数分、トークンが要る)
  NO_FETCH=1 docker compose run --rm -T -e NO_FETCH=1 app python analyses/outcome/ci_oversight.py(キャッシュだけ)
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

# ---------------------------------------------------------------- 1. commit と、その前の人の介入
c = con.sql("""select t.tool_call_id, t.session_id, t.user_id, t.repo_id, t.turn_number, r.content
               from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                 on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
               where t.action = 'git_commit' and not t.is_entireio and t.outcome = 'ok'
               order by t.session_id, t.turn_number, t.tool_call_id""").df()
c["sha"] = c.content.map(lambda s: m.group(1) if (m := SHA_RE.search(s or "")) else None)
c = c[c.sha.notna() & c.repo_id.notna() & c.repo_id.str.contains("/")].copy()
print(f"成功した git_commit(SHA あり) {len(c):,}", flush=True)

veto = con.sql("""select session_id, turn_number from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and outcome in ('rejected', 'interrupted') and action != 'plan_approval'""").df()
veto_by_sess = {s: g.turn_number.to_numpy() for s, g in veto.groupby("session_id")}


def had_veto_before(sid, tn):
    arr = veto_by_sess.get(sid)
    return bool(arr is not None and (arr < tn).any())


c["had_veto"] = [had_veto_before(s, t) for s, t in zip(c.session_id, c.turn_number)]
print(f"介入が前にあった commit {int(c.had_veto.sum())}・無かった {int((~c.had_veto).sum())}", flush=True)

# ---------------------------------------------------------------- 2. 両群から抜く
samp = []
for v in (True, False):
    g = c[c.had_veto == v]
    n = min(MAX_PER_GROUP, len(g))
    samp.append(g.sample(n=n, random_state=SEED))
samp = pd.concat(samp, ignore_index=True)
samp.to_csv("data/derived/ci_oversight_sample.csv", index=False)
print(f"抜いた commit {len(samp):,}(介入あり {int(samp.had_veto.sum())}・無し {int((~samp.had_veto).sum())})", flush=True)

# ---------------------------------------------------------------- 3. GitHub check-runs(ci_posctrl.py と同じ安全な型)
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
    rows.append(dict(repo_id=r.repo_id, sha=r.sha, user_id=r.user_id, had_veto=r.had_veto,
                      n_checks=len(runs), ci_fail=bool(concl & FAIL_CONCL) if runs else None))
    if i % 100 == 0:
        print(f"  {i}/{len(samp)}(呼び出し {calls} 回)", flush=True)

res = pd.DataFrame(rows, columns=["repo_id", "sha", "user_id", "had_veto", "n_checks", "ci_fail"])
print(f"\n取得できた commit {len(res):,}(呼び出し {calls} 回)", flush=True)
if len(res):
    print(f"CI が付いている {int((res.n_checks > 0).sum())}・無い {int((res.n_checks == 0).sum())}", flush=True)
res.to_csv("data/derived/ci_oversight_cmp.csv", index=False)


# ---------------------------------------------------------------- 4. 比べ((a) 素・(b) リポジトリでそろえる)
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
    d["g"] = d.had_veto.astype(int)
    d["y"] = d.ci_fail.astype(float)
    d["st_all"] = "全体"
    print("\n=== (a) 素の比べ ===", flush=True)
    r1 = cmp(d, "y", "g", "st_all", "user_id", "介入あり 対 無し(素)")
    print("\n=== (b) リポジトリでそろえた比べ ===", flush=True)
    r2 = cmp(d, "y", "g", "repo_id", "user_id", "介入あり 対 無し(リポジトリでそろえる)")
    OUT = [r for r in (r1, r2) if r]
pd.DataFrame(OUT).to_csv("data/derived/ci_oversight_result.csv", index=False)
print("done", flush=True)

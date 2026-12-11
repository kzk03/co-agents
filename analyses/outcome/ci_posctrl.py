"""2026-12-10: claims #37・#41(file_rework 系の正の対照)を、本物の GitHub CI 結果(check-runs API)で確かめ直す。

背景
  「テストが落ちたまま commit」対「通ってから commit」という正の対照(本当に質が落ちているはずの比べ)は、
  file_rework 系の印(claim #41)・debt_strict の印(claim #37)のどちらでも、16〜17 版を通じて一貫して差を
  出さなかった。ただし対照そのものが弱い疑い(claim #41 注記: 15 件読むと本当のテスト失敗は 4 件だけ)が
  繰り返し指摘されてきた。ここでは、エージェント側の印(自己申告のテスト結果・手戻りの推定)を一切使わず、
  GitHub の実際の CI 結果(その commit に付いた check-runs の結論)という外部の客観的な記録で、同じ対照を
  もう一度確かめる。「印そのものを作り直す」という claims #37/#41 の積み残しに直接答える。

何をしたか
  1. 成功した git_commit 呼び出し(action='git_commit'、outcome='ok'、is_entireio でない)の tool_result から、
     git の標準出力の形([<branch> <sha>])で短い commit SHA を正規表現で抜いた。
  2. 直前の test_build 呼び出し(同じセッション、それより前の turn_number)の結果に失敗の印があるか
     (FAIL_RE: practice_vs_debt.py のものをそのまま複製。変えていない)で、tested_fail(True/False)を決めた。
     直前にテスト・ビルドの呼び出しが無い commit は除く。
  3. 両群(tested_fail=True・False)から、seed 0 で最大 1,200 件ずつを無作為に抜いた(True 群は 465 件しか無いので全件)。
     2026-12-10 の下調べ(400 件ずつ)では CI が付いている commit が 233/800 しか無く力不足だったため、件数を増やした。
     2026-12-10 の訂正: 最初の実装は SQL の行の並びが実行のたびに変わりうる状態で `sample(random_state=0)` をかけており、
     2 回流しても同じ 800 件にならない再現性のバグがあった(偶然 2 回とも「差あり」に見える結果が出ていた)。
     元の表を `order by session_id, turn_number, tool_call_id` で並べ替えてから抜くよう直し、直した後は 2 回流して
     出力が完全に一致することを確かめた。
  4. GitHub REST API `GET /repos/{owner}/{repo}/commits/{sha}/check-runs` を呼び、個人情報(login・email・本文)は
     保存せず、check run ごとの name・status・conclusion・started_at・completed_at だけを保存した
     (fetch_pr_timeline.py と同じ取得の型: env GITHUB_TOKEN、User-Agent、レート制限で眠る、403/429/5xx は
     指数的に待ってやり直す、通信失敗が続いたものは書かずに次回に回す)。
  5. 「CI 失敗」= 1 つでも conclusion が failure・timed_out・cancelled・action_required の check run がある
     (success・neutral・skipped・stale・None は失敗に数えない)。check-runs が 0 件(CI 未設定・private・404)の
     commit は「CI 無し」として別に数え、比べからは除く。
  6. tested_fail=True 対 False の CI 失敗率を、CI のある commit だけで比べた(人を単位の bootstrap 2000・seed 0)。

使ったデータ
  data/derived/tool_calls_cond.parquet、data/swe-chat/conversations.parquet(tool_result)。
  外部: GitHub REST API v3(api.github.com)、取得日 2026-12-10。

出力
  data/raw/github_checks/{owner}__{repo}__{sha}.json   commit ごとの check-runs(個人情報を除いたもの)
  data/derived/ci_posctrl_sample.csv                    対象の commit(repo, sha, tested_fail, user_id)
  data/derived/ci_posctrl_cmp.csv                       比べの結果

再現手順(リポジトリ直下で)
  docker compose run --rm -T app python analyses/outcome/ci_posctrl.py            (本番、トークンが要る。十数分の見込み)
  NO_FETCH=1 docker compose run --rm -T -e NO_FETCH=1 app python analyses/outcome/ci_posctrl.py   (キャッシュだけ。ネットワークに出ない)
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
MAX_PER_GROUP = 1200  # 2026-12-10: 233/800 しか CI が付いておらず力不足だったため、件数を増やす(失敗群は 465 件全部使い切る)
RAW = "data/raw/github_checks"
os.makedirs(RAW, exist_ok=True)
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

FAIL_RE = (r"(?m)^\s*Exit code [1-9]|\bFAIL(ED|URE)?\b|\b[1-9]\d* (failed|failing|failures?|errors?)\b|error TS\d+|^\s*error(\[\w+\])?:"
           r"|npm ERR!|ERR_PNPM|Traceback \(most recent|BUILD FAILED|_exit=[1-9]|exit (code|status):? [1-9]|^\s*panic:|ERROR task failed")
SHA_RE = re.compile(r"\[\S+\s+([0-9a-f]{7,40})\]")

# ---------------------------------------------------------------- 1. commit と SHA
c = con.sql("""select t.tool_call_id, t.session_id, t.user_id, t.repo_id, t.turn_number, r.content
               from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                 on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
               where t.action = 'git_commit' and not t.is_entireio and t.outcome = 'ok'
               order by t.session_id, t.turn_number, t.tool_call_id""").df()
c["sha"] = c.content.map(lambda s: m.group(1) if (m := SHA_RE.search(s or "")) else None)
c = c[c.sha.notna() & c.repo_id.notna() & c.repo_id.str.contains("/")].copy()
print(f"成功した git_commit {len(c):,}・SHA が取れた {c.sha.notna().sum():,}", flush=True)

# ---------------------------------------------------------------- 2. 直前のテスト・ビルドの失敗(FAIL_RE、practice_vs_debt.py と同一)
tb = con.sql("""select t.session_id, t.turn_number, r.content
                from 'data/derived/tool_calls_cond.parquet' t join 'data/swe-chat/conversations.parquet' r
                  on r.tool_call_id = t.tool_call_id and r.turn_type = 'tool_result'
                where t.action = 'test_build' and not t.is_entireio and t.outcome = 'ok'""").df()
tb["fail"] = tb.content.fillna("").str.contains(FAIL_RE, regex=True)
tb_by_sess = {s: g[["turn_number", "fail"]].to_numpy() for s, g in tb.sort_values(["session_id", "turn_number"]).groupby("session_id")}


def last_test_fail(sid, tn):
    arr = tb_by_sess.get(sid)
    if arr is None:
        return None
    before = arr[arr[:, 0] < tn]
    return bool(before[-1, 1]) if len(before) else None


c["tested_fail"] = [last_test_fail(s, t) for s, t in zip(c.session_id, c.turn_number)]
c = c[c.tested_fail.notna()].copy()
c["tested_fail"] = c["tested_fail"].astype(bool)  # notna 後も object dtype のままだと ~ がビット反転になる
print(f"直前にテスト・ビルドがあった commit {len(c):,}(失敗 {int(c.tested_fail.sum())}・通った {int((~c.tested_fail).sum())})", flush=True)

# ---------------------------------------------------------------- 3. 両群から最大 MAX_PER_GROUP 件を抜く
samp = []
for v in (True, False):
    g = c[c.tested_fail == v]
    n = min(MAX_PER_GROUP, len(g))
    samp.append(g.sample(n=n, random_state=SEED))
samp = pd.concat(samp, ignore_index=True)
samp.to_csv("data/derived/ci_posctrl_sample.csv", index=False)
print(f"抜いた commit {len(samp):,}(失敗群 {int(samp.tested_fail.sum())}・通過群 {int((~samp.tested_fail).sum())})", flush=True)

# ---------------------------------------------------------------- 4. GitHub check-runs を取得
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
    """(status, json)。通信の失敗が続けば (None, None)。fetch_pr_timeline.py の get と同じ型。"""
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


# 2026-12-10 監査後の訂正: 最初は failure・timed_out・cancelled・action_required をまとめて「失敗」としたが、
# cancelled の例を 10 件読むと、素早く次の commit が積まれて前の実行が自動で打ち切られただけの例が複数あり
# (コードの良し悪しと無関係)、素直な「failure」だけに絞った版も必ず併記することにした。
FAIL_CONCL_SETS = {"failureのみ": {"failure"}, "広い版(timed_out・cancelled・action_required を含む)":
                    {"failure", "timed_out", "cancelled", "action_required"}}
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
            runs = None  # 取得の失敗。次回に回す(書かない)
    if runs is None:
        continue
    concl = {x.get("conclusion") for x in runs}
    row = dict(repo_id=r.repo_id, sha=r.sha, user_id=r.user_id, tested_fail=r.tested_fail, n_checks=len(runs))
    for label, s in FAIL_CONCL_SETS.items():
        row[f"ci_fail__{label}"] = bool(concl & s) if runs else None
    rows.append(row)
    if i % 100 == 0:
        print(f"  {i}/{len(samp)}(呼び出し {calls} 回)", flush=True)

cols = ["repo_id", "sha", "user_id", "tested_fail", "n_checks"] + [f"ci_fail__{k}" for k in FAIL_CONCL_SETS]
res = pd.DataFrame(rows, columns=cols)
print(f"\n取得できた commit {len(res):,}(呼び出し {calls} 回)", flush=True)
if len(res):
    print(f"CI が付いている(n_checks>0) {int((res.n_checks > 0).sum())}・無い {int((res.n_checks == 0).sum())}", flush=True)

# ---------------------------------------------------------------- 5. 比べ(CI のある commit だけ、2 つの定義それぞれ)
have_ci = res[res.n_checks > 0].copy() if len(res) else res
if len(have_ci):
    have_ci["tested_fail_int"] = have_ci.tested_fail.astype(int)


def cmp(d, y, g, cluster, label):
    d = d[d[y].notna() & d[g].notna() & d[cluster].notna()].copy()
    ci = pd.factorize(d[cluster], sort=True)[0]
    gi = d[g].astype(int).to_numpy() == 1
    yv = d[y].to_numpy(float)
    nC = ci.max() + 1

    def est(wc):
        w = wc[ci]
        n1, s1 = (w[gi]).sum(), (w[gi] * yv[gi]).sum()
        n0, s0 = (w[~gi]).sum(), (w[~gi] * yv[~gi]).sum()
        if n1 == 0 or n0 == 0:
            return np.nan, np.nan
        return s1 / n1 - s0 / n0, s0 / n0

    pt, base = est(np.ones(nC))
    bs = np.array([est(rng.multinomial(nC, np.ones(nC) / nC).astype(float))[0] for _ in range(B)])
    se = np.nanstd(bs, ddof=1)
    row = dict(定義=label, n_1=int(gi.sum()), k_1=int(yv[gi].sum()), n_0=int((~gi).sum()), k_0=int(yv[~gi].sum()),
               人=int(d[cluster].nunique()), もとの率=base * 100, 差=pt * 100,
               lo95=np.nanpercentile(bs, 2.5) * 100, hi95=np.nanpercentile(bs, 97.5) * 100,
               比=1 + pt / base if base > 0 else np.nan, SE=se * 100, MDE=K_MDE * se * 100)
    print(f"[{label}] CI 失敗率(失敗群 対 通過群): もと {row['もとの率']:.2f}% 差 {row['差']:+.2f} "
          f"[{row['lo95']:+.2f}, {row['hi95']:+.2f}] 比 {row['比']:.2f} MDE {row['MDE']:.2f} "
          f"n {row['k_1']}/{row['n_1']} 対 {row['k_0']}/{row['n_0']} 人 {row['人']}", flush=True)
    return row


out = [cmp(have_ci, f"ci_fail__{label}", "tested_fail_int", "user_id", label)
       for label in FAIL_CONCL_SETS] if len(have_ci) else []
res.to_csv("data/derived/ci_posctrl_cmp.csv", index=False)
pd.DataFrame(out).to_csv("data/derived/ci_posctrl_result.csv", index=False)
print("done", flush=True)

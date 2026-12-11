"""2026-12-10: 人の介入(拒否・中断)は「重要ファイルを触っている」危ない commit でこそ、実際の CI 失敗率を
下げているか——claim #82(介入全体では決められない)と claim #87(重要ファイルだけでは決められない)の、
まだ誰も見ていない**交互作用**(危ない部分集合に絞ると介入の効きが強まるか)を確かめる。

背景
  [[人の介入と本物の CI 結果]](claim 82)は、セッション全体で見た「介入あり 対 無し」の CI 失敗率の差が
  決められないと示した。[[ファイルの重要さと本物の CI 結果]](claim 87)は、「重要ファイルを触っていたか」
  だけでも CI 失敗率は決められないと示した。どちらも marginal(全体平均)の検定であり、「介入が実際に意味を
  持つのは、そもそも危ない場面(重要ファイルを触っている commit)に限られ、そうでない場面では効くはずがない
  のでマージすると埋もれる」という交互作用の可能性をまだ見ていない。これは研究の核心(人の見張りは危ない
  ところに向いているか・効いているか)に、全体平均ではなく部分集合で答える新しい角度。

何をしたか
  1. 成功した git_commit(短い SHA あり)を、claim 87 と同じ決定的な join(session_id を条件に含め、
     (session_id, tool_call_id) ごとに内容が完全に一致する組だけを残す。`having count(distinct content) = 1`)
     で抜き出した(claim 85・87 で見つかった join バグをそもそも踏まない形で最初から書いた)。
  2. 同じセッションでその commit より前に、(a) 人の介入(拒否・中断、plan_approval 除く、claim 82 と同じ定義)
     があったか(had_veto)、(b) file_importance の grp=='重要' の編集があったか(had_important、claim 87 と
     同じ定義)を、それぞれ決めた。
  3. had_important × had_veto の 2×2 の交差表を作り、4 つの区分それぞれから無作為に commit を抜いた
     (各区分最大 900 件、seed 0)。
  4. GitHub の check-runs を取得(ci_posctrl.py 系と同じ安全な型。claims #81〜84・87 で既に取得済みのキャッシュ
     data/raw/github_checks/ を最優先で再利用、無いものだけ新規に呼ぶ)。
  5. 「CI 失敗」= 1 つでも conclusion が failure の check run がある commit。
  6. had_important=True の中での had_veto の効き(diff_important)、had_important=False の中での効き
     (diff_notimportant)、その差(交互作用 = diff_important − diff_notimportant)を、人を単位の bootstrap
     2000・seed 0 で出した(同じ乱数の抜き取りを両方の層に同時に使い、差の分布を正しく出す)。

使ったデータ
  data/derived/tool_calls_cond.parquet、data/derived/file_importance_calls.parquet、
  data/swe-chat/conversations.parquet(tool_result)。
  外部: GitHub REST API v3、取得日 2026-12-10(claims #81〜84・87 のキャッシュを最大限再利用)。

出力
  data/derived/veto_important_sample.csv、data/derived/veto_important_cmp.csv、
  data/derived/veto_important_interaction.csv

再現手順
  docker compose run --rm -T app python analyses/interaction/veto_important_interaction.py(十数分、トークンが要る)
  NO_FETCH=1 docker compose run --rm -T -e NO_FETCH=1 app python analyses/interaction/veto_important_interaction.py(キャッシュだけ)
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
MAX_PER_CELL = 900
RAW = "data/raw/github_checks"
os.makedirs(RAW, exist_ok=True)
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

SHA_RE = re.compile(r"\[\S+\s+([0-9a-f]{7,40})\]")
FAIL_CONCL = {"failure"}

# ---------------------------------------------------------------- 1. commit(claim 87 と同じ、曖昧な join を避ける抽出)
base_n = con.sql("""select count(*) n from 'data/derived/tool_calls_cond.parquet'
                     where action = 'git_commit' and not is_entireio and outcome = 'ok'""").df().n[0]
c = con.sql("""select t.tool_call_id, t.session_id, t.user_id, t.repo_id, t.turn_number, r.content
               from 'data/derived/tool_calls_cond.parquet' t
               join (select session_id, tool_call_id, min(content) content
                     from 'data/swe-chat/conversations.parquet'
                     where turn_type = 'tool_result'
                     group by 1, 2
                     having count(distinct content) = 1) r
                 on r.tool_call_id = t.tool_call_id and r.session_id = t.session_id
               where t.action = 'git_commit' and not t.is_entireio and t.outcome = 'ok'
               order by t.session_id, t.turn_number, t.tool_call_id""").df()
assert len(c) <= base_n, f"join で行が水増しされた({len(c)} > {base_n})"
c["sha"] = c.content.map(lambda s: m.group(1) if (m := SHA_RE.search(s or "")) else None)
c = c[c.sha.notna() & c.repo_id.notna() & c.repo_id.str.contains("/")].copy()
print(f"成功した git_commit(SHA あり) {len(c):,}(join前 {base_n:,})", flush=True)

# ---------------------------------------------------------------- 2. had_veto・had_important
veto = con.sql("""select session_id, turn_number from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and outcome in ('rejected', 'interrupted') and action != 'plan_approval'""").df()
veto_by_sess = {s: g.turn_number.to_numpy() for s, g in veto.groupby("session_id")}
fi = con.sql("""select session_id, turn_number from 'data/derived/file_importance_calls.parquet' where grp = '重要'
                order by session_id, turn_number""").df()
imp_by_sess = {s: g.turn_number.to_numpy() for s, g in fi.groupby("session_id")}


def before(d, sid, tn):
    arr = d.get(sid)
    return bool(arr is not None and (arr < tn).any())


c["had_veto"] = [before(veto_by_sess, s, t) for s, t in zip(c.session_id, c.turn_number)]
c["had_important"] = [before(imp_by_sess, s, t) for s, t in zip(c.session_id, c.turn_number)]
tab = c.groupby(["had_important", "had_veto"]).size()
print(f"2x2 の交差表(commit 数):\n{tab}", flush=True)

# ---------------------------------------------------------------- 3. 各区分から抜く
samp = []
for imp in (True, False):
    for vt in (True, False):
        g = c[(c.had_important == imp) & (c.had_veto == vt)]
        n = min(MAX_PER_CELL, len(g))
        samp.append(g.sample(n=n, random_state=SEED))
samp = pd.concat(samp, ignore_index=True)
samp.to_csv("data/derived/veto_important_sample.csv", index=False)
print(f"抜いた commit {len(samp):,}", flush=True)

# ---------------------------------------------------------------- 4. GitHub check-runs(既存キャッシュ最優先)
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
n_cached = n_new = 0
for i, r in enumerate(samp.itertuples(), 1):
    fn = fname(r.repo_id, r.sha)
    if os.path.exists(fn):
        n_cached += 1
        with open(fn, encoding="utf-8") as f:
            runs = json.load(f)
    elif NO_FETCH:
        runs = None
    else:
        n_new += 1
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
    rows.append(dict(repo_id=r.repo_id, sha=r.sha, user_id=r.user_id, had_important=r.had_important,
                      had_veto=r.had_veto, n_checks=len(runs), ci_fail=bool(concl & FAIL_CONCL) if runs else None))
    if i % 200 == 0:
        print(f"  {i}/{len(samp)}(キャッシュ {n_cached}・新規呼び出し {calls} 回)", flush=True)

res = pd.DataFrame(rows, columns=["repo_id", "sha", "user_id", "had_important", "had_veto", "n_checks", "ci_fail"])
print(f"\n取得できた commit {len(res):,}(キャッシュ利用 {n_cached:,}・新規呼び出し {calls} 回)", flush=True)
res.to_csv("data/derived/veto_important_cmp.csv", index=False)

# ---------------------------------------------------------------- 5. 交互作用(人を単位の bootstrap)
d = res[res.n_checks > 0].copy()
print(f"CI が付いている commit {len(d):,}", flush=True)
for imp in (True, False):
    for vt in (True, False):
        sub = d[(d.had_important == imp) & (d.had_veto == vt)]
        print(f"  重要={imp} 介入={vt}: n={len(sub)} 人={sub.user_id.nunique()} CI失敗率={sub.ci_fail.mean() * 100:.1f}%" if len(sub) else
              f"  重要={imp} 介入={vt}: n=0", flush=True)

users = np.sort(d.user_id.unique())
uidx = np.searchsorted(users, d.user_id.to_numpy())
yv = d.ci_fail.to_numpy(float)
imp_a = d.had_important.to_numpy()
vt_a = d.had_veto.to_numpy()


def stratum_diff(w, imp_mask):
    m = imp_mask
    n1 = (w[m & vt_a]).sum(); s1 = (w[m & vt_a] * yv[m & vt_a]).sum()
    n0 = (w[m & ~vt_a]).sum(); s0 = (w[m & ~vt_a] * yv[m & ~vt_a]).sum()
    if n1 == 0 or n0 == 0:
        return np.nan, np.nan
    return s1 / n1 - s0 / n0, s0 / n0


def est(wc):
    w = wc[uidx]
    d_imp, base_imp = stratum_diff(w, imp_a)
    d_not, base_not = stratum_diff(w, ~imp_a)
    return d_imp, d_not, d_imp - d_not, base_imp, base_not


pt_imp, pt_not, pt_did, base_imp, base_not = est(np.ones(len(users)))
bs = np.array([est(rng.multinomial(len(users), np.ones(len(users)) / len(users)).astype(float)) for _ in range(B)])
OUT = []
for name, col, base in [("重要ファイルあり の中での介入の効き", 0, base_imp),
                         ("重要ファイル無し の中での介入の効き", 1, base_not),
                         ("交互作用(重要ありの効き − 重要無しの効き)", 2, np.nan)]:
    v = bs[:, col]
    v = v[~np.isnan(v)]
    row = dict(名前=name, もとの率=base * 100 if np.isfinite(base) else np.nan,
               差=[pt_imp, pt_not, pt_did][col] * 100,
               lo95=np.percentile(v, 2.5) * 100, hi95=np.percentile(v, 97.5) * 100,
               SE=v.std(ddof=1) * 100, MDE=K_MDE * v.std(ddof=1) * 100, 人=len(users))
    OUT.append(row)
    print(f"  {name}: もと {row['もとの率']:.2f}% 差 {row['差']:+.2f} [{row['lo95']:+.2f}, {row['hi95']:+.2f}] "
          f"MDE {row['MDE']:.2f} 人 {row['人']}", flush=True)

pd.DataFrame(OUT).to_csv("data/derived/veto_important_interaction.csv", index=False)
print("done", flush=True)

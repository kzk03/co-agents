"""2026-12-10: 「重要なファイル」を編集していたことは、実際の GitHub CI 失敗率と結びつくか——本物の CI 結果で確かめる。

背景
  claims #81〜84(ci_posctrl.py・ci_oversight.py・ci_screen_mode.py・ci_merge_type.py)は、「人の見張り」
  (テストが落ちたまま commit・人の介入・確認画面・merge の型)と実際の CI 失敗率の結びつきを、本物の
  GitHub check-runs で確かめてきた(すべて決められない、または交絡で説明できる逆向きの差)。ここでは、
  「人の見張り」ではなく「何を触ったか」という別の切り口を試す: RRR4/BBB5 の file_importance(重要な
  ファイルの束、grp=='重要')を、その commit より前に編集していたことが、実際の CI 失敗率と結びつくか。

何をしたか
  1. 成功した git_commit(短い SHA あり)ごとに、同じセッションでその commit より前(turn_number が小さい)に
     file_importance_calls.parquet の grp=='重要' の編集があったか(had_important)を決めた
     (tested_fail・had_veto と同じ「直前の状態」を見る join パターン)。
  2. 両群(had_important=True・False)から commit を無作為に抜き(各群最大 1,200 件、seed 0。元の表は
     `order by session_id, turn_number, tool_call_id` で並べ替え済みなので、抜き取りは決定的)。
  3. GitHub の check-runs を取得(ci_posctrl.py と全く同じ安全な型: env GITHUB_TOKEN、レート制限で眠る、
     403/429/5xx は指数的に待ってやり直す、個人情報は保存しない。claims #81〜84 のキャッシュと重なる分は
     新しい呼び出し無しで再利用)。
  4. 「CI 失敗」= 1 つでも conclusion が failure の check run がある commit。
  5. (a) 素の比べ、(b) リポジトリでそろえた比べ、の両方を人を単位の bootstrap 2000・seed 0 で出した。
     (b) ではどのリポジトリが差に効いているかも内訳で確認した(claim 83 の教訓)。

  **2026-12-10 途中で見つけた再現性のバグ(claim 81 とは別の原因)**: tool_calls_cond と conversations を
  tool_call_id だけで join すると、特定のセッションで合成 ID(例 "Bash:189")が複数回使い回されているせいで
  行が水増しされる(全体で 20,443 件のはずが 21,264 件に。1 つのリポジトリでは 53→232 件と 4.4 倍)。
  さらに (session_id, tool_call_id) で集約しても、本当に内容が食い違う組が 1,547 組あり(同じ合成 ID が
  別々の呼び出しを指す)、どちらの内容を拾うかが実行ごとに変わって commit の SHA が安定しないと分かった。
  対策: (session_id, tool_call_id) ごとに内容が完全に一致する組だけを残し、本当に曖昧な組は候補から除いた
  (`having count(distinct content) = 1`)。直した後は 2 回流して CSV が完全に一致することを確認した。
  この join パターン(tool_call_id だけでの単純な join)は ci_posctrl.py・ci_oversight.py・ci_screen_mode.py・
  ci_merge_type.py でも使われており、同じ水増し・曖昧さの余地が残っている可能性がある(全体では水増しは
  約 4% と小さいため claims #81〜84 の結論を覆すほどではなさそうだが、未確認)。

使ったデータ
  data/derived/file_importance_calls.parquet、data/derived/tool_calls_cond.parquet、
  data/swe-chat/conversations.parquet(tool_result)。
  外部: GitHub REST API v3、取得日 2026-12-10(claims #81〜84 のキャッシュを一部再利用)。

出力
  data/derived/file_importance_ci_{sample,cmp,result}.csv

再現手順(リポジトリ直下で)
  docker compose run --rm -T app python analyses/outcome/file_importance_ci.py(数分〜十数分、トークンが要る)
  NO_FETCH=1 docker compose run --rm -T -e NO_FETCH=1 app python analyses/outcome/file_importance_ci.py(キャッシュだけ)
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

# ---------------------------------------------------------------- 1. commit と、その前の重要ファイル編集
# 2026-12-10 発見: tool_call_id はプロジェクト全体で一意ではなく(skill の既知の注意点)、特定のセッションで
# 合成 ID(例 "Bash:189")が複数回使い回されている例がある。素朴に tool_call_id だけで conversations と join すると
# 行が水増しされ(全体で 21,264 → 本来 20,443 件のはずが約 4% 増え、1 つのリポジトリでは 53 → 232 件と 4.4 倍に
# 膨れる例もあった)。さらに、(session_id, tool_call_id) で集約しても any_value(content) は非決定的で、
# 本当に内容が食い違う組(1,547 組、同じ ID に 2〜67 種類の違う内容が対応)ではどの内容を拾うかが実行ごとに
# 変わり、2 回流しても同じ SHA が復元できないという再現性のバグにつながっていた(claim 81 で見つけた
# 「行の並びが非決定的」バグとは別の、新しい原因)。
# 対策: (session_id, tool_call_id) ごとに内容が完全に一致する(count(distinct content)=1)組だけを残し、
# 本当に曖昧な(同じ ID が別々の呼び出しを指す)組は、どちらの SHA か原理的に分からないので除く。
base_n = con.sql("""select count(*) n from 'data/derived/tool_calls_cond.parquet'
                     where action = 'git_commit' and not is_entireio and outcome = 'ok'""").df().n[0]
amb_n = con.sql("""select count(*) n from (
                      select session_id, tool_call_id from 'data/swe-chat/conversations.parquet'
                      where turn_type = 'tool_result' group by 1, 2 having count(distinct content) > 1)""").df().n[0]
print(f"tool_call_id が同じセッション内で違う内容を指す(曖昧な)組 {amb_n:,}(これらは除く)", flush=True)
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
print(f"成功した git_commit(SHA あり) {len(c):,}(join前 {base_n:,}、曖昧な組を除いて水増し無しを確認)", flush=True)

fi = con.sql("""select session_id, turn_number from 'data/derived/file_importance_calls.parquet' where grp = '重要'
                order by session_id, turn_number""").df()
imp_by_sess = {s: g.turn_number.to_numpy() for s, g in fi.groupby("session_id")}


def had_important_before(sid, tn):
    arr = imp_by_sess.get(sid)
    return bool(arr is not None and (arr < tn).any())


c["had_important"] = [had_important_before(s, t) for s, t in zip(c.session_id, c.turn_number)]
print(f"重要ファイルの編集が前にあった commit {int(c.had_important.sum())}・無かった {int((~c.had_important).sum())}", flush=True)

# ---------------------------------------------------------------- 2. 両群から抜く
samp = []
for v in (True, False):
    g = c[c.had_important == v]
    n = min(MAX_PER_GROUP, len(g))
    samp.append(g.sample(n=n, random_state=SEED))
samp = pd.concat(samp, ignore_index=True)
samp.to_csv("data/derived/file_importance_ci_sample.csv", index=False)
print(f"抜いた commit {len(samp):,}(重要あり {int(samp.had_important.sum())}・無し {int((~samp.had_important).sum())})", flush=True)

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
    rows.append(dict(repo_id=r.repo_id, sha=r.sha, user_id=r.user_id, had_important=r.had_important,
                      n_checks=len(runs), ci_fail=bool(concl & FAIL_CONCL) if runs else None))
    if i % 100 == 0:
        print(f"  {i}/{len(samp)}(呼び出し {calls} 回)", flush=True)

res = pd.DataFrame(rows, columns=["repo_id", "sha", "user_id", "had_important", "n_checks", "ci_fail"])
print(f"\n取得できた commit {len(res):,}(呼び出し {calls} 回)", flush=True)
if len(res):
    print(f"CI が付いている {int((res.n_checks > 0).sum())}・無い {int((res.n_checks == 0).sum())}", flush=True)
res.to_csv("data/derived/file_importance_ci_cmp.csv", index=False)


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
    d["g"] = d.had_important.astype(int)
    d["st_all"] = "全体"
    print("\n=== (a) 素の比べ ===", flush=True)
    r1 = cmp(d, "ci_fail", "g", "st_all", "user_id", "重要あり 対 無し(素)")
    print("\n=== (b) リポジトリでそろえた比べ ===", flush=True)
    r2 = cmp(d, "ci_fail", "g", "repo_id", "user_id", "重要あり 対 無し(リポジトリでそろえる)")
    OUT = [r for r in (r1, r2) if r]
    both = d.groupby("repo_id").had_important.nunique()
    reps = both[both == 2].index
    if len(reps):
        print(f"\n両方の群を持つリポジトリ {len(reps)}。内訳:", flush=True)
        print(d[d.repo_id.isin(reps)].groupby(["repo_id", "had_important"]).agg(n=("ci_fail", "size"), fail=("ci_fail", "sum")), flush=True)
pd.DataFrame(OUT).to_csv("data/derived/file_importance_ci_result.csv", index=False)
print("done", flush=True)

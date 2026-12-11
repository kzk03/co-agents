"""主張 33「merge は人が最後まで持つ判断」への査読の指摘「人に残るのは判断ではなく CI 待ち・branch protection の流れでは」の確かめ。

何をしたか
  0. PR の母集団と分け方は familiarity.py の「merge の持ち越し」と同じ(self_merge_prs.csv の unknown を除き、PR 6 本以上のリポジトリを
     merge の時刻の真ん中で前半・後半に分ける)。前半の human_merged の平均 h1 ≥ 0.8 = 人が持つ、≤ 0.2 = 任せる、ほか = 分け合う。
  1. CI の有無(手元のクローン、外部に問い合わせない。blobless のため workflow の中身は git が必要なときに GitHub から取る):
     PR ごとに、既定の枝(HEAD)で merge の時刻の直前の commit(git rev-list -1 --before=merged_at-1s HEAD)の .github/workflows/*.y(a)ml を読み、
     on: の中身で
       ci_pr   = pull_request / pull_request_target / merge_group で動く workflow がある
       ci_push = push で、branches の絞り込みが無い(または * を含む)workflow がある(PR の枝への push でも動く)
       ci      = ci_pr か ci_push(PR の画面に Actions のチェックが出る)
     リポジトリの CI の有無 = そのリポジトリの PR の半分以上で ci(クローンが無い/読めないリポジトリは「不明」)。
     CI のある・無いリポジトリそれぞれで「前半に人が持つ → 後半も持つ(h2 ≥ 0.8)」の割合と基準(全リポジトリで h2 ≥ 0.8 の割合)を出す。
     あわせて PR 単位で、merge の時刻(セッションの最後の記録 en から merged_at まで)の分布を CI の有無で比べる。
  2. GitHub の公開 REST API(認証なし、60 回/時)で標本の PR を取る(seed 0):
       人が持つリポジトリの human_merged から各 2 本、任せるリポジトリの agent_merged から各 1 本、分け合うリポジトリの human_merged・agent_merged から各 1 本
       (上限 N_MAX 本。PER_KEEP などは環境変数で変えられる)。
     PR ごとに 2 回:
       GET https://api.github.com/repos/{owner}/{name}/issues/{n}/timeline?per_page=100
         → reviewed イベント(state = APPROVED / CHANGES_REQUESTED / COMMENTED、submitted_at)、committed イベントの sha の最後(= 最後の head)、
            merged イベントの created_at(GitHub の merge 時刻)
       GET https://api.github.com/repos/{owner}/{name}/commits/{head_sha}/check-runs?per_page=100
         → check run の started_at・completed_at・name・app.slug・conclusion
     外部に送るのは owner/name・PR 番号・commit の sha だけ。書き込みはしない。commit statuses(古い形式。Vercel など)は取っていない。
     比べるもの(PR ごと):
       has_checks     = head に check run がある
       ci_running_end = セッションの最後の記録 en の時点で、始まっていて終わっていない check run がある
       ci_after_end   = 最後の check run の完了 > en(セッションが CI の終わる前に終わった)
       ci_to_merge    = merge の時刻 − merge 前に終わった check run の最後の完了(分)
       merged_before_ci = merge の時刻 < 最後の check run の完了(CI を待たずに merge)
       approved       = merge 前に APPROVED の review がある / reviewed = 何らかの review がある
     human_merged と agent_merged、人が持つリポジトリとほかで並べる。
  3. 説明できる部分とできない部分: CI の無いリポジトリで人が持つ、CI が済んで(セッションも終わって)から人が merge するまでの時間、
     セッション中に CI が済んでいたのに人が merge した、を数える。

使ったデータ
  data/derived/self_merge_prs.csv(analyses/humanmd/self_merge.py の出力)、data/repos/*.git と data/repos/_status.csv(pipeline/clone_repos.py)
  外部: GitHub REST API v3(api.github.com、認証なし)の issues/{n}/timeline と commits/{sha}/check-runs。取得日 2026-12-04。

出力
  data/raw/github_ci/{owner}__{name}__{n}.timeline.json、{owner}__{name}__{sha}.checks.json  取得した生の JSON(キャッシュ)
  data/derived/merge_ci_prs.csv      PR ごとの CI の有無(手元のクローン)と時刻
  data/derived/merge_ci_repos.csv    リポジトリごとの h1・h2・型・CI の有無
  data/derived/merge_ci_api.csv      API の標本の PR ごとの結果

再現手順(リポジトリ直下で)
  docker compose run --rm -T app python analyses/validation/merge_ci.py
  (上限に当たると reset まで眠って続ける。途中で止めてもキャッシュから続きを取る。取らずに集計だけなら NO_FETCH=1。
   workflow の判定は data/raw/github_ci/workflows_cache.json にキャッシュする。)

結果(2026-12-04 実行。API は回数制限のため途中で止め、取れた分で集計)
  - 6 本以上の 50 リポジトリ(人が持つ 28 / 任せる 15 / 分け合う 7)。CI あり(不明を除く)は人が持つ 85%(22/26)、任せる 79%(11/14)、分け合う 100%(6/6)。不明 4(クローンが無い・読めない)。
  - 層別: CI あり 39 リポジトリで前半に人が持つ 22 → 後半も 22/22(基準 59%)。CI なし 7 で 4 → 4/4(基準 57%)。不明 4 で 2 → 2/2。
    pull_request で動く CI だけで分けても同じ(22/22、4/4)。
  - 人が持つリポジトリの人の merge のセッションの終わりから merge まで(中央値): CI あり 8.7 分(474 本)、CI なし 1.8 分(44 本)。
    CI なしでもセッション中 41%・30 分以内 23% で、短い間隔は CI 待ちだけでは生まれない。
  - API の標本 85 本のうち取れたのは 59(timeline 200 が 55、404 が 4)、未取得 26(任せる・agent 12、分け合う 14)。merged を確かめた 52(人が持つ・human 49、任せる・agent 3)。
    クローンでの CI の判定と check run の有無は合う(CI ありとした 43 本の 95% に check run、なしとした 6 本は 0%)。
  - 人の merge 49: check run なし 8、CI がセッション中に済んでいた 12、セッションの終わりの 5 分より後に CI が始まった(後から push)13、
    CI 待ちの筋(終わりまでに CI が始まり、終わりの後に完了し、完了から 30 分以内に merge)に合う 11(22%)、CI の終わりを待たずに merge 9。
    セッションの終わりに CI が動いていた 12%。CI の完了から merge まで中央値 2.6 分、1 時間超 8。review の APPROVED 16%(人の承認 12%)、何らかの review 45%(人 18%)、
    merge queue 8%、auto-merge 4%。エージェントの merge は 3 本しか取れず比べられない。
"""
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import yaml

NO_FETCH = os.environ.get("NO_FETCH") == "1"
PER_KEEP = int(os.environ.get("PER_KEEP", 2))
N_MAX = int(os.environ.get("N_MAX", 90))
RAW = "data/raw/github_ci"
os.makedirs(RAW, exist_ok=True)
UA = {"User-Agent": "research-script", "Accept": "application/vnd.github+json"}
pd.set_option("display.width", 250)

# ---------- 0. PR と分け方 ----------
pr = pd.read_csv("data/derived/self_merge_prs.csv")
pr = pr[~pr.unknown.astype(bool)].copy()
for c in ["merged_at", "st", "en"]:
    pr[c] = pd.to_datetime(pr[c], utc=True, format="mixed")
pr = pr.sort_values(["repo", "merged_at", "n"], kind="stable")
pr["i"] = pr.groupby("repo").cumcount()
pr["nr"] = pr.groupby("repo").n.transform("size")
pr["half"] = np.where(pr.i < pr.nr / 2, "h1", "h2")
q = pr[pr.nr >= 6].copy()
hh = q.groupby(["repo", "half"]).human_merged.mean().unstack().dropna()
hh["type"] = np.where(hh.h1 >= 0.8, "人が持つ", np.where(hh.h1 <= 0.2, "任せる", "分け合う"))
q["type"] = q.repo.map(hh.type)
print(f"PR {len(pr)}、6 本以上のリポジトリ {len(hh)}(PR {len(q)}): {hh.type.value_counts().to_dict()}")

# ---------- 1. 手元のクローンで CI の有無 ----------
st = pd.read_csv("data/repos/_status.csv")
path = {str(r).lower(): p for r, p in zip(st.repo_id, st.path)}
path.update({u.removeprefix("https://github.com/").lower(): p for u, p in zip(st.url, st.path)})
WC = f"{RAW}/workflows_cache.json"
wcache = json.load(open(WC)) if os.path.exists(WC) else {}


def git(p, *a):
    r = subprocess.run(["git", "-c", "safe.directory=*", "--git-dir", p, *a], capture_output=True, text=True, timeout=600,
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    return r.stdout if r.returncode == 0 else None


def triggers(text):
    try:
        y = yaml.safe_load(text)
    except Exception:
        return None
    if not isinstance(y, dict):
        return None
    on = y.get("on", y.get(True))
    if isinstance(on, str):
        on = {on: None}
    elif isinstance(on, list):
        on = {k: None for k in on}
    elif not isinstance(on, dict):
        return None
    pr_ = any(k in on for k in ("pull_request", "pull_request_target", "merge_group"))
    push = False
    if "push" in on:
        v = on["push"] or {}
        br = v.get("branches") if isinstance(v, dict) else None
        push = br is None or any("*" in str(b) for b in (br if isinstance(br, list) else [br]))
        if isinstance(v, dict) and br is None and v.get("tags") is not None and "branches-ignore" not in v:
            push = False  # タグだけで動く
    return pr_, push


blob_cache = wcache.setdefault("blobs", {})
commit_cache = wcache.setdefault("commits", {})


def ci_at(repo, when):
    p = path.get(repo.lower())
    if not p or not os.path.isdir(p):
        return None
    key = f"{repo}@{when.isoformat()}"
    if key in commit_cache:
        return commit_cache[key]
    c = git(p, "rev-list", "-1", f"--before={(when - pd.Timedelta(seconds=1)).isoformat()}", "HEAD")
    if not c or not c.strip():
        commit_cache[key] = None
        return None
    c = c.strip()
    ls = git(p, "ls-tree", c, ".github/workflows/") or ""
    pr_ = push = False
    n_wf = 0
    for line in ls.splitlines():
        meta, name = line.split("\t", 1)
        if not name.endswith((".yml", ".yaml")):
            continue
        sha = meta.split()[2]
        if sha not in blob_cache:
            t = git(p, "cat-file", "-p", sha)
            blob_cache[sha] = list(triggers(t)) if t is not None and triggers(t) is not None else None
        tr = blob_cache[sha]
        n_wf += 1
        if tr:
            pr_ |= tr[0]
            push |= tr[1]
    commit_cache[key] = dict(commit=c, n_wf=n_wf, ci_pr=pr_, ci_push=push)
    return commit_cache[key]


t0 = time.time()
rows = []
for k, x in enumerate(q.itertuples()):
    r = ci_at(x.repo, x.merged_at)
    rows.append(dict(repo=x.repo, n=x.n, ok=r is not None, n_wf=(r or {}).get("n_wf"), ci_pr=(r or {}).get("ci_pr"), ci_push=(r or {}).get("ci_push")))
    if k % 200 == 0:
        json.dump(wcache, open(WC, "w"))
        print(f"  workflow の判定 {k}/{len(q)}({time.time() - t0:.0f} 秒)", flush=True)
json.dump(wcache, open(WC, "w"))
W = pd.DataFrame(rows)
q = q.merge(W, on=["repo", "n"], how="left")
q["ci"] = q.ok & (q.ci_pr.fillna(False).astype(bool) | q.ci_push.fillna(False).astype(bool))
q["gap_min"] = (q.merged_at - q.en).dt.total_seconds() / 60
q.drop(columns=["subj", "author"], errors="ignore").to_csv("data/derived/merge_ci_prs.csv", index=False)

rc = q.groupby("repo").agg(ok=("ok", "mean"), ci=("ci", "mean"), ci_pr=("ci_pr", lambda s: s.fillna(False).astype(bool).mean()))
hh = hh.join(rc)
hh["ci_class"] = np.where(hh.ok < 0.5, "不明", np.where(hh.ci >= 0.5, "CI あり", "CI なし"))
hh.to_csv("data/derived/merge_ci_repos.csv")

print("\n[1] リポジトリの型ごとの CI の有無(リポジトリ数):")
print(pd.crosstab(hh.type, hh.ci_class, margins=True).to_string())
print("CI ありの割合(不明を除く):", (hh[hh.ci_class != "不明"].groupby("type").ci_class.apply(lambda s: (s == "CI あり").mean()) * 100).round(0).to_dict())
print("\n[1] 層別: 前半に人が持つ → 後半も持つ(h2 ≥ 0.8)、基準 = その層の全リポジトリで h2 ≥ 0.8")
for c in ["CI あり", "CI なし", "不明"]:
    s = hh[hh.ci_class == c]
    k = s[s.type == "人が持つ"]
    d = s[s.type == "任せる"]
    print(f"  {c}: リポジトリ {len(s)}、前半に人が持つ {len(k)} → 後半も {int((k.h2 >= 0.8).sum())}/{len(k)}; 任せる {len(d)} → 後半も任せる "
          f"{int((d.h2 <= 0.2).sum())}/{len(d)}; 基準 {(s.h2 >= 0.8).mean() * 100:.0f}%({int((s.h2 >= 0.8).sum())}/{len(s)})")
print("\n[1] PR 単位: human_merged の割合とセッションの最後から merge まで(分、中央値)を CI の有無で:")
g = q[q.ok].groupby("ci").agg(PR=("n", "size"), human=("human_merged", "mean"))
g["gap_med_human"] = q[q.ok & q.human_merged].groupby("ci").gap_min.median()
g["gap_med_agent"] = q[q.ok & q.agent_merged].groupby("ci").gap_min.median()
print(g.round(2).to_string())
print("人が持つリポジトリの human_merged:", q[(q.type == "人が持つ") & q.human_merged & q.ok].groupby("ci").gap_min.describe().round(1).to_string())
hp = q[(q.type == "人が持つ") & q.human_merged & q.ok]
print("人が持つリポジトリの human_merged の、セッションの終わりから merge まで(割合): ",
      {c: {"セッション中(<0)": round((g_.gap_min < 0).mean(), 2), "0〜30 分": round(g_.gap_min.between(0, 30).mean(), 2),
           "30 分〜24 時間": round(g_.gap_min.between(30, 1440, inclusive="right").mean(), 2), "24 時間超": round((g_.gap_min > 1440).mean(), 2)}
       for c, g_ in hp.groupby("ci")})
# 厳しめの CI の定義(pull_request で動く workflow があるものだけ)での層別
hh["ci_pr_class"] = np.where(hh.ok < 0.5, "不明", np.where(hh.ci_pr >= 0.5, "PR で動く CI あり", "PR で動く CI なし"))
for c in ["PR で動く CI あり", "PR で動く CI なし"]:
    s = hh[hh.ci_pr_class == c]
    k = s[s.type == "人が持つ"]
    print(f"  [厳しめ] {c}: リポジトリ {len(s)}、前半に人が持つ {len(k)} → 後半も {int((k.h2 >= 0.8).sum())}/{len(k)}; 基準 {(s.h2 >= 0.8).mean() * 100:.0f}%")
print("CI なしで人が持つリポジトリ:", hh[(hh.ci_class == "CI なし") & (hh.type == "人が持つ")].index.tolist())


# ---------- 2. API の標本 ----------
def get(url):
    while True:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            rem, reset = e.headers.get("X-RateLimit-Remaining"), e.headers.get("X-RateLimit-Reset")
            if e.code in (403, 429) and rem == "0" and reset:
                wait = max(0, int(reset) - time.time()) + 5
                print(f"  上限。{wait / 60:.0f} 分待つ", flush=True)
                time.sleep(wait)
                continue
            return e.code, None
        except (urllib.error.URLError, TimeoutError) as e:
            print("  通信の失敗", e, "。60 秒後にやり直す", flush=True)
            time.sleep(60)


def fetch(f, url):
    if os.path.exists(f):
        return json.load(open(f))
    if NO_FETCH:
        return None
    code, js = get(url)
    d = {"status": code, "fetched_at": datetime.now(timezone.utc).isoformat(), "data": js}
    json.dump(d, open(f, "w"))
    return d


Q = q.assign(kind=np.where(q.human_merged, "human", np.where(q.agent_merged, "agent", "other")))
parts = [Q[(Q.type == "人が持つ") & (Q.kind == "human")].sample(frac=1, random_state=0).groupby("repo").head(PER_KEEP),
         Q[(Q.type == "任せる") & (Q.kind == "agent")].sample(frac=1, random_state=0).groupby("repo").head(1),
         Q[(Q.type == "分け合う") & (Q.kind != "other")].sample(frac=1, random_state=0).groupby(["repo", "kind"]).head(1)]
S = pd.concat(parts).head(N_MAX)
print(f"\n[2] API の標本 {len(S)} 本: {S.groupby(['type', 'kind']).size().to_dict()}")
done = 0
for x in S.itertuples():
    base = f"{RAW}/{x.repo.replace('/', '__')}__{x.n}"
    d = fetch(base + ".timeline.json", f"https://api.github.com/repos/{x.repo}/issues/{x.n}/timeline?per_page=100")
    if d and d["status"] == 200 and isinstance(d["data"], list):
        shas = [e.get("sha") for e in d["data"] if e.get("event") == "committed" and e.get("sha")]
        if shas:
            fetch(f"{RAW}/{x.repo.replace('/', '__')}__{shas[-1]}.checks.json",
                  f"https://api.github.com/repos/{x.repo}/commits/{shas[-1]}/check-runs?per_page=100")
    done += 1
    if done % 10 == 0:
        print(f"  取得 {done}/{len(S)}", flush=True)

ts = lambda v: pd.to_datetime(v, utc=True) if v else pd.NaT  # noqa: E731
rows = []
for x in S.itertuples():
    base = f"{RAW}/{x.repo.replace('/', '__')}__{x.n}"
    f = base + ".timeline.json"
    if not os.path.exists(f):
        continue
    d = json.load(open(f))
    tl = d["data"] if isinstance(d["data"], list) else []
    merged = [e for e in tl if e.get("event") == "merged"]
    m_at = ts(merged[-1]["created_at"]) if merged else x.merged_at
    revs = [e for e in tl if e.get("event") == "reviewed" and e.get("submitted_at")]
    revs_b = [e for e in revs if ts(e["submitted_at"]) <= m_at]
    shas = [e.get("sha") for e in tl if e.get("event") == "committed" and e.get("sha")]
    runs = []
    if shas:
        cf = f"{RAW}/{x.repo.replace('/', '__')}__{shas[-1]}.checks.json"
        if os.path.exists(cf):
            cd = json.load(open(cf))
            runs = (cd["data"] or {}).get("check_runs", []) if cd["status"] == 200 else []
    runs = [r for r in runs if not r.get("started_at") or ts(r["started_at"]) <= m_at]  # merge の後に始まったものは除く
    isbot = lambda u: (u or {}).get("type") == "Bot" or str((u or {}).get("login", "")).endswith("[bot]")  # noqa: E731
    sa = [ts(r["started_at"]) for r in runs if r.get("started_at")]
    ca = [ts(r["completed_at"]) for r in runs if r.get("completed_at")]
    ca_b = [c for c in ca if c <= m_at]
    last = max(ca) if ca else pd.NaT
    last_b = max(ca_b) if ca_b else pd.NaT
    run_end = any(r.get("started_at") and ts(r["started_at"]) <= x.en and (not r.get("completed_at") or ts(r["completed_at"]) > x.en) for r in runs)
    rows.append(dict(repo=x.repo, n=x.n, type=x.type, kind=x.kind, ci_local=x.ci, timeline_status=d["status"], github_merged=bool(merged),
                     merged_at=m_at, st=x.st, en=x.en, n_checks=len(runs), apps="|".join(sorted({(r.get("app") or {}).get("slug", "") for r in runs})),
                     has_checks=len(runs) > 0, first_start=min(sa) if sa else pd.NaT, last_complete=last,
                     ci_running_end=run_end, ci_after_end=bool(ca) and last > x.en,
                     merged_before_ci=bool(ca) and m_at < last, ci_to_merge_min=(m_at - last_b).total_seconds() / 60 if ca_b else np.nan,
                     end_to_merge_min=(m_at - x.en).total_seconds() / 60,
                     ci_done_in_session=bool(ca) and last <= x.en,
                     reviewed=len(revs_b) > 0, approved=any(str(e.get("state")).upper() == "APPROVED" for e in revs_b),
                     approved_human=any(str(e.get("state")).upper() == "APPROVED" and not isbot(e.get("user")) for e in revs_b),
                     reviewed_human=any(not isbot(e.get("user")) for e in revs_b),
                     merge_queue=any(e.get("event") == "added_to_merge_queue" for e in tl),
                     auto_merge=any(str(e.get("event", "")).startswith("auto_") for e in tl),
                     review_states="|".join(str(e.get("state", "")).upper() for e in revs_b)))
A = pd.DataFrame(rows)
A.to_csv("data/derived/merge_ci_api.csv", index=False)
if A.empty:
    raise SystemExit("API の結果が無い")
A = A[(A.timeline_status == 200) & A.github_merged]
A["grp"] = A.type + "・" + A.kind
# CI 待ちの筋に合う = セッションの終わり(+5 分)までに CI が始まり、終わりの後に完了し、完了から 30 分以内に merge
A["ci_start_after_end"] = A.has_checks & (A.first_start > A.en + pd.Timedelta(minutes=5))
A["ci_wait_fit"] = A.has_checks & ~A.ci_start_after_end & A.ci_after_end & (A.ci_to_merge_min <= 30)
print(f"\n[2] 取れた PR(timeline 200 かつ merged){len(A)}")


def tab(D):
    hc = D[D.has_checks]
    return pd.Series(dict(PR=len(D), checks_あり=D.has_checks.mean(), approved=D.approved.mean(), approved_人=D.approved_human.mean(),
                          reviewed=D.reviewed.mean(), reviewed_人=D.reviewed_human.mean(), merge_queue=D.merge_queue.mean(), auto_merge=D.auto_merge.mean(),
                          終わりにCIが動いていた=hc.ci_running_end.mean() if len(hc) else np.nan,
                          CIの完了が終わりより後=hc.ci_after_end.mean() if len(hc) else np.nan,
                          CIの完了がセッション中=hc.ci_done_in_session.mean() if len(hc) else np.nan,
                          CIを待たずmerge=hc.merged_before_ci.mean() if len(hc) else np.nan,
                          CI完了からmerge_中央分=hc.ci_to_merge_min.median() if len(hc) else np.nan,
                          終わりからmerge_中央分=D.end_to_merge_min.median()))


print(A.groupby("kind").apply(tab, include_groups=False).round(2).to_string())
print(A.groupby("grp").apply(tab, include_groups=False).round(2).to_string())
H = A[A.kind == "human"]
hc = H[H.has_checks]
print(f"\n[3] 人の merge {len(H)}: checks なし {int((~H.has_checks).sum())}; checks あり {len(hc)} のうち "
      f"セッションの終わりに CI が動いていた {int(hc.ci_running_end.sum())}、CI の完了がセッションの終わりより後 {int(hc.ci_after_end.sum())}、"
      f"CI がセッション中に済んでいた {int(hc.ci_done_in_session.sum())}; CI 完了から merge まで 10 分超 {int((hc.ci_to_merge_min > 10).sum())}、"
      f"1 時間超 {int((hc.ci_to_merge_min > 60).sum())}、24 時間超 {int((hc.ci_to_merge_min > 1440).sum())}; approved {int(H.approved.sum())}")
cw = (~H.has_checks) | H.ci_done_in_session | (H.ci_to_merge_min > 60)
print(f"CI 待ちでは説明しにくい人の merge(checks なし、またはセッション中に CI が済んでいた、または CI 完了から 1 時間超): {int(cw.sum())}/{len(H)}")
print(f"人の merge の内訳: CI 待ちの筋に合う {int(H.ci_wait_fit.sum())}/{len(H)}; checks なし {int((~H.has_checks).sum())}; "
      f"CI がセッション中に済んでいた {int(H.ci_done_in_session.sum())}; CI がセッションの終わりの 5 分より後に始まった(後から push) {int(H.ci_start_after_end.sum())}; "
      f"CI の終わりを待たずに merge {int(H.merged_before_ci.sum())}; ほか {int((H.has_checks & ~H.ci_wait_fit & ~H.ci_done_in_session & ~H.ci_start_after_end).sum())}")
for k_, D in A.groupby("kind"):
    print(f"  {k_}: CI 待ちの筋に合う {D.ci_wait_fit.mean() * 100:.0f}%、CI がセッション中に済んでいた {D.ci_done_in_session.mean() * 100:.0f}%、"
          f"checks なし {(~D.has_checks).mean() * 100:.0f}%、approved {D.approved.mean() * 100:.0f}%(n={len(D)})")
print("check run の app:", A.apps.str.split("|").explode().value_counts().head(10).to_dict())

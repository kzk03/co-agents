"""主張 33「merge は人が最後まで持つ」の弱点の確かめ: 「人が merge した」(human_merged = 手元の会話ログにエージェントの merge が無い)の PR は、
GitHub 上で本当に人のアカウントが手で merge したか。ログに残らない自動の merge(auto-merge、bot・CI による merge)がどれだけ混ざるかを見る。

何をしたか
  1. 取りに行く PR を決める(data/derived/self_merge_prs.csv、unknown を除く)
     - 標本 A: human_merged から 40、agent_merged から 40(random_state=0)。
     - 標本 B: familiarity.py の「merge の持ち越し」と同じ分け方(PR 6 本以上のリポジトリを merge の時刻の真ん中で前半・後半に分け、
       前半の human_merged の割合 h1 ≥ 0.8)の 28 リポジトリから、リポジトリごとに最大 PER_REPO 本(random_state=0)。
       全 564 本は認証なしの上限(60 回/時)で 10 時間かかるため絞った。PER_REPO を上げて再実行すれば足りない分だけ取りに行く。
  2. GitHub の公開 REST API(認証なし。gh コマンドはホストに無い)で、PR ごとに
       GET https://api.github.com/repos/{owner}/{name}/issues/{n}/events?per_page=100
     を取る。merged イベントの actor(= merge した人。merged_by と同じ)とその type(User / Bot)、performed_via_github_app、
     auto_merge_enabled / auto_squash_enabled / auto_rebase_enabled イベント(auto-merge の予約。merge 後の PR では pulls の auto_merge 欄は
     空になるためイベントで見る)の有無と actor。merged イベントが無ければ (#N) は PR でない(issue 番号など)か、squash でない。
     PR を出した人(user.login)は search API(別枠 10 回/分)で
       GET https://api.github.com/search/issues?q=repo:{owner}/{name}+is:pr+is:merged&per_page=100&page=k
     からリポジトリごとにまとめて取る(最大 10 ページ)。
     外部に送るのは owner/name と PR 番号だけ(研究者・利用者の名前やメールは送らない)。
  3. 比べる: merge した人が Bot か、GitHub App 経由か、auto-merge の予約があったか、merge した人 = 手元の記録の人(user_id)か、
     = PR を出した人か、= リポジトリの持ち主(owner)か。標本 A を human_merged / agent_merged で並べる。
     標本 B では、自動の merge(Bot・App・auto-merge)を「ログに残らないエージェントの merge だったかもしれない」とみなした最悪の場合に、
     28 リポジトリの後半の割合 h2 がどう変わるかを見積もる(リポジトリごとの自動の割合を後半の human_merged から引く)。
     あわせて、手元の時刻(self_merge_prs.csv の timing: セッション中 / 終了後 24 時間内 / それ以降)の分布を出す。

使ったデータ
  data/derived/self_merge_prs.csv(analyses/humanmd/self_merge.py の出力)
  外部: GitHub REST API v3(api.github.com、認証なし)の issues/{n}/events と search/issues。取得日 2026-12-04。

出力
  data/raw/github_pr/{owner}__{name}__{n}.events.json  取得した生の JSON(キャッシュ。あれば取りに行かない)
  data/raw/github_pr/search__{owner}__{name}.json        PR を出した人の一覧(キャッシュ)
  data/derived/merge_by_github.csv                       PR ごとの結果(sample, repo, n, human_merged, agent_merged, merged, merger, merger_type,
                                                         via_app, auto_merge, auto_by, pr_author, owner, user_id, timing, ...)

再現手順(リポジトリ直下で)
  docker compose run --rm -T app python analyses/validation/merge_by_github.py
  (コンテナからネットワークに出られる。上限に当たると reset の時刻まで眠って続けるので、全部で数時間かかる。途中で止めても
   data/raw/github_pr/ のキャッシュから続きを取る。取らずに集計だけするなら環境変数 NO_FETCH=1。)
  コンテナから出られない環境では、ホストで同じ URL を curl -s で data/raw/github_pr/ の同じファイル名に保存し、NO_FETCH=1 で集計だけ Docker で行う。

結果(2026-12-04 取得・実行。PR 158 本、取得 200 が 152・404 が 12(リポジトリが消えたか非公開))
  - Bot・GitHub App による merge は 0(標本 A・B とも)。merge した人はすべて User。
  - 標本 A: human_merged 40 → merged イベントあり 92%、auto-merge の予約 1(2%、チームのリポジトリで別の人が予約)、merge した人 = 記録の人 88%。
    agent_merged 40 → merged 92%、auto-merge 25%(エージェントが gh pr merge --auto を人のアカウントで実行したもの)、merge した人 = 記録の人 90%。
    つまり merged_by では人とエージェントを分けられない(どちらも記録の人のアカウント)。確かめられるのは「ログの外の自動の merge」の混入だけ。
  - 標本 B(28 リポジトリ × 最大 3 本 = 84): auto-merge 5 本(3 リポジトリ)。うち 3 本(prairielearn/prairielearn、spiceai/spiceai)は記録の人と別の
    チームの人が予約・merge(人の判断)。記録の人が自分で予約したのは spiceai/spicebench の 2 本だけ(ログに残らないエージェントの予約の可能性あり)。
    最悪の見積もり(自動をすべてエージェントとみなす)で 28 → 25、記録の人の予約だけを数えると 28 → 27。
  - 別の誤り: panesofglass/hevy-planner の 3 本は merged イベントが無く issue が commit で閉じられたもの((#N) が PR でない。human_merged_strict は 0)。
  - 28 リポジトリの human_merged 542 本の merge の時刻(手元): セッション中 23%、終了後 24 時間内 65%、それ以降 12%。
"""
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

import numpy as np
import pandas as pd

PER_REPO = int(os.environ.get("PER_REPO", 3))
NO_FETCH = os.environ.get("NO_FETCH") == "1"
RAW = "data/raw/github_pr"
OUT = "data/derived/merge_by_github.csv"
os.makedirs(RAW, exist_ok=True)
UA = {"User-Agent": "research-script", "Accept": "application/vnd.github+json"}

# ---- 1. 取りに行く PR ----
pr = pd.read_csv("data/derived/self_merge_prs.csv")
pr = pr[~pr.unknown.astype(bool)].copy()
pr["merged_at"] = pd.to_datetime(pr.merged_at, utc=True)
pr = pr.sort_values(["repo", "merged_at", "n"], kind="stable")
pr["i"] = pr.groupby("repo").cumcount()
pr["nr"] = pr.groupby("repo").n.transform("size")
pr["half"] = np.where(pr.i < pr.nr / 2, "h1", "h2")
q = pr[pr.nr >= 6]
hh = q.groupby(["repo", "half"]).human_merged.mean().unstack().dropna()
keep = hh[hh.h1 >= 0.8]
print(f"PR {len(pr)}、6 本以上のリポジトリ {len(hh)}、前半に人が持つ {len(keep)}(PR {int(pr.repo.isin(keep.index).sum())})"
      f" → 後半も持つ {(keep.h2 >= 0.8).mean() * 100:.0f}%")

A = pd.concat([pr[pr.human_merged].sample(40, random_state=0), pr[pr.agent_merged].sample(40, random_state=0)]).assign(sample="A")
B = pr[pr.repo.isin(keep.index)].sample(frac=1, random_state=0).groupby("repo").head(PER_REPO).assign(sample="B")
T = pd.concat([A, B]).drop_duplicates(["repo", "n", "sample"])
todo = T.drop_duplicates(["repo", "n"])
print(f"取りに行く PR: 標本 A {len(A)}、標本 B {len(B)}(リポジトリごとに最大 {PER_REPO})、重なりを除いて {len(todo)}")


# ---- 2. 取得(キャッシュつき) ----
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


def fname(repo, n):
    return f"{RAW}/{repo.replace('/', '__')}__{n}.events.json"


done = 0
for x in todo.itertuples():
    f = fname(x.repo, x.n)
    if os.path.exists(f) or NO_FETCH:
        continue
    code, js = get(f"https://api.github.com/repos/{x.repo}/issues/{x.n}/events?per_page=100")
    json.dump({"status": code, "fetched_at": datetime.now(timezone.utc).isoformat(), "events": js}, open(f, "w"))
    done += 1
    if done % 10 == 0:
        print(f"  取得 {done}", flush=True)

for repo in sorted(todo.repo.unique()):
    f = f"{RAW}/search__{repo.replace('/', '__')}.json"
    if os.path.exists(f) or NO_FETCH:
        continue
    items, code = [], None
    for page in range(1, 11):
        code, js = get(f"https://api.github.com/search/issues?q=repo:{repo}+is:pr+is:merged&per_page=100&page={page}")
        time.sleep(7)  # search は 10 回/分
        if code != 200 or not js:
            break
        items += [{"n": it["number"], "user": it["user"]["login"], "user_type": it["user"]["type"],
                   "assoc": it.get("author_association")} for it in js.get("items", [])]
        if len(js.get("items", [])) < 100:
            break
    json.dump({"status": code, "fetched_at": datetime.now(timezone.utc).isoformat(), "items": items}, open(f, "w"))

# ---- 3. 読む ----
rows = []
for x in T.itertuples():
    f = fname(x.repo, x.n)
    if not os.path.exists(f):
        continue
    d = json.load(open(f))
    ev = d["events"] if isinstance(d["events"], list) else []
    m = [e for e in ev if e.get("event") == "merged"]
    au = [e for e in ev if e.get("event") in ("auto_merge_enabled", "auto_squash_enabled", "auto_rebase_enabled")]
    me = m[-1] if m else {}
    actor = me.get("actor") or {}
    sf = f"{RAW}/search__{x.repo.replace('/', '__')}.json"
    authors = {it["n"]: it for it in json.load(open(sf))["items"]} if os.path.exists(sf) else {}
    a = authors.get(x.n, {})
    rows.append(dict(sample=x.sample, repo=x.repo, n=x.n, half=x.half, human_merged=x.human_merged, agent_merged=x.agent_merged,
                     agent_created=x.agent_created, timing=x.timing, user_id=x.user_id, owner=x.repo.split("/")[0],
                     status=d["status"], fetched_at=d["fetched_at"], merged=bool(m), merger=actor.get("login"), merger_type=actor.get("type"),
                     via_app=(me.get("performed_via_github_app") or {}).get("slug"),
                     auto_merge=bool(au), auto_by=(au[-1].get("actor") or {}).get("login") if au else None,
                     pr_author=a.get("user"), pr_author_type=a.get("user_type")))
R = pd.DataFrame(rows)
if R.empty:
    raise SystemExit("取得済みの PR が無い")
lo = lambda s: s.fillna("").str.lower()  # noqa: E731
R["is_bot"] = (R.merger_type == "Bot") | lo(R.merger).str.endswith("[bot]")
R["auto"] = R.is_bot | R.via_app.notna() | R.auto_merge
R["hand_user"] = R.merged & ~R.auto
R["by_user_id"] = R.merged & (lo(R.merger) == lo(R.user_id.astype(str)))
R["by_author"] = R.merged & R.pr_author.notna() & (lo(R.merger) == lo(R.pr_author))
R["by_owner"] = R.merged & (lo(R.merger) == lo(R.owner))
R.to_csv(OUT, index=False)
print(f"\n保存 {OUT}: {len(R)} 行(PR {R.drop_duplicates(['repo', 'n']).shape[0]})。取得の状態 {R.status.value_counts().to_dict()}")


def table(D, by):
    return D.groupby(by).agg(PR=("n", "size"), merged=("merged", "mean"), bot=("is_bot", "mean"), app=("via_app", lambda s: s.notna().mean()),
                             auto_merge=("auto_merge", "mean"), 自動のどれか=("auto", "mean"), 人の手=("hand_user", "mean"),
                             記録の人=("by_user_id", "mean"), PRを出した人=("by_author", "mean"), 持ち主=("by_owner", "mean")).round(2)


A_ = R[R["sample"] == "A"].assign(判定=lambda d: np.where(d.human_merged, "human_merged", "agent_merged"))
print("\n[標本 A] 判定ごと(割合。merged = GitHub に merged イベントがある):")
print(table(A_, "判定").to_string())
print("merge した人の type:", A_.groupby("判定").merger_type.value_counts(dropna=False).to_dict())
print("自動の merge の例:", A_[A_.auto][["判定", "repo", "n", "merger", "merger_type", "via_app", "auto_by"]].to_string(index=False) if A_.auto.any() else "なし")
print("merged イベントが無い例:", A_[~A_.merged][["判定", "repo", "n", "status"]].to_string(index=False) if (~A_.merged).any() else "なし")

B_ = R[R["sample"] == "B"]
print(f"\n[標本 B] 前半に人が持つ 28 リポジトリから {len(B_)} PR(リポジトリ {B_.repo.nunique()}):")
print(table(B_.assign(判定=np.where(B_.human_merged, "human_merged", "agent_merged")), "判定").to_string())
ra = B_.groupby("repo").auto.mean()
k2 = keep.assign(auto=ra.reindex(keep.index).fillna(0))
k2["h2_worst"] = (k2.h2 - k2.auto).clip(lower=0)
print(f"自動の merge が見つかったリポジトリ {int((ra > 0).sum())}/{len(ra)}。最悪の場合(自動の merge をすべてエージェントの merge とみなし、"
      f"標本の割合を後半から引く)に後半も持つ(h2 ≥ 0.8)リポジトリ {int((k2.h2_worst >= 0.8).sum())}/{len(k2)}")
if (ra > 0).any():
    print(k2[k2.auto > 0].round(2).to_string())
kp = pr[pr.repo.isin(keep.index) & pr.human_merged]
print("28 リポジトリの human_merged の PR の merge の時刻(手元):", kp.timing.value_counts(normalize=True).round(2).to_dict(), f"(PR {len(kp)})")

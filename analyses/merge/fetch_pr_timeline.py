"""YYY4(取得): エージェントが作った PR の作成・merge・閉じ・最初のレビューを GitHub の公開 REST API から取る。

やったこと
  1. 対象: analyses/merge/pr_merge_time.py(SSS4)の手順 1 をそのまま exec して(その先は実行しない)、エージェントの
     `gh pr create` / *create_pull_request の結果に出た PR の URL を (repo, n) で重複を除いたもの(already exists・拒否は除く)。
     PR ごとに最初の作成呼び出しの時刻・作成者(データの user_id)・セッションを data/derived/pr_timeline_targets.csv に書く。
  2. PR ごとに 2 種類の GET(認証は env GITHUB_TOKEN、User-Agent "co-agents-research"。外に送るのは owner/name と PR 番号だけ):
       GET /repos/{owner}/{name}/pulls/{n}
       GET /repos/{owner}/{name}/issues/{n}/timeline?per_page=100(Link の next を追う)
     上限: X-RateLimit-Remaining が 50 未満になったら Reset まで眠る。403/429(二次の上限・Retry-After)と 5xx・通信の失敗は
     指数的に待ってやり直す(最大 6 回)。timeout 20 秒。404/410/451 は status を記録して次へ(pulls が 404 なら timeline は呼ばない)。
  3. 保存(個人の欄は捨てる): data/raw/github_pr/{owner}__{name}__{n}.json に
       pull: created_at・merged_at・closed_at・state・draft・merged・additions・deletions・changed_files・commits・review_comments・comments、
             author_is_bot(user.type == Bot)、merged_by_is_author(merged_by.login == user.login)、merged_by_is_bot
       timeline: 各イベントの event 名・時刻(created_at / submitted_at / author.date)・role(author / bot / other / none)・
             review の state だけ。login・email・avatar・本文は保存しない。
       n_other_humans: timeline に出た PR 作成者以外の人(Bot でない)の異なる数(数だけ。誰かは保存しない)。
     キャッシュのある PR は呼ばない(途中で止めても続きから)。NO_FETCH=1 ならネットワークに出ず、対象表だけ作る。
     取得の失敗(通信の失敗が続いたもの)は書かずに次の実行に回す。200 本ごとに進み具合を出す。

使ったデータ
  data/swe-chat/conversations.parquet(SSS4 の手順 1 を通して)。外部: GitHub REST API v3(api.github.com)、取得日 2026-12-08。

出力
  data/derived/pr_timeline_targets.csv   対象の PR(repo, n, creator, c_session, t_use)
  data/raw/github_pr/{owner}__{name}__{n}.json   PR ごとの取得結果(個人の欄を除いたもの。merge_by_github.py の *.events.json とは別名)

再現手順(リポジトリ直下で)
  docker compose run --rm -T app python analyses/merge/fetch_pr_timeline.py            (約 2 時間、トークンが要る)
  NO_FETCH=1 docker compose run --rm -T -e NO_FETCH=1 app python analyses/merge/fetch_pr_timeline.py   (キャッシュだけ。ネットワークに出ない)
  集計は analyses/merge/pr_survival.py。

結果(2026-12-08 実行)
  - 作成の呼び出しで URL の取れた PR 4,831 → already exists だけのものを除く対象 4,813(293 リポジトリ・187 人)。
  - 呼び出し 9,379 回(約 1 時間 40 分、上限で 2 回眠った)、通信の失敗で残ったもの 0。
  - pulls 200: 4,548(timeline も全部 200)、404: 265(削除・非公開。5.5%)。
  - キャッシュに login・email・avatar・本文が無いことを grep で確かめた(4,813 ファイル中 0)。
"""
import json
import os
import random
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

import pandas as pd

NO_FETCH = os.environ.get("NO_FETCH") == "1"
LIMIT = int(os.environ.get("LIMIT", "0"))  # 試し用(0 = すべて)
RAW = "data/raw/github_pr"
TARGETS = "data/derived/pr_timeline_targets.csv"
os.makedirs(RAW, exist_ok=True)

# ---- 1. 対象(SSS4 の手順 1 を exec) ----
src = open("analyses/merge/pr_merge_time.py", encoding="utf-8").read()
exec(src[:src.index("# ---------- 2.")])
first = (cr[~cr.exists].sort_values(["repo", "n", "t_use", "tool_call_id"], kind="mergesort")  # noqa: F821
         .groupby(["repo", "n"], sort=True).head(1))
tg = (first.rename(columns={"user_id": "creator", "session_id": "c_session"})[["repo", "n", "creator", "c_session", "t_use"]]
      .sort_values(["repo", "n"], kind="mergesort").reset_index(drop=True))
tg.to_csv(TARGETS, index=False)
print(f"対象の PR {len(tg)}(リポジトリ {tg.repo.nunique()}、作成者 {tg.creator.nunique()})")


def fname(repo, n):
    return f"{RAW}/{repo.replace('/', '__')}__{n}.json"


# ---- 2. 取得 ----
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
    """(status, json, next_url)。通信の失敗が続けば (None, None, None)。"""
    global calls
    for attempt in range(6):
        try:
            calls += 1
            with urllib.request.urlopen(urllib.request.Request(url, headers=HDR), timeout=20) as r:
                body = json.loads(r.read())
                m = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get("Link") or "")
                _sleep_if_low(r.headers)
                return r.status, body, (m.group(1) if m else None)
        except urllib.error.HTTPError as e:
            h = e.headers
            if e.code in (403, 429):
                if h.get("X-RateLimit-Remaining") == "0" and h.get("X-RateLimit-Reset"):
                    wait = max(0, int(h["X-RateLimit-Reset"]) - time.time()) + 5
                elif h.get("Retry-After"):
                    wait = int(h["Retry-After"]) + 1
                elif e.code == 403 and attempt >= 2:
                    return e.code, None, None  # 上限ではない 403(読めない)
                else:
                    wait = 60 * 2 ** attempt
                print(f"  {e.code}。{wait / 60:.1f} 分待つ", flush=True)
                time.sleep(wait)
                continue
            if e.code >= 500:
                time.sleep(5 * 2 ** attempt)
                continue
            return e.code, None, None
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as e:
            print(f"  通信の失敗 {type(e).__name__}。やり直す", flush=True)
            time.sleep(5 * 2 ** attempt)
    return None, None, None


def is_bot(u):
    return bool(u) and (u.get("type") == "Bot" or str(u.get("login", "")).endswith("[bot]"))


def role(u, author):
    if not u:
        return "none"
    if is_bot(u):
        return "bot"
    return "author" if u.get("login") == author else "other"


def strip_pull(p):
    u, mb = p.get("user") or {}, p.get("merged_by") or None
    keep = ["created_at", "updated_at", "merged_at", "closed_at", "state", "draft", "merged", "additions", "deletions",
            "changed_files", "commits", "review_comments", "comments", "author_association"]
    d = {k: p.get(k) for k in keep}
    d["author_is_bot"] = is_bot(u)
    d["merged_by_is_author"] = (mb.get("login") == u.get("login")) if mb else None
    d["merged_by_is_bot"] = is_bot(mb) if mb else None
    return d


def strip_timeline(evs, author):
    out, others = [], set()
    for e in evs:
        ev = e.get("event")
        who = e.get("actor") or e.get("user")
        if ev == "reviewed":
            who = e.get("user") or who
        t = e.get("created_at") or e.get("submitted_at") or ((e.get("author") or {}).get("date") if ev == "committed" else None)
        r = "none" if ev == "committed" else role(who, author)
        if r == "other":
            others.add(who.get("login"))
        d = {"event": ev, "t": t, "role": r}
        if ev == "reviewed":
            d["state"] = e.get("state")
        out.append(d)
    return out, len(others)


todo = [x for x in tg.itertuples() if not os.path.exists(fname(x.repo, x.n))]
if LIMIT:
    todo = todo[:LIMIT]
print(f"キャッシュあり {len(tg) - len([x for x in tg.itertuples() if not os.path.exists(fname(x.repo, x.n))])}、取りに行く {0 if NO_FETCH else len(todo)}"
      f"(トークン {'あり' if TOKEN else 'なし'})", flush=True)
if not NO_FETCH:
    t0, fail = time.time(), 0
    for i, x in enumerate(todo, 1):
        base = f"https://api.github.com/repos/{x.repo}"
        sp, pj, _ = get(f"{base}/pulls/{x.n}")
        rec = {"repo": x.repo, "n": int(x.n), "fetched_at": datetime.now(timezone.utc).isoformat(), "status_pull": sp,
               "status_timeline": None, "pull": None, "timeline": None, "n_other_humans": None, "timeline_pages": 0}
        if sp is None:
            fail += 1
            continue
        if sp == 200 and pj:
            author = (pj.get("user") or {}).get("login")
            rec["pull"] = strip_pull(pj)
            evs, url, st = [], f"{base}/issues/{x.n}/timeline?per_page=100", None
            while url and rec["timeline_pages"] < 30:
                st, js, url = get(url)
                rec["timeline_pages"] += 1
                if st != 200 or js is None:
                    break
                evs += js
            if st is None:
                fail += 1
                continue
            rec["status_timeline"] = st
            if st == 200:
                rec["timeline"], rec["n_other_humans"] = strip_timeline(evs, author)
        with open(fname(x.repo, x.n), "w") as f:
            json.dump(rec, f)
        if i % 200 == 0:
            print(f"  {i}/{len(todo)} 本、呼び出し {calls}、失敗 {fail}、{(time.time() - t0) / 60:.0f} 分", flush=True)
    print(f"取得おわり: {len(todo)} 本、呼び出し {calls}、失敗(次の実行に回す){fail}", flush=True)

# ---- 3. 状況 ----
st = []
for x in tg.itertuples():
    f = fname(x.repo, x.n)
    if os.path.exists(f):
        r = json.load(open(f))
        st.append((r["status_pull"], r["status_timeline"]))
    else:
        st.append(("missing", None))
s = pd.DataFrame(st, columns=["pull", "timeline"])
print("pulls の status:\n" + s.pull.astype(str).value_counts().sort_index().to_string())
print("timeline の status(pulls 200 のもの):\n" + s[s.pull.astype(str) == "200"].timeline.astype(str).value_counts().to_string())

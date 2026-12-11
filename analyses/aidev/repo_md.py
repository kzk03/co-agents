"""AIDev のリポジトリに、エージェント用の定義ファイル(CLAUDE.md・AGENTS.md など)があるかを GitHub から数える。

なぜ
  SWE-chat(star 0〜9 が 85%・貢献者 1 人が 92% の個人の作業場)では、707 リポジトリの 73.7% が
  何らかのエージェント用 md を持っていた。AIDev(PR のあるリポジトリはすべて star 100 以上、半分は 1000 以上)でも
  同じ割合なのか、人目のある公開リポジトリではもっと書かれているのかを確かめる。
  これは「レビューで毎回言われることが定義ファイルに書けば消えるのか」を調べられるかどうかの前提になる。

やったこと
  1. 対象の 2 つ(repo_id を並べてから引く。並べないと実行ごとに別の 400 本になる)(data/aidev/pull_request.parquet の repo_id を data/aidev/repository.parquet で名前に直す):
     (a) 無作為 400 リポジトリ(seed 0。PR のあるリポジトリ全体 = 25,402 からの推定用)
     (b) 作成者以外の人から本文つきの変更要求を 5 件以上受けたリポジトリ(全部。後の分析の母集団)
  2. リポジトリごとに 1 回の GET(認証は env GITHUB_TOKEN、User-Agent "co-agents-research"。外に送るのは owner/name だけ):
       GET /repos/{owner}/{name}/git/trees/HEAD?recursive=1
     上限: X-RateLimit-Remaining が 50 未満になったら Reset まで眠る。403/429・5xx・通信の失敗は指数的に待ってやり直す
     (最大 5 回)。timeout 30 秒。404/409/451 は status を記録して次へ(消えた・空・法的理由)。
  3. 保存(道の名前以外は捨てる): data/raw/github_md/{owner}__{name}.json に
       status、truncated(木が大きすぎて切れたか)、n_paths、該当した道の一覧(下の分け方に当たるものだけ)。
     ファイルの中身・作者・時刻は取らない。キャッシュのあるリポジトリは呼ばない。NO_FETCH=1 ならネットワークに出ず集計だけ。
  4. 分け方(道の末尾・小文字で判定。SWE-chat 側(def_additions)と同じ):
       CLAUDE.md / AGENTS.md / GEMINI.md / copilot-instructions.md(.github/ の下)/ Cursor(.cursorrules・.cursor/rules/*)/
       そのほか(上の名前がリポジトリの根以外にあるもの)

出力
  data/derived/aidev_repo_md.csv        リポジトリ × 種類ごとの有無
  data/derived/aidev_repo_md_summary.csv 集計(対象 × 種類 × 割合)

再現手順
  set -a; . ./.env; set +a; docker compose run --rm -T app python analyses/aidev/repo_md.py
  (トークンは compose.yml の environment で環境から渡す。`-e GITHUB_TOKEN=<値>` と書くと ps で中身が見える)
  (取得済みなら NO_FETCH=1 で集計だけ。取得は約 900 リポジトリ・1 リポジトリ 1 呼び出し)
"""
import json
import os
import random
import time
from pathlib import Path

import duckdb
import pandas as pd
import urllib.error
import urllib.request

RAW = Path("data/raw/github_md")
RAW.mkdir(parents=True, exist_ok=True)
TOKEN = os.environ.get("GITHUB_TOKEN", "")
NO_FETCH = os.environ.get("NO_FETCH") == "1"
HDR = {"User-Agent": "co-agents-research", "Accept": "application/vnd.github+json"}
if TOKEN:
    HDR["Authorization"] = f"token {TOKEN}"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")


def kind_of(path):
    p = path.lower()
    base = p.split("/")[-1]
    root = "/" not in p
    if base == "claude.md":
        return "CLAUDE.md" if root else "そのほか"
    if base == "agents.md":
        return "AGENTS.md" if root else "そのほか"
    if base == "gemini.md":
        return "GEMINI.md" if root else "そのほか"
    if base == "copilot-instructions.md":
        return "copilot-instructions.md"
    if base == ".cursorrules" or p.startswith(".cursor/rules"):
        return "Cursor"
    return None


def fetch(full_name):
    """1 リポジトリの木を 1 回だけ取る。戻りは保存する辞書(道の名前以外は捨てる)。"""
    owner, name = full_name.split("/", 1)
    url = f"https://api.github.com/repos/{owner}/{name}/git/trees/HEAD?recursive=1"
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers=HDR)
            with urllib.request.urlopen(req, timeout=30) as r:
                j = json.loads(r.read().decode())
                rem = r.headers.get("X-RateLimit-Remaining")
                if rem is not None and int(rem) < 50:
                    reset = int(r.headers.get("X-RateLimit-Reset", time.time() + 60))
                    time.sleep(max(0, reset - time.time()) + 2)
        except urllib.error.HTTPError as e:
            if e.code in (404, 409, 451):
                return {"status": e.code, "truncated": False, "n_paths": 0, "paths": []}
            if e.code in (403, 429) or e.code >= 500:
                # 403 は「本当に上限を使い切った」ときだけリセットまで眠る。二次の上限(短時間に叩きすぎ)でも
                # 403 が返り、そこには先の Reset 時刻が入っているので、Remaining を見ずに眠ると 1 時間止まる
                # (2026-12-09 に踏んだ)。
                h = e.headers or {}
                rem = h.get("X-RateLimit-Remaining")
                if rem is not None and int(rem) == 0:
                    reset = int(h.get("X-RateLimit-Reset", time.time() + 60))
                    time.sleep(max(0, reset - time.time()) + 2)
                else:
                    time.sleep(float(h.get("Retry-After", 2 ** attempt + 1)))
                continue
            return {"status": e.code, "truncated": False, "n_paths": 0, "paths": []}
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError):
            time.sleep(2 ** attempt + 1)
            continue
        tree = j.get("tree") or []
        hit = [t["path"] for t in tree if t.get("type") == "blob" and kind_of(t["path"])]
        return {"status": 200, "truncated": bool(j.get("truncated")), "n_paths": len(tree), "paths": hit}
    return None


print("== 対象を作る ==", flush=True)
repo = con.sql("select id, full_name, stars from 'data/aidev/repository.parquet'").df().set_index("id")
prrepos = con.sql("select distinct repo_id from 'data/aidev/pull_request.parquet'").df().repo_id
# 2026-12-09 の直し: select distinct に順序が無く pool の並びが実行ごとに変わるので、
# random.sample が毎回ちがう 400 本を引いていた(キャッシュが当たらず取り直しになる)。並べてから引く。
pool = sorted(r for r in prrepos if r in repo.index)
rng = random.Random(0)
sample = sorted(rng.sample(pool, min(400, len(pool))))
heavy = con.sql("""select p.repo_id, count(*) n from 'data/aidev/pull_request.parquet' p
                   join 'data/aidev/pr_reviews.parquet' v on v.pr_id = p.id
                   where upper(v.state) = 'CHANGES_REQUESTED' and lower(coalesce(v.user_type, '')) <> 'bot'
                     and length(coalesce(v.body, '')) >= 10 and v.user <> p.user
                   group by 1 having count(*) >= 5""").df()
heavy_ids = [r for r in heavy.repo_id if r in repo.index]
targets = {}
for r in sample:
    targets[r] = "無作為 400"
for r in heavy_ids:
    targets[r] = "変更要求 5 件以上" if r not in targets else "両方"
print(f"  無作為 {len(sample)}・変更要求 5 件以上 {len(heavy_ids)}・のべ {len(targets)}", flush=True)

print("== 取る ==", flush=True)
got, miss = 0, 0
order = sorted(targets.items(), key=lambda x: str(x[0]))
if os.environ.get("MD_REVERSE") == "1":   # 2 本目を逆順で走らせて取得を早める(キャッシュで重複は避ける)
    order = order[::-1]
for i, (rid, grp) in enumerate(order):
    full = repo.loc[rid, "full_name"]
    f = RAW / (full.replace("/", "__") + ".json")
    if f.exists():
        got += 1
        continue
    if NO_FETCH:
        miss += 1
        continue
    res = fetch(full)
    if res is None:
        miss += 1
        continue
    f.write_text(json.dumps(res, ensure_ascii=False))
    got += 1
    if (i + 1) % 50 == 0:
        print(f"  {i + 1}/{len(targets)}", flush=True)
print(f"  取れた {got}・取れていない {miss}", flush=True)

print("== 集計 ==", flush=True)
# キャッシュにあるリポジトリは全部使う(無作為の抽選は実行ごとに引き直されうるので、
# 取れている分をまとめて「無作為」として扱う。変更要求 5 件以上の群は決まった集合)。
KINDS = ["CLAUDE.md", "AGENTS.md", "GEMINI.md", "copilot-instructions.md", "Cursor", "そのほか"]
name2id = {v.replace("/", "__"): k for k, v in repo.full_name.items()}
heavy_set = set(heavy_ids)
rows = []
for f in RAW.glob("*.json"):
    rid = name2id.get(f.stem)
    if rid is None or rid not in set(prrepos):
        continue
    j = json.loads(f.read_text())
    if j["status"] != 200:
        continue
    ks = {kind_of(p) for p in j["paths"]}
    rows.append(dict(repo_id=rid, 群=("変更要求 5 件以上" if rid in heavy_set else "無作為"),
                     star=int(repo.loc[rid, "stars"] or 0), truncated=j["truncated"],
                     **{k: int(k in ks) for k in KINDS}))
d = pd.DataFrame(rows).drop_duplicates("repo_id")
d["どれか"] = d[KINDS].max(axis=1)
d.to_csv("data/derived/aidev_repo_md.csv", index=False)
out = []
for grp, g in list(d.groupby("群")) + [("合計", d)]:
    out.append(dict(対象=grp, リポジトリ=len(g),
                    **{k: f"{g[k].sum()} ({g[k].mean() * 100:.1f}%)" for k in KINDS + ["どれか"]}))
    print(f"  {grp}: {len(g)} 本、どれか持つ {g['どれか'].sum()} ({g['どれか'].mean() * 100:.1f}%)", flush=True)
pd.DataFrame(out).to_csv("data/derived/aidev_repo_md_summary.csv", index=False)
print(f"  木が切れていた(truncated) {int(d.truncated.sum())}・変更要求 5 件以上のうち取れた "
      f"{int((d.群 == '変更要求 5 件以上').sum())} / {len(heavy_set)}", flush=True)
print("== 終わり ==", flush=True)

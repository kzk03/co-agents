"""QQQ2-1/2: エージェントが書いたコードが、後で「書き直し・取り消し・バグ修正」を受けるか(=理解しないまま通したことの負債)を、
コミットの差分だけから機械的に数える。

やったこと
  1. data/swe-chat/commits.parquet(status='ok'、repo 'entireio/cli' を除く。同じ commit_sha が複数の checkpoint に
     出る行は 1 つにまとめ、checkpoint と session の集合は和をとる)の patch をファイルごとに分解し、
     追加行・削除行を「空白を潰した中身」で照合できる形にする(10 文字未満・英数字を含まない行は捨てる)。
  2. 書き込み単位 W = (repo, path, commit)。書き手はそのコミットの file_attribution の attribution
     (agent_only / mixed / human_only)。意味のある追加行が 3〜3000 行のものだけ。
     観測窓 D=14 日: W の後、同じ repo のコミットが 14 日以上先まで記録されている W だけを使う(右打ち切りを避ける)。
  3. W の後 14 日以内に同じ path に触れた「別セッションの」コミット c1(c1 の session 集合が W の session 集合と交わらない)
     について、W が追加した行を c1 が削除したかを数え、次の負債の印を付ける:
       churn        : W の追加行の 30% 以上かつ 3 行以上が、14 日以内に別セッションのコミットで消された(書き直し)
       revert_msg   : c1 のコミットメッセージの件名が取り消し(REVERT_MSG。または本文 "This reverts commit")で、c1 が W の行を 1 行以上消した
       revert_prompt: c1 のセッションの人の発話(400 字以下。計画の貼り付け・AGENTS.md 挿入は除く。c1 の 12 時間前まで)が
                      取り消しを求め(REVERT_PROMPT)、c1 が W の行の 30% 以上を消した
       bug_msg      : c1 のメッセージの件名がバグ修正(BUG_MSG)で、c1 が W の行を 1 行以上消した(=W の行を直した)
       bug_prompt   : c1 のセッションの人の発話(1500 字以下、同上を除く。12 時間前まで)の同じ 1 発話に、バグの語(BUG_PROMPT)と W のファイル名が両方あり、
                      c1 が W の行を 1 行以上消した
       debt_any     : 上のどれか
       debt_strict  : churn を除いた 4 つ(取り消し・バグ修正)のどれか。churn は普通の機能追加・作り替えも含むため
     参考: self_frac = 同じセッション内の後続コミットで消された割合(その場の試行錯誤。負債には数えない)
           deleted_file = 14 日以内に別セッションでファイルごと削除された(rename は除く。負債には数えない)
  4. ファイルの種類(lib/fine_keys.file_key)、領域(area: 先頭ディレクトリ。src/packages などは 2 階層)、
     領域の型(area_type: テスト/DB/API/UI/スクリプト/設定/文書/他のソース)ごとに、書き手別の負債率を出す。
  5. 各印の精度確認用に、印ごとに 20 件の例(c1 のメッセージ・発話・消えた行)を書き出す(seed 0)。

使うデータ(行数は実行時に表示)
  data/swe-chat/commits.parquet  : commit_sha, checkpoint_pk, repo_id, commit_date, commit_message, file_attribution, patch
                                   (status='ok' 40,636 行 → entireio/cli 除外・sha 重複除去後 約 2.6 万コミット)
  data/swe-chat/checkpoints.parquet : checkpoint_pk, session_pks
  data/swe-chat/conversations.parquet : turn_type='user_prompt' の session_id, timestamp, content(全エージェント)
  lib/fine_keys.py : file_key

出力
  data/derived/debt_churn.parquet  1 行 = 1 書き込み単位 W(観測窓あり)
  data/derived/debt_areas.csv      書き手 × (種類 / 領域の型 / repo×領域)ごとの件数と負債率
  data/derived/debt_signal_samples.csv  印ごとの確認用サンプル(各 20 件、seed 0)

再現
  docker compose run --rm -T app python analyses/understanding/debt_churn.py
  (入力は配布データそのもの。この後に analyses/understanding/debt_vs_effort.py を実行する)
"""
import json
import os
import re
import sys
from collections import defaultdict

import duckdb
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, "lib")
from fine_keys import file_key  # noqa: E402

D_DAYS = 14
CHURN_FRAC = 0.30
MIN_ADD = 3
MAX_ADD = 3000
PROMPT_WIN_H = 12

# 2026-12-03 改訂 1(1 回目の精度確認で本文中の "reverts"(機能名や説明文)を拾い 2/20 だったため):
#   件名(1 行目)だけを見る + git revert 標準の本文 "This reverts commit <sha>"
REVERT_MSG = re.compile(r"(?i)^\s*(revert|roll ?back|back out|undo)\b|^[^\n]*\b(revert(s|ed|ing)?|roll(ed)? ?back|undo)\s+(\"|'|the\s+|previous|prior|last|commit|change|[0-9a-f]{7})|This reverts commit [0-9a-f]{7}|^[^\n]*(元に戻|取り消|差し戻)")
# 2026-12-03 改訂 2(2 回目の精度確認で "src/core/revert.ts" のようなファイル名に当たっていたため、直後が . / _ - のものは除く)
REVERT_PROMPT = re.compile(r"(?i)(?<![\w./-])(revert|undo|roll ?back|back out)\b(?![\w./-])|元に戻して|元に戻す|戻して(ください|ほしい|下さい)?$|取り消して|差し戻")
BUG_MSG = re.compile(r"(?i)^\s*(fix|bugfix|hotfix)(\(|:|\b)|\bfix(es|ed)?\s+(a\s+|the\s+)?(bug|crash|regression|broken|error|issue|incorrect|wrong|missing|failing|race|leak|null|undefined)|\bbug\b|\bregression\b|\bcrash(es|ing)?\b|\bbroken\b|バグ|不具合|修正")
# 2026-12-03 改訂 1(error/wrong/fails が計画文・指示文で多く当たり約 1/3 だったため、強い語だけにした)
BUG_PROMPT = re.compile(r"(?i)\bbug(gy|s)?\b|\bbroken\b|\bregression\b|\bdoes ?n.?t work|\bnot working\b|\bstill (fails|failing|broken)\b|\bcrash(es|ed|ing)?\b|バグ|壊れ|動かない|不具合")
# 人が書いた発話だけを見る(計画の貼り付け・AGENTS.md の自動挿入・タグで始まる自動文は除く)
NOT_HUMAN = re.compile(r"(?i)^\s*(implement the following plan|# agents\.md|<|\[)|<instructions>")


def human_prompt(p, maxlen):
    return len(p) <= maxlen and not NOT_HUMAN.search(p[:300])

CONTAINERS = {"src", "app", "apps", "lib", "libs", "packages", "internal", "pkg", "cmd", "frontend", "backend",
              "server", "client", "web", "services", "crates", "modules", "components"}


def area_of(p):
    parts = p.split("/")
    if len(parts) == 1:
        return "(root)"
    if parts[0] in CONTAINERS and len(parts) > 2:
        return parts[0] + "/" + parts[1]
    return parts[0]


def area_type(p):
    k = file_key(p)
    if k in ("テスト", "エージェントの設定", "CI・git", "ドキュメント", "設定"):
        return k
    q = p.lower()
    if re.search(r"migrat|(^|/)(db|database|models?|schema|prisma|sql)(/|$)|\.sql$", q):
        return "DB・モデル"
    if re.search(r"(^|/)(api|server|routes?|handlers?|controllers?|endpoints?|services?|backend|middleware)(/|$)", q):
        return "API・サーバ"
    if re.search(r"(^|/)(components?|pages?|views?|ui|screens?|styles?|frontend|web|client|layouts?|hooks)(/|$)|\.(tsx|jsx|vue|svelte|css|scss|html)$", q):
        return "UI"
    if re.search(r"(^|/)(scripts?|tools?|bin|cmd)(/|$)|\.(sh|ps1|bash)$", q):
        return "スクリプト・CLI"
    return "その他のソース"


def norm(s):
    s = " ".join(s.split())
    return s if len(s) >= 10 and re.search(r"[A-Za-z0-9]", s) else None


def parse_patch(patch):
    """patch → {path: dict(adds=set, dels=set, add_txt={hash: text}, deleted=bool, renamed=bool)}"""
    out = {}
    if not patch:
        return out
    cur = None
    in_hunk = False
    for ln in patch.split("\n"):
        if ln.startswith("diff --git "):
            m = re.match(r"diff --git a/(.*) b/(.*)$", ln)
            path = m.group(2) if m else ln[11:]
            cur = out.setdefault(path, {"adds": {}, "dels": set(), "deleted": False, "renamed": False})
            in_hunk = False
            continue
        if cur is None:
            continue
        if not in_hunk:
            if ln.startswith("deleted file mode"):
                cur["deleted"] = True
            elif ln.startswith("rename from") or ln.startswith("similarity index"):
                cur["renamed"] = True
            elif ln.startswith("@@"):
                in_hunk = True
            continue
        if ln.startswith("@@"):
            continue
        if ln.startswith("+"):
            s = norm(ln[1:].rstrip("\r"))
            if s:
                cur["adds"][hash(s)] = s
        elif ln.startswith("-"):
            s = norm(ln[1:].rstrip("\r"))
            if s:
                cur["dels"].add(hash(s))
    for v in out.values():  # 同じコミット内で消して足した(移動)行は追加に数えない
        for h in list(v["adds"]):
            if h in v["dels"]:
                del v["adds"][h]
    return out


def main():
    con = duckdb.connect()
    con.sql("set enable_progress_bar=false")
    # checkpoint → sessions
    cps = con.sql("select checkpoint_pk, session_pks from 'data/swe-chat/checkpoints.parquet'").df()
    cp_sess = {r.checkpoint_pk: set(json.loads(r.session_pks or "[]")) for r in cps.itertuples()}

    # コミット(sha 重複除去)
    commits = {}  # sha -> dict
    files = []    # (repo, path, sha) -> per-file info
    f = pq.ParquetFile("data/swe-chat/commits.parquet")
    n_rows = 0
    for b in f.iter_batches(columns=["commit_sha", "checkpoint_pk", "repo_id", "commit_date", "commit_message",
                                     "file_attribution", "patch", "status"], batch_size=500):
        for r in b.to_pylist():
            if r["status"] != "ok" or r["repo_id"] == "entireio/cli" or not r["commit_sha"]:
                continue
            n_rows += 1
            sha = r["commit_sha"]
            if sha in commits:
                commits[sha]["cps"].add(r["checkpoint_pk"])
                continue
            try:
                fa = json.loads(r["file_attribution"]) if r["file_attribution"] else {}
            except ValueError:
                fa = {}
            pp = parse_patch(r["patch"])
            commits[sha] = {"repo": r["repo_id"], "date": r["commit_date"], "msg": r["commit_message"] or "",
                            "cps": {r["checkpoint_pk"]}}
            for path, v in pp.items():
                a = fa.get(path)
                attr = a.get("attribution") if isinstance(a, dict) else None
                files.append((r["repo_id"], path, sha, attr, v))
    print(f"commits 行(status=ok, entireio/cli 除外): {n_rows}  ユニーク sha: {len(commits)}  ファイル変更: {len(files)}")
    for c in commits.values():
        c["sess"] = set().union(*[cp_sess.get(x, set()) for x in c["cps"]]) or {"cp:" + x for x in c["cps"]}

    # 人の発話(全エージェント)
    up = con.sql("""select session_id, timestamp ts, left(content, 3000) content from 'data/swe-chat/conversations.parquet'
                    where turn_type = 'user_prompt' and content not like '[Request interrupted%' and content not like '<%'
                      and repo_id <> 'entireio/cli'""").df()
    print("人の発話:", len(up))
    up["ts"] = pd.to_datetime(up.ts, utc=True).dt.tz_localize(None)
    up_by = {s: (g.ts.to_numpy(), g.content.tolist()) for s, g in up.sort_values("ts").groupby("session_id")}

    def prompts_before(sha):
        c = commits[sha]
        hi = pd.Timestamp(c["date"]).tz_convert("UTC").tz_localize(None).to_datetime64()
        lo = hi - np.timedelta64(PROMPT_WIN_H, "h")
        res = []
        for s in c["sess"]:
            if s in up_by:
                ts, tx = up_by[s]
                m = (ts > lo) & (ts <= hi)
                res += [t for t, k in zip(tx, m) if k]
        return res

    pcache = {}

    def prompts(sha):
        if sha not in pcache:
            pcache[sha] = prompts_before(sha)
        return pcache[sha]

    repo_last = defaultdict(lambda: None)
    for c in commits.values():
        if repo_last[c["repo"]] is None or c["date"] > repo_last[c["repo"]]:
            repo_last[c["repo"]] = c["date"]
    # repo の中央時刻(前半/後半の分割に使う)
    rdates = defaultdict(list)
    for c in commits.values():
        rdates[c["repo"]].append(pd.Timestamp(c["date"]).value)
    repo_med = {r: pd.Timestamp(int(np.median(v)), tz="UTC") for r, v in rdates.items()}

    by_file = defaultdict(list)
    for repo, path, sha, attr, v in files:
        by_file[(repo, path)].append((commits[sha]["date"], sha, attr, v))

    win = pd.Timedelta(days=D_DAYS)
    rows = []
    for (repo, path), tl in by_file.items():
        tl.sort(key=lambda x: x[0])
        for i, (d0, s0, attr0, v0) in enumerate(tl):
            if attr0 not in ("agent_only", "mixed", "human_only"):
                continue
            adds = v0["adds"]
            if not (MIN_ADD <= len(adds) <= MAX_ADD) or v0["deleted"]:
                continue
            if repo_last[repo] - d0 < win:
                continue  # 観測窓が取れない
            sess0 = commits[s0]["sess"]
            A = set(adds)
            gone_other, gone_self = set(), set()
            sig = {"revert_msg": None, "revert_prompt": None, "bug_msg": None, "bug_prompt": None, "deleted_file": None}
            first_c1, c1_attr, c1_n = None, None, 0
            bn = os.path.basename(path).lower()
            stem = os.path.splitext(bn)[0]
            name_re = re.compile(r"(?i)(?<![\w.-])" + re.escape(bn) + r"(?![\w-])" + (r"|\b" + re.escape(stem) + r"\b" if len(stem) >= 6 else ""))
            for d1, s1, attr1, v1 in tl[i + 1:]:
                if d1 <= d0:
                    continue
                if d1 - d0 > win:
                    break
                hit = A & v1["dels"]
                if commits[s1]["sess"] & sess0:
                    gone_self |= hit
                    continue
                c1_n += 1
                if v1["deleted"] and not v1["renamed"] and sig["deleted_file"] is None:
                    sig["deleted_file"] = s1
                    continue
                if not hit:
                    continue
                gone_other |= hit
                if first_c1 is None:
                    first_c1, c1_attr = s1, attr1
                msg = commits[s1]["msg"]
                if sig["revert_msg"] is None and REVERT_MSG.search(msg):
                    sig["revert_msg"] = s1
                if sig["bug_msg"] is None and BUG_MSG.search(msg.split("\n")[0]):
                    sig["bug_msg"] = s1
                if sig["revert_prompt"] is None or sig["bug_prompt"] is None:
                    ps = prompts(s1)
                    if sig["revert_prompt"] is None and len(hit) >= CHURN_FRAC * len(A) and any(human_prompt(p, 400) and REVERT_PROMPT.search(p) for p in ps):
                        sig["revert_prompt"] = s1
                    if sig["bug_prompt"] is None and any(human_prompt(p, 1500) and BUG_PROMPT.search(p) and name_re.search(p) for p in ps):
                        sig["bug_prompt"] = s1
            frac = len(gone_other) / len(A)
            rows.append({
                "repo_id": repo, "path": path, "sha": s0, "date": d0, "attr": attr0,
                "kind": file_key(path), "area": area_of(path), "area_type": area_type(path),
                "half": "first" if d0 <= repo_med[repo] else "second",
                "n_add": len(A), "n_gone": len(gone_other), "frac_gone": frac,
                "self_frac": len(gone_self) / len(A), "n_later_other": c1_n,
                "churn": frac >= CHURN_FRAC and len(gone_other) >= 3,
                **{k: v is not None for k, v in sig.items()},
                **{k + "_sha": v for k, v in sig.items()},
                "first_c1_sha": first_c1, "c1_attr": c1_attr,
                "msg0": commits[s0]["msg"].split("\n")[0][:200],
            })
    df = pd.DataFrame(rows)
    df["debt_any"] = df[["churn", "revert_msg", "revert_prompt", "bug_msg", "bug_prompt"]].any(axis=1)
    df["debt_strict"] = df[["revert_msg", "revert_prompt", "bug_msg", "bug_prompt"]].any(axis=1)
    df["date"] = pd.to_datetime(df.date, utc=True)
    df.to_parquet("data/derived/debt_churn.parquet", index=False)
    print("書き込み単位 W(観測窓 14 日あり):", len(df), " repo:", df.repo_id.nunique())
    print(df.groupby("attr").agg(n=("sha", "size"), repos=("repo_id", "nunique")).to_string())

    # 確認用サンプル(印ごと 20 件、seed 0、agent_only を優先)
    smp = []
    for sig in ["churn", "revert_msg", "revert_prompt", "bug_msg", "bug_prompt"]:
        x = df[df[sig] & (df.attr == "agent_only")]
        if len(x) < 20:
            x = df[df[sig]]
        x = x.sample(min(20, len(x)), random_state=0)
        for r in x.itertuples():
            s1 = getattr(r, sig + "_sha") if sig != "churn" else r.first_c1_sha
            v1 = next(v for d, s, a, v in by_file[(r.repo_id, r.path)] if s == s1)
            v0 = next(v for d, s, a, v in by_file[(r.repo_id, r.path)] if s == r.sha)
            gone = [v0["adds"][h] for h in v0["adds"] if h in v1["dels"]][:4]
            ps = [p for p in prompts(s1) if human_prompt(p, 400 if sig == "revert_prompt" else 1500) and (REVERT_PROMPT if sig == "revert_prompt" else BUG_PROMPT).search(p)][:2] if "prompt" in sig else []
            smp.append({"signal": sig, "repo_id": r.repo_id, "path": r.path, "attr": r.attr, "frac_gone": round(r.frac_gone, 2),
                        "msg0": r.msg0, "msg1": commits[s1]["msg"][:300], "prompt1": " || ".join(p[:400] for p in ps),
                        "gone_lines": " | ".join(g[:100] for g in gone), "days": (commits[s1]["date"] - r.date).days})
    pd.DataFrame(smp).to_csv("data/derived/debt_signal_samples.csv", index=False)

    # 集計
    sigs = ["churn", "revert_msg", "revert_prompt", "bug_msg", "bug_prompt", "debt_any", "debt_strict", "deleted_file"]
    out = []
    for dim in ["(全体)", "kind", "area_type"]:
        g = df.assign(**{"(全体)": "全体"}).groupby([dim, "attr"])
        t = g[sigs].mean().mul(100).round(2)
        t.insert(0, "repos", g.repo_id.nunique())
        t.insert(0, "n", g.size())
        t = t.reset_index().rename(columns={dim: "group"})
        t.insert(0, "dim", dim)
        out.append(t)
    g = df[df.attr == "agent_only"].groupby(["repo_id", "area"])
    t = g[sigs].mean().mul(100).round(2)
    t.insert(0, "repos", 1)
    t.insert(0, "n", g.size())
    t = t.reset_index()
    t["group"] = t.repo_id + " :: " + t.area
    t = t.drop(columns=["repo_id", "area"])
    t["dim"] = "repo×area"
    t["attr"] = "agent_only"
    out.append(t[t.n >= 10])
    res = pd.concat(out, ignore_index=True)
    res.to_csv("data/derived/debt_areas.csv", index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 300)
    print(res[res.dim != "repo×area"].to_string())


if __name__ == "__main__":
    main()

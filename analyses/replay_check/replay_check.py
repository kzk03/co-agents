"""止める直前のリポジトリの状態を作り直せるかの下調べ(2026-12-14 午後、A)。

何をしたか:
  止めた場面(data/derived/triples_judgments_all.parquet、729 行)から random_state=0 で 20 場面を選び、
  場面ごとに次の 6 段を試して、通ったか・通らなかった理由を 1 行に書く。エージェントも API も動かさない。
    1. repo の clone が data/repos にあるか(data/repos/_status.csv の status=ok)
    2. 元にする commit が決まるか。枝の選び方は pipeline/defs_at_session.py と同じ(セッションの branch が clone に
       あればそれ、無ければ HEAD)で、時刻を 3 通りにした:
         A: session_defs.parquet の commit そのまま(sessions.parquet の session_started_at より前の最新 commit)。
            ただし session_started_at はログの最初の呼び出しより 0〜360 時間あと(20 場面の中央値 約 12 時間)で、
            セッションの編集を取り込んだ後の commit を指すことが多かった。止める前の編集を全部当て直す
         B: ログの最初の呼び出しより前の最新 commit。止める前の編集を全部当て直す
         C: 止めた呼び出しより前の最新 commit。その commit の時刻より後の編集だけ当て直す
       (どれも git rev-list -1 --before=<時刻> <枝>。時刻は committer の時刻なので rebase で変わることがある)
    3. その commit を作業用ディレクトリ(/replay_tmp = ホストの /mnt/data1/kazuki-h/replay_tmp)に展開できるか
       (blobless clone なので git read-tree -u で blob をまとめて取りに行く。index も作業用に置き、
        data/repos に worktree の記録は作らない。取ってきた blob は data/repos の object に溜まる)
    4. 止めた呼び出しより前の、成功した Edit / Write / MultiEdit を順に当て直す。
       Edit は old_string がちょうど 1 回見つかるとき(replace_all なら 1 回以上)だけ当たりとする。
       あわせて、途中の Read の結果(行番号つきの本文)と、その時点の作り直したファイルの中身を行ごとに比べる(確かめ)。
    5. 止めるより前の Bash で、ファイルを変えうるもの(git checkout/stash/reset/pull、mv/rm、sed -i、
       リダイレクト書き込み、パッケージの install、format/fix、生成)を数える。当て直さないので危険の印。
       Agent/Task(サブエージェント)の呼び出しも数える(中の編集はこのログに出ないことがある)。
    6. 判定: C → B → A の順に、編集が全部当たり Read とも全部合う取り方を探し、見つかればそれを採る。
       そのうえでファイルを変えうる Bash(C なら commit の時刻より後のものだけ)・サブエージェント・他の編集道具が
       あれば「一部(Bash の変更あり)」、無ければ「再現できる」。見つからなければ「できない(理由)」。
       注意: 当て直す編集も Read も 0 件なら「外れなし」になるので、確かめの件数(C_s4_applied・C_s4_read_ok)も見ること。
       Bash の印は正規表現で広めに取っている(/tmp への書き出し等も数える)ので多めに出る。

場面の結び付け(止めた呼び出しの repo_id・ts・tool_call_id を取る):
  source ごとに元の表へ (session_id, norm_reason, rej_cmd) で結ぶ。どれも str にしてから結ぶ。
    却下・差あり → triples_judgment_sort.parquet、中断・C あり/なし → interrupt_corrections.parquet、
    却下・通った案なし → triples_noacc_pool.parquet(rej_cmd が空でない行。judgment_pool.py と同じ)
  元の表で同じ鍵が重なるときは最初の行を使う(行が増えないことを assert で確かめる)。

使ったデータ: 上の表、data/swe-chat/conversations.parquet(tool_use / tool_result)、
  data/derived/session_defs.parquet、data/repos/*.git

出力: data/derived/replay_check_20.csv(1 場面 1 行)
再現:
  mkdir -p /mnt/data1/kazuki-h/replay_tmp
  nice -n 10 docker compose run --rm -T -v /mnt/data1/kazuki-h/replay_tmp:/replay_tmp app \
      python analyses/replay_check/replay_check.py
  (GitHub から blob を取るので数分〜十数分。作業用ディレクトリは場面ごとに消す)
"""
import json
import os
import re
import shutil
import subprocess
import time

import duckdb
import pandas as pd

N, SEED = 20, 0
TMP = "/replay_tmp"
OUT = "data/derived/replay_check_20.csv"
CONV = "data/swe-chat/conversations.parquet"

# ---------------------------------------------------------------- 場面を選んで結ぶ
P = pd.read_parquet("data/derived/triples_judgments_all.parquet")
assert len(P) == 729, len(P)
S = P.sample(N, random_state=SEED).reset_index(drop=True)

KEY = ["session_id", "norm_reason", "rej_cmd"]
COLS = KEY + ["repo_id", "ts", "tool_call_id"]


def keyed(d):
    d = d.copy()
    for k in KEY:
        d[k] = d[k].map(str)
    return d[COLS].drop_duplicates(KEY)


j = keyed(pd.read_parquet("data/derived/triples_judgment_sort.parquet"))
x = keyed(pd.read_parquet("data/derived/interrupt_corrections.parquet"))
q = pd.read_parquet("data/derived/triples_noacc_pool.parquet")
q = keyed(q[q.rej_cmd.notna()])
SRC = {"却下・差あり": j, "中断・C あり": x, "中断・C なし": x, "却下・通った案なし": q}
parts = []
for src, g in S.groupby("source"):
    m = g.merge(SRC[src], on=KEY, how="left")
    assert len(m) == len(g), (src, len(m), len(g))
    parts.append(m)
S = pd.concat(parts).sort_values(["source", "session_id"]).reset_index(drop=True)
assert len(S) == N and S.tool_call_id.notna().all(), S[S.tool_call_id.isna()]

status = pd.read_csv("data/repos/_status.csv")
REPO = status[status.status == "ok"].set_index("repo_id").path.to_dict()
SD = pd.read_parquet("data/derived/session_defs.parquet").drop_duplicates("session_id").set_index("session_id")

con = duckdb.connect()
con.execute("SET threads TO 1")
sids = list(S.session_id.unique())
L = con.execute(f"""select session_id, role, tool_name, tool_call_id, timestamp, turn_number, content_block_index,
                           tool_input_json, command, content
                    from '{CONV}' where session_id in ({",".join("?" * len(sids))})
                      and role in ('tool_use', 'tool_result')""", sids).df()


# ---------------------------------------------------------------- git
def git(path, *args, env=None, timeout=900):
    r = subprocess.run(["git", "-C", path, *args], capture_output=True, text=True, errors="replace",
                       env={**os.environ, **(env or {})}, timeout=timeout)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


# ---------------------------------------------------------------- Bash の危険の印
RISK = [
    ("git_tree", r"\bgit\s+(-C\s+\S+\s+)?(checkout|switch|stash|reset|merge|rebase|pull|cherry-pick|restore|apply|am|revert|clean|mv|rm)\b"),
    ("fs", r"(^|[;&|]\s*|\s)(mv|rm|cp|touch|mkdir|patch|unzip|tar\s+-?x)\s|\bsed\s+(-\S*\s+)*-i|\btee\s|\bperl\s+-\S*i"),
    ("redirect", r"(?<![0-9&])>{1,2}\s*(?!/dev/null|&)[^\s|&;]+"),
    ("install", r"\b(npm|pnpm|yarn|bun)\s+(i|install|add|remove|update|upgrade)\b|\bpip3?\s+install\b|\buv\s+(add|sync|pip|lock)\b|"
                r"\bcargo\s+(add|update)\b|\bgo\s+(get|mod\s+tidy)\b|\bpoetry\s+(add|install|lock)\b|\bbundle\s+install\b|\bcomposer\s+(install|require|update)\b"),
    ("format_gen", r"--fix\b|--write\b|\bprettier\b|\bblack\b|\bruff\s+format\b|\bgofmt\s+-w|\bgo\s+generate\b|\bgenerate\b|\bcodegen\b|\bmigrate\b|\bswiftformat\b"),
]
COMMIT = re.compile(r"\bgit\s+(-C\s+\S+\s+)?commit\b")


def bash_risks(cmd):
    c = re.sub(r"<<'?EOF'?.*?\nEOF", "", str(cmd), flags=re.S)  # heredoc の本文(commit メッセージ等)は見ない
    return [k for k, p in RISK if re.search(p, c)]


# ---------------------------------------------------------------- 当て直し
def ok_result(res):
    if res is None:
        return False
    s = str(res)
    bad = ("<tool_use_error>", "doesn't want to proceed", "was rejected", "[Request interrupted")
    if any(b in s for b in bad):
        return False
    if s.startswith("PreToolUse") and "updated" not in s and "created" not in s:
        return False
    return True


def root_of(paths, tree):
    """絶対パスと commit のファイル一覧から、手元の repo の根の場所を多数決で決める。"""
    votes = {}
    for p in paths:
        segs = p.split("/")
        for i in range(1, len(segs)):
            suf = "/".join(segs[i:])
            if suf in tree:
                r = "/".join(segs[:i]) + "/"
                votes[r] = votes.get(r, 0) + 1
                break
    return max(votes, key=votes.get) if votes else None


READ_LINE = re.compile(r"^\s*(\d+)(?:→|\t)(.*)$")


def check_read(text, content):
    """Read の結果の行と、作り直したファイルの行を比べる。比べた行が全部同じなら True。"""
    if text is None:
        return None
    lines = text.replace("\r\n", "\n").split("\n")
    got = 0
    for ln in str(content).split("\n"):
        if ln.startswith("<system-reminder>") or ln.startswith("<"):
            break
        m = READ_LINE.match(ln)
        if not m:
            continue
        k, body = int(m.group(1)), m.group(2)
        if k - 1 >= len(lines):
            return False
        mine = lines[k - 1]
        if not (mine == body or (len(body) >= 1900 and mine.startswith(body[:1900]))):
            return False
        got += 1
    return True if got else None


def to_utc(x):
    t = pd.Timestamp(x)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def replay(i, tag, path, commit, eds, res, since):
    """commit を展開し、since より後の編集(と Read の確かめ)を当て直す。結果を tag_ つきの dict で返す。"""
    o = {f"{tag}_commit": commit}
    _, cdate, _ = git(path, "show", "-s", "--format=%cI", commit)
    o[f"{tag}_commit_date"] = cdate
    _, tree_s, _ = git(path, "ls-tree", "-r", "--name-only", commit)
    tree = set(tree_s.splitlines())
    root = root_of([p for p in eds.fp if p.startswith("/") or re.match(r"^[A-Za-z]:/", p)], tree)
    o[f"{tag}_local_root"] = root
    wt, idx = f"{TMP}/wt_{i}_{tag}", f"{TMP}/idx_{i}_{tag}"
    _cleanup(wt, idx)
    os.makedirs(wt)
    t0 = time.time()
    try:
        rc, _, err = git(path, f"--work-tree={wt}", "read-tree", "-u", "--reset", commit,
                         env={"GIT_INDEX_FILE": idx, "GIT_TERMINAL_PROMPT": "0"}, timeout=1200)
    except subprocess.TimeoutExpired:
        rc, err = -1, "timeout"
    o[f"{tag}_s3_seconds"] = round(time.time() - t0)
    o[f"{tag}_s3_ok"] = rc == 0
    if rc != 0:
        o[f"{tag}_s3_error"] = err.replace("\n", " ")[-160:]
        _cleanup(wt, idx)
        return o
    n = dict(applied=0, failed=0, outside=0, no_root=0, skipped_failed_call=0, read_ok=0, read_ng=0)
    fails = []
    E = eds[eds.timestamp > since] if since is not None else eds
    o[f"{tag}_n_edit_calls"] = int((E.tool_name != "Read").sum())
    for e in E.itertuples():
        if not ok_result(res.get(e.tool_call_id)):
            if e.tool_name != "Read":
                n["skipped_failed_call"] += 1
            continue
        fp = e.fp
        if root and fp.startswith(root):
            rel = fp[len(root):]
        elif fp and not fp.startswith("/") and not re.match(r"^[A-Za-z]:/", fp):
            rel = fp
        elif root is None:
            n["no_root"] += e.tool_name != "Read"
            continue
        else:
            n["outside"] += e.tool_name != "Read"
            continue
        f = os.path.join(wt, rel)
        cur = open(f, encoding="utf-8", errors="surrogateescape", newline="").read() if os.path.isfile(f) else None
        if e.tool_name == "Read":
            c = check_read(cur, res.get(e.tool_call_id))
            if c is True:
                n["read_ok"] += 1
            elif c is False:
                n["read_ng"] += 1
                fails.append(f"Read 不一致:{rel}")
            continue
        if e.tool_name == "Write":
            new = e.inp.get("content")
            if new is None:
                n["failed"] += 1
                fails.append(f"Write 本文なし:{rel}")
                continue
        else:
            subs = e.inp.get("edits") if e.tool_name == "MultiEdit" else [e.inp]
            new, why = cur, None
            for s in subs or []:
                old, nw = s.get("old_string", ""), s.get("new_string", "")
                if new is None:
                    if old == "":
                        new = nw
                        continue
                    why = "ファイルが無い"
                    break
                cnt = new.count(old) if old else 0
                if s.get("replace_all") in (True, "true") and cnt >= 1:
                    new = new.replace(old, nw)
                elif cnt == 1:
                    new = new.replace(old, nw, 1)
                else:
                    why = f"old_string が {cnt} 回"
                    if cnt == 0 and "REDACTED" in old:
                        why += "(REDACTED 入り)"
                    break
            if why:
                n["failed"] += 1
                fails.append(f"{e.tool_name} {why}:{rel}")
                continue
        os.makedirs(os.path.dirname(f), exist_ok=True)
        open(f, "w", encoding="utf-8", errors="surrogateescape", newline="").write(new)
        n["applied"] += 1
    o.update({f"{tag}_s4_{k}": v for k, v in n.items()})
    o[f"{tag}_s4_fail_examples"] = " || ".join(fails[:4])
    o[f"{tag}_s4_all_ok"] = n["failed"] == 0 and n["read_ng"] == 0 and n["no_root"] == 0
    _cleanup(wt, idx)
    return o


def replay_scene(i, r):
    row = dict(k=i, source=r.source, user_id=r.user_id, session_id=r.session_id, repo_id=r.repo_id,
               stop_tool_call_id=r.tool_call_id, rej_cmd=str(r.rej_cmd)[:120])
    # 1. clone
    path = REPO.get(r.repo_id)
    row["s1_clone"] = bool(path and os.path.isdir(path))
    if not row["s1_clone"]:
        row["verdict"] = "できない(clone が無い)"
        return row
    # セッションの呼び出しを並べ、止めた呼び出しより前を取る
    g = L[L.session_id == r.session_id]
    use = g[g.role == "tool_use"].drop_duplicates("tool_call_id").sort_values(["timestamp", "turn_number", "content_block_index"])
    res = g[g.role == "tool_result"].drop_duplicates("tool_call_id").set_index("tool_call_id").content.to_dict()
    hit = use[use.tool_call_id == r.tool_call_id]
    if hit.empty:
        row["verdict"] = "できない(止めた呼び出しがログに無い)"
        return row
    stop = hit.iloc[0]
    before = use[(use.timestamp < stop.timestamp) |
                 ((use.timestamp == stop.timestamp) & (use.turn_number < stop.turn_number))]
    row["log_first_ts"] = str(use.timestamp.min())
    row["stop_ts"] = str(stop.timestamp)
    row["n_calls_before"] = len(before)
    # 5. Bash
    sh = before[before.command.notna() & before.tool_call_id.map(lambda t: ok_result(res.get(t)))]
    risky = [(c, bash_risks(c), t) for c, t in zip(sh.command, sh.timestamp)]
    risky = [(c, k, t) for c, k, t in risky if k]
    row["n_bash_before"] = len(sh)
    row["n_bash_risky"] = len(risky)
    row["n_git_commit"] = int(sh.command.map(lambda c: bool(COMMIT.search(str(c)))).sum())
    row["bash_risky_kinds"] = "|".join(sorted({x for _, k, _ in risky for x in k}))
    row["bash_risky_examples"] = " || ".join(str(c).replace("\n", " ")[:90] for c, _, _ in risky[:4])
    row["n_subagent_before"] = int(before.tool_name.isin(["Agent", "Task"]).sum())
    other_edit = before.tool_name.fillna("").str.contains(r"apply_patch|NotebookEdit|edit_file|write_file|str_replace", case=False)
    row["n_other_edit_tools"] = int(other_edit.sum())
    eds = before[before.tool_name.isin(["Edit", "Write", "MultiEdit", "Read"])]
    eds = eds.assign(inp=eds.tool_input_json.map(lambda s: json.loads(s) if isinstance(s, str) else {}))
    eds = eds.assign(fp=eds.inp.map(lambda d: str(d.get("file_path") or "").replace("\\", "/")))
    # 2. commit の決め方を 3 通り試す
    sd = SD.loc[r.session_id] if r.session_id in SD.index else None
    if sd is not None:
        row.update(ref_used=sd.ref_used, session_branch=sd.branch, sessions_started_at=str(sd.t))
        row["started_at_minus_log_first_h"] = round((to_utc(sd.t) - to_utc(use.timestamp.min())).total_seconds() / 3600, 1)
    ref = sd.ref_used if sd is not None and isinstance(sd.ref_used, str) else "HEAD"

    def before_commit(t):
        _, c, _ = git(path, "rev-list", "-1", f"--before={to_utc(t).isoformat()}", ref)
        return c or None

    bases = {
        # A: session_defs の commit をそのまま(指示どおりの取り方)。止める前の編集を全部当て直す
        "A": (None if sd is None or pd.isna(sd.commit) else sd.commit, None),
        # B: 同じ枝で、ログの最初の呼び出しより前の最新 commit。止める前の編集を全部当て直す
        "B": (before_commit(use.timestamp.min()), None),
        # C: 同じ枝で、止めた呼び出しより前の最新 commit。その commit の時刻より後の編集だけ当て直す
        "C": (before_commit(stop.timestamp), "commit_time"),
    }
    for tag, (commit, since) in bases.items():
        row[f"{tag}_s2_ok"] = commit is not None
        if commit is None:
            continue
        if since == "commit_time":
            _, cdate, _ = git(path, "show", "-s", "--format=%cI", commit)
            since = to_utc(cdate)
            row["C_n_bash_risky_after"] = sum(t > since for _, _, t in risky)
            row["C_bash_risky_after_examples"] = " || ".join([str(c).replace("\n", " ")[:90] for c, _, t in risky if t > since][:4])
        row.update(replay(i, tag, path, commit, eds, res, since))
    # 6. 判定(B か C のどちらかで全部当たれば、その取り方を採る。C を先に見る)
    row["verdict_base"] = ""
    for tag in ("C", "B", "A"):
        if row.get(f"{tag}_s4_all_ok"):
            row["verdict_base"] = tag
            nb = row["n_bash_risky"] if tag != "C" else row.get("C_n_bash_risky_after", 0)
            if nb or row["n_subagent_before"] or row["n_other_edit_tools"]:
                row["verdict"] = "一部(Bash の変更あり)"
            else:
                row["verdict"] = "再現できる"
            break
    else:
        if not any(row.get(f"{t}_s3_ok") for t in "ABC"):
            row["verdict"] = "できない(commit を展開できない)"
        else:
            row["verdict"] = "できない(編集が当たらない/Read と合わない)"
    return row


def _cleanup(wt, idx):
    shutil.rmtree(wt, ignore_errors=True)
    for p in (idx, idx + ".lock"):
        if os.path.exists(p):
            os.remove(p)


rows = []
for i, r in enumerate(S.itertuples()):
    t = time.time()
    row = replay_scene(i, r)
    rows.append(row)
    print(i, r.repo_id, row.get("verdict"), row.get("verdict_base"), f"{time.time() - t:.0f}s", flush=True)
D = pd.DataFrame(rows)
D.to_csv(OUT, index=False)

print("\n件数(20 場面のうち)")
print("1 clone あり:", int(D.s1_clone.sum()))
for tag in "ABC":
    if f"{tag}_s2_ok" not in D:
        continue
    ok3 = D.get(f"{tag}_s3_ok", pd.Series(False, index=D.index)).fillna(False).astype(bool)
    m = D[ok3]
    print(f"[{tag}] 2 commit が決まる:", int(D[f"{tag}_s2_ok"].fillna(False).sum()),
          " 3 展開できた:", int(ok3.sum()),
          " 4 全部当たった(編集・Read とも外れなし):", int(m[f"{tag}_s4_all_ok"].fillna(False).astype(bool).sum()),
          " 当て直す編集が 1 件以上の場面:", int((m[f"{tag}_s4_applied"] + m[f"{tag}_s4_failed"] > 0).sum()),
          " 編集 当たり/外れ:", int(m[f"{tag}_s4_applied"].sum()), "/", int(m[f"{tag}_s4_failed"].sum()),
          " Read 合う/合わない:", int(m[f"{tag}_s4_read_ok"].sum()), "/", int(m[f"{tag}_s4_read_ng"].sum()))
print("5 ファイルを変えうる Bash がある場面:", int((D.get("n_bash_risky", 0) > 0).sum()),
      " サブエージェントがある場面:", int((D.get("n_subagent_before", 0) > 0).sum()))
print(D.verdict.value_counts().to_string())
print(D.verdict_base.value_counts().to_string())

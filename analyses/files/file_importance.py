"""RRR4-1: エージェントが触ったファイルごとの「重要さ」の記述(人の判断を使わない)。

何をするか
  (1) 対象: tool_calls_cond.parquet の action='file_edit'(Edit・Write・MultiEdit・NotebookEdit)、is_entireio でない、file_path あり。
      リポジトリの外(~/.claude/ の下・/tmp/・/private/tmp/・/var/folders/)は除く。セッションの始まり st = そのセッションの最初の呼び出しの時刻。
  (2) 相対パス: .claude/worktrees/<名>/ などの worktree の部分を落とし(file_rework.py と同じ正規表現)、
      (a) リポジトリ名(repo_id の / の後)の最初のディレクトリより後ろが git の履歴にあればそれ、
      (b) 無ければ履歴にある最長の後ろの部分(2 段以上、または 1 段で直前のディレクトリがリポジトリ名)、
      (c) どちらも無ければ (a)(リポジトリ名が無ければ絶対パスのまま)= 履歴に無い(新しい)ファイル。
  (3) 種類: analyses/files/file_kind.py の決まった規則(相対パスに当てる)。重要の束 = CI・DB・依存・ビルド・設定・インフラ・認証・セキュリティ、
      普通の束 = ソース・テスト・文書。
  (4) 履歴の中心さ(file_git_history.parquet、git_history.py): セッションの始まりより前の commit(--all、merge を除く、ファイル数 50 以下の commit)で
      n_prior = そのファイルに触れた commit 数、n_auth = 作者(メール)の数、cochg = 一緒に変わった別のファイルの数(重複を除く)、
      age_d = 最初にそのファイルに触れた commit からの日数。
      ホットスポット = n_prior ≥ 2 かつ、同じリポジトリでセッションの始まりより前に 1 回以上触れられたファイル全体の n_prior の 90 百分位以上。
      (ログの中のエージェント自身の commit で重要さが膨らまないよう、すべて「そのセッションより前」で数える。)
  (5) 規則の確かめ: 種類ごとに最大 3 本(エージェントの編集のパス、種類ごとに path で並べてから random_state=0)を
      data/derived/audit_samples/file_importance_2026-12-08.csv に書き、読んで judge 列を付けた(この docstring の末尾に結果)。
使ったデータ
  data/derived/tool_calls_cond.parquet、data/derived/file_git_history.parquet(analyses/files/git_history.py)
出力
  data/derived/file_importance_calls.parquet  1 行 = 1 編集の呼び出し(session_id, user_id, repo_id, tool_call_id, turn_number, ts, st,
      perm_mode, outcome, rel, in_hist, kind, grp, n_prior, n_auth, cochg, age_d, hotspot)
  data/derived/file_importance_kinds.csv      種類ごとの呼び出し数・ファイル数・人数・履歴の中心さの中央値
  関数 prior_metrics(con, 表名) は link_behavior.py からも使う(exec で読む)
再現
  docker compose run --rm -T app python analyses/files/git_history.py
  docker compose run --rm -T app python analyses/files/file_importance.py   (約 1 分。乱数は例の抜き出しの random_state=0 だけ)
結果(2026-12-08)
  編集の呼び出し 226,703 → リポジトリの中 214,469(539 人・8,716 セッション)。履歴のあるリポジトリの呼び出し 91.3%、パスが履歴に見つかった 83.2%。
  種類(呼び出しの割合): ソース 53.5%・文書 18.6%・テスト 13.0%・その他 3.8%・依存・ビルド 2.8%・設定・インフラ 2.8%・エージェント設定 2.3%・
    CI 1.5%・認証・セキュリティ 1.2%・DB 0.5%。重要の束は計 18,840(8.8%)。
  前の commit 数の中央: CI 4・依存・ビルド 3・ソース 2・認証 2・テスト 1・設定 1・DB 0・文書 0。ホットスポットの呼び出し(履歴のあるもの)34%
    (エージェントはよく変わるファイルを繰り返し直すので、呼び出しで数えると上位 10% のファイルが 3 分の 1 を占める)。
  規則の確かめ(audit_samples/file_importance_2026-12-08.csv、33 本): yes 26・partly 4・no 3。重要の束の 15 本では yes 11・partly 3・no 1
    (no: 翻訳ファイル lang/es/passwords.php が名前だけで認証に入った)。他の no: docs/ の下の JS を文書に、Nx の project.json をその他に。
    → 種類は粗い目安。認証・セキュリティは名前の語だけで決めるので最も粗い。
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/files")
from file_kind import group, kind  # noqa: E402

WT = re.compile(r"/(\.claude/worktrees|\.worktrees|[^/]+\.worktrees|worktrees)/[^/]+/")
OUT = re.compile(r"^(/Users|/home)/[^/]+/\.claude/|^/root/\.claude/|^~/\.claude/|^/tmp/|^/private/tmp/|^/var/folders/|^/private/var/")


def load_paths(con):
    con.sql("""create or replace table hist as select * from 'data/derived/file_git_history.parquet' where nfiles <= 50""")
    ps = {}
    for r, p in con.sql("select distinct repo_id, path from 'data/derived/file_git_history.parquet'").fetchall():
        ps.setdefault(r, set()).add(p)
    return ps


def to_rel(p, repo, pathset):
    if not isinstance(p, str) or not p or OUT.search(p):
        return None, False
    q = WT.sub("/", p.replace("\\", "/"))
    parts = [x for x in q.split("/") if x and x != "."]
    base = str(repo).split("/")[-1].lower()
    low = [x.lower() for x in parts]
    by_name = "/".join(parts[low.index(base) + 1:]) if base in low else None
    if by_name and by_name in pathset:
        return by_name, True
    for i in range(len(parts)):
        s = "/".join(parts[i:])
        if s in pathset and (len(parts) - i >= 2 or (i > 0 and low[i - 1] == base)):
            return s, True
    if by_name:
        return by_name, False
    return (q if not q.startswith("/") else "/".join(parts[-4:])) if parts else None, False


def prior_metrics(con, tab):
    """tab: (uid, repo_id, rel, st) の表名。st は timestamp。uid ごとに履歴の指標を返す。"""
    con.sql(f"""create or replace table _q as select uid, repo_id, rel, epoch(st)::bigint as sts from {tab}""")
    m = con.sql("""
      with h as (select q.uid, q.sts, h.sha, h.ct, h.author from _q q join hist h on h.repo_id = q.repo_id and h.path = q.rel
                 where h.ct < q.sts),
           a as (select uid, count(distinct sha) n_prior, count(distinct author) n_auth, (max(sts) - min(ct)) / 86400.0 age_d
                 from h group by uid),
           c as (select h.uid, count(distinct h2.path) - 1 cochg from h join hist h2 on h2.sha = h.sha
                 join _q q on q.uid = h.uid and h2.repo_id = q.repo_id group by h.uid)
      select q.uid, coalesce(a.n_prior, 0) n_prior, coalesce(a.n_auth, 0) n_auth, coalesce(c.cochg, 0) cochg, a.age_d
      from _q q left join a using (uid) left join c using (uid)""").df()
    # ホットスポット: 同じリポジトリ・同じ始まりの時点で触れられたことのあるファイルのうち、n_prior がこのファイルより「少ない」ものの割合
    # (同点を上に数えない百分位)が 0.9 以上、かつ n_prior ≥ 2
    con.register("_m", m[["uid", "n_prior"]])
    pr = con.sql("""
      with s as (select distinct repo_id, sts from _q),
           f as (select s.repo_id, s.sts, h.path, count(distinct h.sha) n from s join hist h on h.repo_id = s.repo_id and h.ct < s.sts
                 group by all),
           tot as (select repo_id, sts, count(*) nf from f group by all),
           qq as (select q.uid, q.repo_id, q.sts, m.n_prior from _q q join _m m using (uid) where m.n_prior > 0),
           lo as (select qq.uid, count(f.path) nlow from qq left join f on f.repo_id = qq.repo_id and f.sts = qq.sts and f.n < qq.n_prior
                  group by qq.uid)
      select qq.uid, lo.nlow::double / tot.nf pct, tot.nf from qq join lo using (uid) join tot using (repo_id, sts)""").df()
    m = m.merge(pr, on="uid", how="left")
    m["hotspot"] = ((m.n_prior >= 2) & (m.pct.fillna(0) >= 0.9)).astype(float)
    return m


if __name__ == "__main__":
    con = duckdb.connect()
    ps = load_paths(con)
    calls = con.sql("""
      select session_id, user_id, repo_id, tool_call_id, turn_number, tool_name, timestamp ts, perm_mode, outcome, file_path,
             min(timestamp) over (partition by session_id) st
      from 'data/derived/tool_calls_cond.parquet' where action = 'file_edit' and not is_entireio and file_path is not null""").df()
    calls = calls.sort_values(["session_id", "ts", "turn_number", "tool_call_id"]).reset_index(drop=True)
    cache = {}
    rel, inh = [], []
    for p, r in zip(calls.file_path, calls.repo_id):
        k = (p, r)
        if k not in cache:
            cache[k] = to_rel(p, r, ps.get(r, set()))
        rel.append(cache[k][0])
        inh.append(cache[k][1])
    calls["rel"], calls["in_hist"] = rel, inh
    n0 = len(calls)
    calls = calls[calls.rel.notna()].reset_index(drop=True)
    calls["has_repo"] = calls.repo_id.isin(ps.keys())
    calls["kind"] = calls.rel.map(kind)
    calls["grp"] = calls.kind.map(group)
    u = calls[["repo_id", "rel", "st"]].drop_duplicates().reset_index(drop=True)
    u["uid"] = np.arange(len(u))
    con.register("u_df", u)
    con.sql("create or replace table u as select * from u_df")
    m = prior_metrics(con, "u")
    u = u.merge(m, on="uid")
    calls = calls.merge(u.drop(columns="uid"), on=["repo_id", "rel", "st"], how="left")
    calls.loc[~calls.has_repo, ["n_prior", "n_auth", "cochg", "age_d", "hotspot", "pct", "nf"]] = np.nan
    calls = calls.sort_values(["session_id", "ts", "turn_number", "tool_call_id"]).reset_index(drop=True)
    calls.drop(columns=["file_path"]).to_parquet("data/derived/file_importance_calls.parquet", index=False)
    print(f"編集の呼び出し {n0} → リポジトリの中 {len(calls)}(人 {calls.user_id.nunique()}、セッション {calls.session_id.nunique()})")
    print(f"履歴のあるリポジトリ {calls.has_repo.mean():.1%}、履歴にパスが見つかった {calls.in_hist.mean():.1%}")
    h = calls[calls.has_repo]
    t = calls.groupby("kind").agg(呼び出し=("tool_call_id", "size"), ファイル=("rel", "nunique"), 人=("user_id", "nunique"))
    t["割合%"] = (100 * t.呼び出し / len(calls)).round(1)
    t2 = h.groupby("kind").agg(履歴にある=("in_hist", "mean"), n_prior中央=("n_prior", "median"), 作者中央=("n_auth", "median"),
                               同時変更中央=("cochg", "median"), 年齢日中央=("age_d", "median"), ホット=("hotspot", "mean"))
    t = t.join(t2.round(3)).sort_values("呼び出し", ascending=False)
    t.to_csv("data/derived/file_importance_kinds.csv")
    pd.set_option("display.width", 250)
    print(t.to_string())
    # 規則の確かめの例(種類ごとに 3 本。履歴のあるリポジトリのファイルに限り、ホットスポットの例も 3 本)
    u0 = calls[calls.has_repo][["kind", "rel", "repo_id", "hotspot", "n_prior", "pct"]].drop_duplicates(["kind", "rel"])
    u0 = u0.sort_values(["kind", "rel", "repo_id"]).reset_index(drop=True)
    s = pd.concat([u0[u0.kind == k].sample(min(3, int((u0.kind == k).sum())), random_state=0) for k in sorted(u0.kind.unique())] +
                  [u0[u0.hotspot == 1].sample(3, random_state=0).assign(kind=lambda d: d.kind + "(ホット)")])
    s["judge"] = ""
    s["note"] = ""
    print(s.to_string())
    s.to_csv("data/derived/file_importance_audit_draft.csv", index=False)  # 読んだ判断は audit_samples/file_importance_2026-12-08.csv

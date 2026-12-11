"""QQQ1-3: file_attribution の 'mixed'(エージェントが書いたファイルが、コミット時にはエージェントの版と違う)が
「人がエージェントのコードを手直しした」印として使えるかを確かめ、使える部分について場所・種類ごとの割合を出す。

何をしたか
  1. commits.parquet の file_attribution(JSON: path → {attribution, agent_version, committed_version})を読み、
     attribution='mixed' の行について agent_version と committed_version の差を行単位で取る(difflib)。
     entireio/cli リポジトリは除く。
  2. 差の性質で分ける(上から順に):
       整形のみ      空白・改行だけの違い、または空白・引用符・末尾カンマ・セミコロンを除くと同じ
       エージェントの続き  エージェントの版がコミット版の一部をそのまま含み、差が追加だけ(コミット版 = エージェント版 + 追記)
                       ※ 人が書き足した場合も入るので、別に数える
       シェル・整形器の疑い  同じセッション(checkpoint_pk で conversations と結ぶ)でエージェントが Bash でそのファイル名に触れた
                       (sed / perl / mv / cat > など)か、整形器・lint --fix(prettier, eslint --fix, black, ruff, gofmt, cargo fmt …)を走らせた
       内容の変更    上のどれでもない(人の手直しの候補)
  3. 「内容の変更」から無作為 20 件(seed=0)、ほかの区分から 5 件ずつ、差分の抜粋を data/derived/rework_mixed_samples.csv に出し、
     目で読んで人の手直しかどうかを判定した(結果は報告に記載)。
  4. 場所・種類ごとに、エージェントが書いたファイル(agent_only + mixed)のうち「内容の変更」の mixed になった割合を出す。
     場所 = コミットの相対パスの 1 段目(dir1)、種類 = lib/fine_keys.py の file_key。

入力: data/swe-chat/commits.parquet(62,333 行。file_attribution, checkpoint_pk, user_id, repo_id)、
      data/swe-chat/conversations.parquet(checkpoint_pk → session_id、tool_use の Bash command)
出力: data/derived/rework_mixed.parquet(mixed 1 行 1 ファイル: cls, n_add, n_del, dir1, kind …)
      data/derived/rework_mixed.csv(level × area: written, mixed_content, rate、全体とユーザー別)
      data/derived/rework_mixed_samples.csv(精度確認用の差分抜粋)
再現: docker compose run --rm -T app python analyses/understanding/rework_mixed.py
      (前提なし。commits.parquet と conversations.parquet だけを使う。乱数は抜き出しの seed=0 だけ。約 6 分)
結果(2026-12-03): エージェントが書いたファイル 61,693 のうち mixed 13,218(内容の変更 8,545 / 整形のみ 2,352 /
  シェル・整形器の疑い 1,753 / 追記だけ 568)。「内容の変更」20 例を読むと、人の手直しらしいのは 2〜3 件だけ
  (大半はエージェントの別セッションでの続きの作業、整形器の見逃し、匿名化 REDACTED の差)。
  → mixed は「人がエージェントのコードを手直しした」印としては使えない。rework_mixed.csv の率は参考値。
"""
import difflib
import json
import os
import re
import sys

import duckdb
import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, "lib")
from fine_keys import file_key  # noqa: E402

FMT = re.compile(r"prettier|eslint\b.*--fix|\bblack\b|\bruff\b|gofmt|goimports|cargo fmt|rustfmt|\bbiome\b|dprint|"
                 r"(npm|pnpm|yarn|bun) (run )?(format|lint|fmt)|pre-commit|swiftformat|ktlint|clang-format|isort|autopep8|stylua|mix format|rubocop -a")
SHELL_EDIT = re.compile(r"\bsed\b|\bperl\b|\bawk\b|\bmv\b|\bcp\b|>|\btee\b|\bpatch\b|git (apply|checkout|restore|stash|merge|rebase|cherry-pick)")


def norm(s):
    return re.sub(r"[\s'\"`;,]", "", s)


rows, written = [], []
f = pq.ParquetFile("data/swe-chat/commits.parquet")
for b in f.iter_batches(columns=["commit_sha", "user_id", "repo_id", "checkpoint_pk", "file_attribution"], batch_size=500):
    for r in b.to_pylist():
        fa = r.pop("file_attribution")
        if r["repo_id"] == "entireio/cli" or not fa or len(fa) < 5:
            continue
        try:
            d = json.loads(fa)
        except ValueError:
            continue
        for p, x in d.items():
            if not isinstance(x, dict):
                continue
            at = x.get("attribution")
            if at in ("agent_only", "mixed"):
                written.append({**r, "path": p, "attr": at})
            if at != "mixed":
                continue
            av, cv = x.get("agent_version") or "", x.get("committed_version") or ""
            al, cl = av.splitlines(), cv.splitlines()
            if len(al) + len(cl) > 20000:
                ops = None
            else:
                ops = difflib.SequenceMatcher(None, al, cl, autojunk=False).get_opcodes()
            n_add = sum(j2 - j1 for t, i1, i2, j1, j2 in ops if t in ("insert", "replace")) if ops else None
            n_del = sum(i2 - i1 for t, i1, i2, j1, j2 in ops if t in ("delete", "replace")) if ops else None
            snip = []
            if ops:
                for t, i1, i2, j1, j2 in ops:
                    if t == "equal":
                        continue
                    snip += ["-" + s[:160] for s in al[i1:i2][:4]] + ["+" + s[:160] for s in cl[j1:j2][:4]]
                    if len(snip) > 14:
                        break
            rows.append({**r, "path": p, "len_a": len(al), "len_c": len(cl), "n_add": n_add, "n_del": n_del,
                         "ws_only": av.split() == cv.split(), "fmt_like": norm(av) == norm(cv),
                         "append_only": bool(ops) and n_del == 0, "empty_a": not av.strip(), "diff": "\n".join(snip[:16])})
M = pd.DataFrame(rows).drop_duplicates(["commit_sha", "checkpoint_pk", "path"])
Wr = pd.DataFrame(written).drop_duplicates(["commit_sha", "checkpoint_pk", "path"])
print("エージェントが書いたファイル(agent_only + mixed):", len(Wr), " うち mixed:", len(M), "ユーザー", M.user_id.nunique(), "リポジトリ", M.repo_id.nunique())

# 同じセッションでのエージェントの Bash(シェルでの書き換え・整形器)
con = duckdb.connect()
con.register("M", M[["checkpoint_pk"]].drop_duplicates())
B = con.sql("""select c.checkpoint_pk, string_agg(c.command, '\n') cmds from 'data/swe-chat/conversations.parquet' c
  where c.checkpoint_pk in (select checkpoint_pk from M) and c.turn_type='tool_use' and c.tool_name='Bash' and c.command is not null
  group by 1""").df()
has_conv = set(con.sql("""select distinct checkpoint_pk from 'data/swe-chat/conversations.parquet' where checkpoint_pk in (select checkpoint_pk from M)""").df().checkpoint_pk)
cm = dict(zip(B.checkpoint_pk, B.cmds))


def shell_flag(ck, path):
    c = cm.get(ck) or ""
    if not c:
        return False
    if FMT.search(c):
        return True
    base = os.path.basename(path)
    return any(base in ln and SHELL_EDIT.search(ln) for ln in c.splitlines())


M["has_conv"] = M.checkpoint_pk.isin(has_conv)
M["shell"] = [shell_flag(k, p) for k, p in zip(M.checkpoint_pk, M.path)]


def cls(r):
    if r.ws_only or r.fmt_like:
        return "整形のみ"
    if r.empty_a:
        return "エージェント版が空"
    if r.append_only:
        return "追記だけ"
    if r.shell:
        return "シェル・整形器の疑い"
    return "内容の変更"


M["cls"] = M.apply(cls, axis=1)
M["dir1"] = M.path.map(lambda p: p.split("/")[0] if "/" in p else "(root)")
M["kind"] = M.path.map(lambda p: file_key("/" + p))
print("\n区分:")
print(M.groupby("cls").agg(n=("path", "size"), users=("user_id", "nunique"), 会話あり=("has_conv", "mean"),
                           中央値_追加行=("n_add", "median"), 中央値_削除行=("n_del", "median")).to_string())
M.drop(columns=["diff"]).to_parquet("data/derived/rework_mixed.parquet", index=False)

smp = pd.concat([M[M.cls == "内容の変更"].sample(min(20, (M.cls == "内容の変更").sum()), random_state=0)] +
                [g.sample(min(5, len(g)), random_state=0) for c, g in M[M.cls != "内容の変更"].groupby("cls")])
smp[["cls", "user_id", "repo_id", "commit_sha", "path", "len_a", "len_c", "n_add", "n_del", "shell", "diff"]].to_csv(
    "data/derived/rework_mixed_samples.csv", index=False)

# 場所・種類ごとの割合
Wr["dir1"] = Wr.path.map(lambda p: p.split("/")[0] if "/" in p else "(root)")
Wr["kind"] = Wr.path.map(lambda p: file_key("/" + p))
key = ["commit_sha", "checkpoint_pk", "path"]
Wr = Wr.merge(M[key + ["cls"]], on=key, how="left")
Wr["content"] = Wr.cls.eq("内容の変更")
res = []
for lvl in ["kind", "dir1"]:
    for scope, keys in [("全体", []), ("ユーザー別", ["user_id"]), ("リポジトリ別", ["repo_id"])]:
        g = Wr.groupby(keys + [lvl]).agg(written=("path", "size"), mixed_content=("content", "sum"), users=("user_id", "nunique")).reset_index()
        g = g.rename(columns={lvl: "area"})
        g["level"], g["scope"], g["rate"] = lvl, scope, g.mixed_content / g.written
        res.append(g)
R = pd.concat(res, ignore_index=True)
R.to_csv("data/derived/rework_mixed.csv", index=False)
for lvl in ["kind", "dir1"]:
    x = R[(R.scope == "全体") & (R.level == lvl) & (R.written >= 500)].sort_values("rate", ascending=False)
    print(f"\n[{lvl}] エージェントが書いたファイル 500 以上:")
    print(x[["area", "written", "mixed_content", "users", "rate"]].head(25).to_string(index=False))

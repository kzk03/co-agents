"""CC3: 項目の「何を」を細かくしても、同じ人の繰り返しが残るか。

細かい対象(key):
  ファイル編集: ファイルの種類(テスト / 設定(json・yaml・toml・.env など)/ ドキュメント(md・txt)/ CI・git(.github・.gitignore)/
                Claude の設定(CLAUDE.md・.claude/)/ ソース(拡張子ごと))
  実行・テスト・ビルド・ネットワーク: コマンドの最初のプログラム名(npm・pnpm・python・pytest・cargo・docker・ssh・curl など)
後のセッションでの、同じ (行為の大分類, key) の止める率を、
  前に同じ key を止めた / 前に同じ大分類の別の key だけ止めた / 前にその大分類を止めたことがない(ほかは止めた)
で比べる。
出力: data/derived/repeat_fine.csv
実行: docker compose run --rm -T app python analyses/repeat/repeat_fine.py
"""
import os
import re
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")

from actions import skeleton  # noqa: E402
from plotstyle import group  # noqa: E402

WRAP = {"sudo", "env", "time", "nohup", "rtk", "timeout", "npx", "bunx", "uvx", "uv", "pnpx"}
SKIP = {"cd", "pushd", "popd", "source", ".", "export", "set", "echo"}  # 区切りごと飛ばす


def file_key(p):
    p = str(p or "").lower()
    b = os.path.basename(p)
    if re.search(r"(^|/)(tests?|__tests__|spec)(/|$)|(_test|\.test|\.spec|test_)", p):
        return "テスト"
    if "claude.md" in b or "/.claude/" in p or "agents.md" in b:
        return "エージェントの設定"
    if "/.github/" in p or b in (".gitignore", ".gitattributes"):
        return "CI・git"
    if re.search(r"\.(json|ya?ml|toml|ini|cfg|env|lock)$|(^|/)\.env|dockerfile|makefile", b):
        return "設定"
    if re.search(r"\.(md|mdx|txt|rst)$", b):
        return "ドキュメント"
    ext = os.path.splitext(b)[1]
    return "ソース" + ext if ext else "その他"


def cmd_key(c):
    for seg in re.split(r"&&|\|\||;|\|", skeleton(str(c or ""))):
        t = [x for x in seg.split() if not re.match(r"^\w+=", x)]
        if t and t[0] in SKIP:
            continue
        while t and (t[0] in WRAP or t[0].startswith("-")):
            t = t[1:]
        if t:
            return os.path.basename(t[0])
    return "(空)"


c = duckdb.sql("""select user_id, session_id, timestamp ts, action, outcome, command, file_path from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and action in ('file_edit','run','bash_other','test_build','network') and timestamp is not null""").df()
c["grp"] = c.action.map(group)
c["key"] = [file_key(f) if a == "file_edit" else cmd_key(m) for a, f, m in zip(c.action, c.file_path, c.command)]
c["veto"] = c.outcome.isin(["rejected", "interrupted"]).astype(int)
sg = c.groupby(["user_id", "session_id", "grp", "key"]).agg(n=("veto", "size"), v=("veto", "sum")).reset_index()
sg["start"] = sg.session_id.map(c.groupby("session_id").ts.min())
rows = []
for u, g in sg.groupby("user_id"):
    seen = {}          # grp -> 止めた key の集合
    for s, cur in g.sort_values("start").groupby("session_id", sort=False):
        for r in cur.itertuples():
            ks = seen.get(r.grp, set())
            state = "前に同じ key を止めた" if r.key in ks else "前に同じ大分類の別の key だけ止めた" if ks else "前にこの大分類を止めていない"
            rows.append((u, r.grp, r.key, state, r.n, r.v))
        for gg, kk in cur[cur.v > 0][["grp", "key"]].itertuples(index=False):
            seen.setdefault(gg, set()).add(kk)
d = pd.DataFrame(rows, columns=["user_id", "grp", "key", "state", "n", "v"])
t = d.groupby(["grp", "state"]).agg(人=("user_id", "nunique"), 呼び出し=("n", "sum"), 止めた=("v", "sum"))
t["止める率(‰)"] = (1000 * t.止めた / t.呼び出し).round(2)
t.to_csv("data/derived/repeat_fine.csv")
pd.set_option("display.width", 220)
print(t.to_string())
print("\nよく止められる key(ファイル編集):", c[(c.action == "file_edit") & (c.veto == 1)].key.value_counts().head(8).to_dict())
print("よく止められる key(実行など):", c[(c.action != "file_edit") & (c.veto == 1)].key.value_counts().head(12).to_dict())

"""B2 の続き(2026-12-14 夜): 止めた時点の md に名前が無く、後のセッションの md に名前が出た判断(主張 195 の 9 件)を読む用に書き出す。

なぜ
  主張 195 の「後で書き足されたか」は名前の照合だけの上限(127 のうち 9、7.1%)。9 件で、後の md の該当行が
  人の判断(言葉が指した選択)を書いたものかを読む。
定義
  judgment_map.parquet の md_absent かつ md_later。後の md = 同じ人×リポジトリで止めより後に始まった最後のセッションの開始時の定義ファイル。
  その md で当たった要素の名前を含む行を出す(judgment_map.py と同じ取り方)。
出力
  data/derived/audit_samples/triples_judgment_map_later.tsv(判定 列に読んだ結果)
再現手順
  docker compose run --rm -T app python analyses/triples_edit/judgment_map.py
  docker compose run --rm -T app python analyses/triples_edit/later_md_read.py
"""
import re
import subprocess

import duckdb
import pandas as pd

OUT = "data/derived"
# ---- md の取り方(judgment_map.py と同じ。ここにコピー)
SD = pd.read_parquet(f"{OUT}/session_defs.parquet").set_index("session_id")
st = pd.read_csv("data/repos/_status.csv").set_index("repo_id").path.to_dict()


def md_of(sid):
    if sid not in SD.index:
        return None
    r = SD.loc[sid]
    if not r.n_def or pd.isna(r.n_def):
        return ""
    path, out = st.get(r.repo_id), []
    for f in re.split(r"[,;|\n]\s*", r.def_files if isinstance(r.def_files, str) else ""):
        if f and path and r.commit:
            out.append(subprocess.run(["git", "-C", path, "show", f"{r.commit}:{f}"], capture_output=True, text=True,
                                      errors="replace").stdout)
    return "\n".join(out)


def lines_with(text, names):
    return [L.strip()[:200] for L in (text or "").split("\n")
            if any(re.search(r"(?<![\w-])" + re.escape(n.lower()) + r"(?![\w-])", L.lower()) for n in names)]


con = duckdb.connect()
con.sql("set enable_progress_bar=false")
calls = con.sql("""select session_id, user_id, repo_id, min(timestamp) as start
                   from 'data/derived/tool_calls_cond.parquet' where timestamp is not null group by all""").df()
calls["start"] = pd.to_datetime(calls.start, utc=True).dt.tz_localize(None)
calls = calls.drop_duplicates("session_id")

m = pd.read_parquet(f"{OUT}/triples_judgment_map.parquet")
z = m[m.md_absent & (m.md_later == True)]  # noqa: E712
out = []
for _, r in z.iterrows():
    u = calls[(calls.user_id == r.user_id) & (calls.repo_id == r.repo_id) & (calls.start > pd.Timestamp(r.ts))
              & (calls.session_id != r.session_id)].sort_values("start")
    L = lines_with(md_of(u.session_id.iloc[-1]), r["names"].split())
    out.append({"session_id": r.session_id, "kind": r.kind, "md_state": r.md_state, "理由": " ".join(str(r.norm_reason).split())[:200],
                "要素": r["items"], "後の_md_の行": " ⏎ ".join(L[:5])[:500], "判定": ""})
pd.DataFrame(out).to_csv(f"{OUT}/audit_samples/triples_judgment_map_later.tsv", sep="\t", index=False)
print(len(out))

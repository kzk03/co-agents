"""L1: Human.md の試作。人ごとに、2 セッション以上で止めた (行為, 特徴) を項目にする。

項目の欄(README の書式の叩き台に合わせる):
  何を       : 行為の大分類
  どんなときに: commit・push はコマンドの特徴(共著者表記・add -A / main 宛て・force・-u)、それ以外は「—」
  人の止め方 : 止めた後の内訳でいちばん多いもの(止めたまま / 別の作業に変えさせた / 確認してから通した / 直させた)
  例         : 止めた理由の文(短いもの 2 つ)
  根拠       : 止めたセッションの数、最初と最後の日付
出力: docs/archive/humanmd/humanmd_examples.md(項目の多い人から 8 人分、人は A, B, … と呼ぶ)、data/derived/humanmd_items.parquet
実行: docker compose run --rm -T app python analyses/humanmd/draft_humanmd.py
"""
import re
import string
import sys

import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import group  # noqa: E402

FEAT = {"git_commit": [("共著者表記を入れる", r"(?i)co-authored-by|generated with"), ("git add -A・. で全部含める", r"git add\s+(-A|--all|\.)(\s|$|&)")],
        "git_push": [("main・master に push する", r"\b(main|master)\b"), ("force push", r"--force|\s-f\b|\+\w"),
                     ("新しいブランチを上げる(-u)", r"\s-u\b|--set-upstream")]}
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外") & v.ts.notna()].copy()
s = pd.read_parquet("data/derived/stop_split.parquet", columns=["tool_call_id", "stop_kind"])
v = v.merge(s, on="tool_call_id", how="left")
v["lab4"] = v.label_k3.where(v.label_k3 != "やめさせた",
                             v.stop_kind.map({"別の作業に移った": "別の作業に変えさせた"}).fillna("止めたまま"))
v["grp"] = v.act.map(group)


def cond(r):
    for name, pat in FEAT.get(r.act, []):
        if isinstance(r.command, str) and re.search(pat, r.command):
            return name
    return "—"


v["cond"] = [cond(r) for r in v.itertuples()]
v["ts"] = pd.to_datetime(v.ts, utc=True)
items = v.groupby(["user_id", "grp", "cond"]).agg(sessions=("session_id", "nunique"), n=("tool_call_id", "size"),
                                                   first=("ts", "min"), last=("ts", "max"),
                                                   how=("lab4", lambda x: x.value_counts().index[0])).reset_index()
items = items[items.sessions >= 2]
items.to_parquet("data/derived/humanmd_items.parquet", index=False)
nu = v.user_id.nunique()
print(f"止めたことのある人 {nu} 人のうち、項目(2 セッション以上で止めた (行為, 特徴))を持つ人 {items.user_id.nunique()} 人"
      f"({items.user_id.nunique() / nu:.0%})、項目 {len(items)} 個")
print("1 人あたりの項目数:", items.groupby("user_id").size().describe().round(1).to_dict())
print("行為ごとの項目数:", items.grp.value_counts().head(10).to_dict())
print("止め方:", items.how.value_counts().to_dict())


def examples(u, g, c):
    t = v[(v.user_id == u) & (v.grp == g) & (v.cond == c)].reason_text.dropna().astype(str)
    t = [re.sub(r"\s+", " ", x).strip() for x in t if 8 <= len(x.strip()) <= 140 and not x.startswith("[")]
    return t[:2]


top = items.groupby("user_id").size().sort_values(ascending=False).head(8).index
lines = ["# Human.md の試作(ログから機械的に作った例)", "",
         "人ごとに、2 セッション以上で止めた (行為, 特徴) を項目にした。人は A, B, … と呼ぶ(id は出さない)。",
         "「人の止め方」は止めた後の内訳でいちばん多いもの。例は止めた理由の文(拒否に添えた文、無ければ直後の発話)。", "",
         f"- 止めたことのある人 {nu} 人のうち、項目を持つ人は {items.user_id.nunique()} 人、項目は {len(items)} 個", ""]
for name, u in zip(string.ascii_uppercase, top):
    it = items[items.user_id == u].sort_values("sessions", ascending=False)
    lines += [f"## {name} さん({len(it)} 項目)", "", "| 何を | どんなときに | 人の止め方 | 根拠 | 例 |", "|---|---|---|---|---|"]
    for r in it.head(8).itertuples():
        ex = " / ".join(f"「{x}」" for x in examples(u, r.grp, r.cond)) or "(理由の文なし)"
        lines.append(f"| {r.grp} | {r.cond} | {r.how} | {r.sessions} セッション({r.first:%m-%d}〜{r.last:%m-%d}) | {ex.replace('|', '/')} |")
    lines.append("")
open("docs/archive/humanmd/humanmd_examples.md", "w").write("\n".join(lines))
print("書き出し: docs/archive/humanmd/humanmd_examples.md")

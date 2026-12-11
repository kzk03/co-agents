"""2026-12-10: 人が止めたことは、そのときの定義ファイル(md)に書いてあったか。

なぜ
  これまで md については「持っているか」(普及率 73.7%)と「中身が固有か」(行の 80.5%)しか見ていない。
  研究の中心は「人が止める判断は前もって書けるか」なので、**止めの中身と md の中身を突き合わせる**必要がある。
  古い分析(LLM 判定・人手の確認なし)では「人が行為を止めた 23 件のうち、対応する規則が定義ファイルに
  あったのは 0 件」とされていたが、件数が少なく、探し方も書かれていない。ここをやり直す。

やり方(2 段。1 段目は機械、2 段目は LLM が読む)
  (1) 止めの取り出し: veto_labels(is_entireio を除く、label_k3 が付いているもの)1,873 件。
      そのセッションのリポジトリに、**セッションが始まるより前に足された md の行**が 10 行以上あるものに絞る
      → 1,366 件。「そのときの md」は def_additions の date < セッション開始。
      注: def_additions は「足された行」なので、後で消された行も入る(多めに見積もる向き)。
  (2) 候補の絞り込み: そのリポジトリの md の行を TF-IDF(文字 2〜4-gram)でベクトル化し、
      人が言ったこと(reason_text + 直後の発話の先頭 300 字)を問い合わせにして **上位 5 行**を取る。
      加えて、止めた行為の語(commit・push・merge・delete など)を含む md の行を最大 3 行足す
      (語が一致する規則を取りこぼさないため)。
  (3) 判定(LLM が読む): 止めた行為・人が言ったこと・候補の md の行を見て、次のどれかに分ける。
      A 既に書いてある  … その止めは、候補の md の行で説明がつく(規則が既にあったのに守られなかった/効かなかった)
      B 書いてないが書ける … md には無いが、同じ形の規則として前もって書ける(対象・条件・誰が決めるかが言える)
      C 前もって書けない  … その場の中身の判断(このコードのこの書き方、この設計の是非など)
      D 判定できない    … 人の言葉が短すぎる・文脈が足りない
      判定は data/derived/audit_samples/stop_vs_md_2026-12-10.csv の judge 列に入れる(1 人の LLM の判定)。

出力
  data/derived/stop_vs_md_items.parquet            止め × 候補の md の行(全 1,366 件)
  data/derived/audit_samples/stop_vs_md_2026-12-10.csv  判定用に抜いた 80 件(seed 0、行為で層化)

再現手順
  docker compose run --rm -T app python analyses/mdmatch/stop_vs_md.py(約 3 分)
"""
import os
import re

import duckdb
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

OUT = os.environ.get("MDM_OUT", "data/derived")
os.makedirs(f"{OUT}/audit_samples", exist_ok=True)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

ACT_WORDS = {
    "git_commit": ["commit"], "git_push": ["push"], "gh_pr_create": ["pull request", "pr "],
    "gh_pr_merge": ["merge"], "git_merge": ["merge"], "delete": ["delete", "rm ", "remove"],
    "pkg_install": ["install", "dependency", "dependencies"], "deploy": ["deploy"],
    "publish": ["publish", "release"], "file_edit": ["edit", "write", "file"],
    "test_build": ["test", "build"], "run": ["run", "command"], "network": ["curl", "fetch", "network"],
}
WS = re.compile(r"\s+")
MARK = re.compile(r"^\s*(?:#{1,6}\s+|[-*+]\s+|\d+[.)]\s+|>\s+)")


def norm(t):
    if not isinstance(t, str):
        return None
    s = MARK.sub("", t.strip()).strip()
    s = WS.sub(" ", s)
    return s if len(s) >= 15 else None


print("== 止めを取る ==", flush=True)
v = con.sql("""select session_id, tool_call_id, action, action_c, label_k3, reason_text,
                      next_prompt, command, file_path
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null and label_k3 <> '除外'""").df()
ses = con.sql("""select session_id, any_value(repo_id) repo_id, min(timestamp) t0
                 from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1""").df()
v = v.merge(ses, on="session_id", how="left")
add = con.sql("""select repo_id, file, text, date from 'data/derived/def_additions.parquet'""").df()
add["date"] = pd.to_datetime(add.date, utc=True, errors="coerce")
add["line"] = add.text.map(norm)
add = add[add.line.notna()]
print(f"  止め {len(v):,}・md の行 {len(add):,}", flush=True)

print("== そのときの md と、候補の行を作る ==", flush=True)
rows = []
for rid, g in v.groupby("repo_id"):
    a0 = add[add.repo_id == rid].drop_duplicates("line")
    if len(a0) < 10:
        continue
    # ベクトル化はリポジトリごとに 1 回だけ(止めごとに作り直すと 1,366 回 fit することになり遅い)
    try:
        tv = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), min_df=1)
        M0 = tv.fit_transform(list(a0.line))
    except ValueError:
        continue
    low = a0.line.str.lower()
    for _, r in g.iterrows():
        keep = (a0.date < r.t0).to_numpy()
        if int(keep.sum()) < 10:
            continue
        q = " ".join(str(x) for x in [r.reason_text, str(r.next_prompt)[:300]] if isinstance(x, str))
        cand = []
        if q.strip():
            sim = (M0 @ tv.transform([q]).T).toarray().ravel()
            sim = np.where(keep, sim, -1.0)   # セッションより後に足された行は候補にしない
            for i in np.argsort(-sim)[:5]:
                if sim[i] > 0:
                    cand.append((a0.line.iloc[i], a0.file.iloc[i], float(sim[i])))
        kw = ACT_WORDS.get(r.action, [])
        if kw:
            m = a0[keep & low.str.contains("|".join(re.escape(k) for k in kw), regex=True).to_numpy()]
            have = {c[0] for c in cand}
            for _, x in m.head(3).iterrows():
                if x.line not in have:
                    cand.append((x.line, x.file, -1.0))
        rows.append(dict(session_id=r.session_id, tool_call_id=r.tool_call_id, repo_id=rid,
                         action=r.action, label=r.label_k3,
                         人の言葉=(r.reason_text or "")[:400],
                         次の発話=str(r.next_prompt or "")[:400],
                         コマンド=str(r.command or "")[:200],
                         md行数=int(keep.sum()), 候補数=len(cand),
                         候補=" ||| ".join(f"[{f}] {t}"[:300] for t, f, _ in cand)))
d = pd.DataFrame(rows)
d.to_parquet(f"{OUT}/stop_vs_md_items.parquet", index=False)
print(f"  対象 {len(d):,} 件・{d.repo_id.nunique()} リポジトリ(md 10 行以上)", flush=True)
print(d.action.value_counts().head(8).to_string(), flush=True)

print("== 判定用に 80 件抜く(seed 0、行為で層化)==", flush=True)
HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "delete", "pkg_install", "deploy", "publish")
d["重い"] = d.action.isin(HEAVY)
ds = d.sort_values("tool_call_id")
smp = pd.concat([g.sample(min(40, len(g)), random_state=0) for _, g in ds.groupby("重い")],
                ignore_index=True)
smp["judge"] = ""
smp["judge_理由"] = ""
smp.to_csv(f"{OUT}/audit_samples/stop_vs_md_2026-12-10.csv", index=False)
print(f"  {len(smp)} 件 → {OUT}/audit_samples/stop_vs_md_2026-12-10.csv"
      f"(重い {int(smp.重い.sum())}・軽い {int((~smp.重い).sum())})", flush=True)
print("== 終わり ==", flush=True)

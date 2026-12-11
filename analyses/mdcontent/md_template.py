"""2026-12-09-i: エージェント用の md は、配られたテンプレートの貼り付けか、そのプロジェクト固有に書かれたものか。

なぜ
  2026-12-09 に、エージェント用 md の普及率を測った(SWE-chat 707 リポジトリの 73.7% が持つ。star 0 でも 72%)。
  しかし「持っている」ことと「自分の判断を書き下している」ことは別。配布されているテンプレートを
  そのまま貼っただけなら、「人が判断を書いた跡」としては読めない。
  この研究の前提(人に残す判断は文章として書ける/書かれている)が成り立つかに直接効く。
  とくに、既に付けてある「人に確認させる規則」(human_rule)・「許可を求める言い回し」(gate)の行が、
  テンプレ由来なのか固有なのかで、意味がまるで変わる。

何をしたか(すべて「見つける型」の記述。統計的な差の検定はしない)
  (1) 行の作り方: data/derived/def_additions.parquet(md に足された行。398,110 行・521 リポジトリ)。
      同じリポジトリ・同じファイルで同じ行が何度も足されている分は 1 つに畳む((repo_id, file, 正規化した行) で重複を除く)。
      正規化: 前後の空白を落とし、連続する空白を 1 つにする。見出しの # と箇条書きの -/*/数字. の印、
      コードの ``` の行は落とす。15 文字未満、英数字(Unicode の文字・数字)を含まない行は捨てる。
      fork のリポジトリ(repositories.is_fork)は除く(上流の md をそのまま持っているため)。
  (2) よそでも見る行か: 正規化した行ごとに、それが出てくるリポジトリの数を数える。
      1 リポジトリだけ = そのプロジェクト固有、2 つ以上 = よそでも見る、5 つ以上 = 広く配られている。
  (3) リポジトリごとの「貼り付け率」: そのリポジトリの md の行のうち、よそでも見る行の割合。
  (4) 塊で見る: テンプレートは 1 行ずつではなく連続した塊で入る。ファイルの中で行を元の順に並べ、
      「よそでも見る行」が 5 行以上続く部分を「貼り付けの塊」とし、その塊に入る行の割合も出す。
  (5) **人に確認させる規則はどちらか**: human_rule・gate の立っている行について、(2) の分け方で割合を出す。
      あわせて、よく使い回されている human_rule の行(出てくるリポジトリ数の多い順)と、
      1 リポジトリだけに出る human_rule の行を、それぞれ 20 行ずつ読める形で書き出す。
  (5b) 印の確かめ: 1 リポジトリだけに出る human_rule の行を seed 0 で 30 件引いて読んだ(2026-12-09)。
      人に確認させる規則 6・規則だが委任型 2・曖昧(断片)3・規則でない 19(記述 15・進捗メモ 3・コマンドの例に
      --confirm が入ったもの 1)。つまり **固有の行では human_rule の精度は 2 割ほど**で、
      「人に確認させる規則の 92.6% が固有」という値はそのままでは読めない。
      一方、よく使い回される側(出てくるリポジトリ数の多い 20 行)は本物の規則が並ぶ
      (「Do not add dependencies without explicit approval」「NEVER commit changes without running detect_changes()」など)。
      判定は data/derived/audit_samples/md_template_2026-12-09.csv の judge 列。
  (6) ファイルの種類別(CLAUDE.md・AGENTS.md・copilot-instructions.md など)と、star の区分別にも出す。

使ったデータ
  data/derived/def_additions.parquet(repo_id, file, text, human_rule, gate ほか)
  data/swe-chat/repositories.parquet(star は repo_github_metadata の stargazers_count、is_fork)

出力
  data/derived/md_template_lines.parquet   正規化した行 × 出てくるリポジトリ数
  data/derived/md_template_repo.csv        リポジトリごとの貼り付け率
  data/derived/md_template_summary.csv     まとめ(全体・ファイル種類別・star 別・human_rule/gate 別)
  data/derived/audit_samples/md_template_2026-12-09.csv  読むための例(よく出る規則 20・固有の規則 20)

再現手順
  docker compose run --rm -T app python analyses/mdcontent/md_template.py(約 2 分)
"""
import json
import os
import re

import duckdb
import numpy as np
import pandas as pd

OUT_DIR = os.environ.get("MDC_OUT", "data/derived")
os.makedirs(f"{OUT_DIR}/audit_samples", exist_ok=True)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

WS = re.compile(r"\s+")
MARK = re.compile(r"^\s*(?:#{1,6}\s+|[-*+]\s+|\d+[.)]\s+|>\s+)")
ALNUM = re.compile(r"[^\W_]", re.UNICODE)


def norm(t):
    """行をそろえる。見出し・箇条書きの印は落とす(同じ文が - 付き/無しで出るため)。"""
    if not isinstance(t, str):
        return None
    s = t.strip()
    if s.startswith("```"):
        return None
    s = MARK.sub("", s).strip()
    s = WS.sub(" ", s)
    if len(s) < 15 or not ALNUM.search(s):
        return None
    return s


def kind_of(path):
    p = str(path).lower()
    b = p.split("/")[-1]
    root = "/" not in p
    if b == "claude.md":
        return "CLAUDE.md" if root else "CLAUDE.md(根以外)"
    if b == "agents.md":
        return "AGENTS.md" if root else "AGENTS.md(根以外)"
    if b == "gemini.md":
        return "GEMINI.md"
    if b == "copilot-instructions.md":
        return "copilot-instructions.md"
    if b == ".cursorrules" or p.startswith(".cursor/rules"):
        return "Cursor"
    return "そのほか"


print("== 読む ==", flush=True)
d = con.sql("""select repo_id, file, text, human_rule, gate,
                      row_number() over () rn
               from 'data/derived/def_additions.parquet'""").df()
rp = con.sql("""select repo_id, is_fork, repo_github_metadata m from 'data/swe-chat/repositories.parquet'""").df()
rp["star"] = rp.m.map(lambda x: (json.loads(x) or {}).get("stargazers_count") if isinstance(x, str) else None)
forks = set(rp.loc[rp.is_fork.fillna(False), "repo_id"])
print(f"  行 {len(d):,}・リポジトリ {d.repo_id.nunique()}(fork {len(forks)} を除く)", flush=True)
d = d[~d.repo_id.isin(forks)].copy()
d["line"] = d.text.map(norm)
d = d[d.line.notna()].copy()
d["kind"] = d.file.map(kind_of)
print(f"  使える行 {len(d):,}(正規化で落ちたもの {len(d.text) if False else ''})", flush=True)
# 同じリポジトリ・同じファイルで同じ行が何度も足された分を畳む(順番は rn で保つ)
d = d.sort_values("rn").drop_duplicates(["repo_id", "file", "line"], keep="first")
print(f"  重複を畳んだ後 {len(d):,}・リポジトリ {d.repo_id.nunique()}", flush=True)

# ゆるい正規化: 小文字にし、強調の * と `、数字、記号を落とす。
# 「テンプレを少し書き換えた行」が固有に数えられてしまうのを見るため(2026-12-09 に例を読んで足した)。
LOOSE = re.compile(r"[^\w\s]|\d", re.UNICODE)
d["loose"] = d.line.str.lower().map(lambda x: WS.sub(" ", LOOSE.sub(" ", x)).strip())

print("== (2) よそでも見る行か ==", flush=True)
nrepo = d.groupby("line").repo_id.nunique().rename("n_repo")
d = d.join(nrepo, on="line")
d["共有"] = pd.cut(d.n_repo, [0, 1, 4, 10 ** 9], labels=["1 リポジトリだけ", "2-4", "5 以上"])
nrepo_l = d.groupby("loose").repo_id.nunique().rename("n_repo_loose")
d = d.join(nrepo_l, on="loose")
lines = nrepo.reset_index()
lines.to_parquet(f"{OUT_DIR}/md_template_lines.parquet", index=False)
tot = len(d)
sh = d.共有.value_counts(normalize=True).reindex(["1 リポジトリだけ", "2-4", "5 以上"]) * 100
print(f"  行 {tot:,}: 1 リポジトリだけ {sh.iloc[0]:.1f}%・2-4 {sh.iloc[1]:.1f}%・5 以上 {sh.iloc[2]:.1f}%", flush=True)
print(f"  ゆるい正規化でも 1 リポジトリだけ: {(d.n_repo_loose == 1).mean() * 100:.1f}%", flush=True)

print("== (4) 塊で見る ==", flush=True)
d = d.sort_values(["repo_id", "file", "rn"])
d["よそ"] = (d.n_repo >= 2).astype(int)
# 同じ (repo, file) の中で「よそでも見る行」が続く塊に番号を振り、長さ 5 以上を貼り付けの塊とする
g = d.groupby(["repo_id", "file"])["よそ"]
blk = (d.よそ != g.shift(fill_value=0)).cumsum()
d["blk"] = blk
ln = d.groupby(["repo_id", "file", "blk"]).よそ.transform("size")
d["貼り付けの塊"] = ((d.よそ == 1) & (ln >= 5)).astype(int)
print(f"  貼り付けの塊に入る行 {d.貼り付けの塊.mean() * 100:.1f}%", flush=True)

print("== (3)(6) リポジトリごと・種類別・star 別 ==", flush=True)
rep = d.groupby("repo_id").agg(行=("line", "size"), よそ率=("よそ", "mean"), 塊率=("貼り付けの塊", "mean")).reset_index()
rep = rep.merge(rp[["repo_id", "star"]], on="repo_id", how="left")
rep["sb"] = pd.cut(rep.star, [-1, 0, 9, 99, 999, 10 ** 9], labels=["0", "1-9", "10-99", "100-999", "1000+"])
rep.to_csv(f"{OUT_DIR}/md_template_repo.csv", index=False)
print(f"  リポジトリ {len(rep)}・よそでも見る行の割合の中央値 {rep.よそ率.median() * 100:.1f}%", flush=True)

rows = []


def add(名前, g_):
    if len(g_) == 0:
        return
    rows.append(dict(区分=名前, 行=len(g_),
                     リポジトリ=int(g_.repo_id.nunique()),
                     固有=round((g_.n_repo == 1).mean() * 100, 1),
                     よそ2_4=round(((g_.n_repo >= 2) & (g_.n_repo <= 4)).mean() * 100, 1),
                     よそ5以上=round((g_.n_repo >= 5).mean() * 100, 1),
                     固有_ゆるい=round((g_.n_repo_loose == 1).mean() * 100, 1),
                     貼り付けの塊=round(g_.貼り付けの塊.mean() * 100, 1)))
    print(f"  {名前}: 行 {len(g_):,} 固有 {rows[-1]['固有']}%(ゆるい {rows[-1]['固有_ゆるい']}%) / "
          f"5 以上 {rows[-1]['よそ5以上']}% / 塊 {rows[-1]['貼り付けの塊']}%", flush=True)


add("全体", d)
for k, g_ in d.groupby("kind"):
    if len(g_) >= 500:
        add(f"種類: {k}", g_)
ds = d.merge(rep[["repo_id", "sb"]], on="repo_id", how="left")
for k, g_ in ds.groupby("sb", observed=True):
    add(f"star: {k}", g_)
print("== (5) 人に確認させる規則 ==", flush=True)
add("人に確認させる規則(human_rule)", d[d.human_rule.fillna(False)])
add("許可を求める言い回し(gate)", d[d.gate.fillna(False)])
pd.DataFrame(rows).to_csv(f"{OUT_DIR}/md_template_summary.csv", index=False)

# 読むための例。固有の側は「頭文字の順」で偏るので、行で並べてから seed 0 で無作為に引く
# (2026-12-09 に ABC 順で引いていて `**A…` ばかりになったのを直した)。
hr = d[d.human_rule.fillna(False)].drop_duplicates("line")
top = hr.nlargest(20, "n_repo")[["line", "n_repo", "kind", "repo_id"]].assign(群="よく使い回される")
uniq = (hr[hr.n_repo == 1].sort_values("line")
        .sample(min(30, int((hr.n_repo == 1).sum())), random_state=0)[["line", "n_repo", "kind", "repo_id"]]
        .assign(群="1 リポジトリだけ(無作為 30)"))
smp = pd.concat([top, uniq], ignore_index=True)
smp["judge"] = ""
smp.to_csv(f"{OUT_DIR}/audit_samples/md_template_2026-12-09.csv", index=False)
print(f"  読むための例 {len(smp)} 行 → {OUT_DIR}/audit_samples/md_template_2026-12-09.csv", flush=True)
print("== 終わり ==", flush=True)

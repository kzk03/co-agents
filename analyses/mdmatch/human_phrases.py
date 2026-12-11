"""2026-12-10: 定義ファイル(md)の中で「人が決める」と書いてある表現を集めてカタログにする。

なぜ
  止めの中身と md を 1 件ずつ突き合わせる(stop_vs_md.py)のは、LLM に全件を読ませる必要があり費用がかかる。
  そこで向きを変えて、**md の側から「人に判断を残す」書き方を集める**。
  これは「Human.md に何を、どう書くか」(RQ1)そのもので、一致を取らなくても答えになる。
  既にある human_rule の印は、固有の行では精度 2 割だった(主張 61)ので、ここでは印を作り直す。

やったこと
  (1) 行: def_additions.parquet の md に足された行。fork を除き、正規化して (repo_id, file, 行) で重複を畳む。
  (2) 「人が決める」言い回しの候補を、意味の型ごとに分けて取る(日本語・英語)。
      A 許可を求める    … without (explicit) approval / permission、要承認、許可を得て
      B 頼まれたときだけ … unless asked / only when the user asks、言われたときだけ
      C 人がやる        … user-only / human must / 人がやる、自分で〜する
      D 先に聞く        … ask (me|the user) (first|before)、確認してから
      E 禁止(人の領分) … never|do not 〜 without 〜、勝手に〜しない
      それぞれ、その行が**どの行為について言っているか**(commit・push・merge・deploy・削除・依存・その他)も付ける。
  (3) 同じ言い回しの重複をまとめ、出てくるリポジトリ数の多い順に並べる。
      ここまでは機械。**どれが本物の「人に残す判断」かは、人(または LLM)が読んで決める**(judge 列)。

出力
  data/derived/human_phrases.parquet        候補の行(型・行為・リポジトリ数つき)
  data/derived/human_phrases_summary.csv    型 × 行為 の件数
  data/derived/audit_samples/human_phrases_2026-12-10.csv  読むための抜き出し(型ごとに多い順 + 無作為)

再現手順
  docker compose run --rm -T app python analyses/mdmatch/human_phrases.py(約 1 分)
"""
import os
import re

import duckdb
import pandas as pd

OUT = os.environ.get("MDM_OUT", "data/derived")
os.makedirs(f"{OUT}/audit_samples", exist_ok=True)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

WS = re.compile(r"\s+")
MARK = re.compile(r"^\s*(?:#{1,6}\s+|[-*+]\s+|\d+[.)]\s+|>\s+)")

# 「人が決める」言い回しの型。順に当て、最初に当たった型にする
PAT = [
    ("A 許可を求める", re.compile(
        r"(?i)without\s+(?:explicit\s+|prior\s+|written\s+)?(?:approval|permission|consent|sign[- ]?off|authoriz)"
        r"|requires?\s+(?:explicit\s+|prior\s+)?(?:approval|permission|sign[- ]?off|authoriz)"
        r"|(?:get|obtain|seek)\s+(?:explicit\s+|prior\s+)?(?:approval|permission|consent)"
        r"|承認|許可を(?:得|取)|要承認")),
    ("B 頼まれたときだけ", re.compile(
        r"(?i)unless\s+(?:explicitly\s+)?(?:asked|told|requested|instructed|the\s+user|directed)"
        r"|only\s+(?:when|if)\s+(?:the\s+)?(?:user|owner|human|maintainer|operator)\b"
        r"|only\s+(?:when|if)\s+(?:explicitly\s+)?(?:asked|told|requested|instructed)"
        r"|when\s+(?:the\s+)?(?:user|owner)\s+asks"
        r"|言われたときだけ|頼まれ(?:たとき|ない限り)|指示された(?:とき|場合)だけ")),
    ("C 人がやる", re.compile(
        r"(?i)\b(?:user|human|owner|maintainer|operator)[- ]only\b"
        r"|\b(?:the\s+)?(?:user|human|owner|maintainer)\s+(?:must|should|will|does|handles?|performs?)\b"
        r"|(?:is|are)\s+(?:a\s+)?(?:user|human|owner)[- ](?:only\s+)?(?:action|task|decision|responsibility)"
        r"|人が(?:やる|行う|決め|判断)|ユーザーが(?:やる|行う|決め|判断)|自分で(?:やる|行う)")),
    ("D 先に聞く", re.compile(
        r"(?i)\bask\s+(?:me|the\s+user|the\s+owner|first|before|)\b"
        r"|\bconfirm\s+with\s+(?:me|the\s+user|the\s+owner)\b"
        r"|\bcheck\s+with\s+(?:me|the\s+user|the\s+owner)\b"
        r"|聞いてから|確認(?:して|を取って)から|相談して")),
    ("E 禁止(人の領分)", re.compile(
        r"(?i)(?:never|do\s+not|don'?t|must\s+not)\s+(?:\w+\s+){0,4}?without\b"
        r"|(?:never|do\s+not|don'?t|must\s+not)\s+(?:\w+\s+){0,4}?unless\b"
        r"|勝手に|無断で|独断で")),
]
ACT = [
    ("commit", re.compile(r"(?i)\bcommit")),
    ("push", re.compile(r"(?i)\bpush|force[- ]push")),
    ("merge", re.compile(r"(?i)\bmerge|\bpull request|\bPR\b")),
    ("deploy・公開", re.compile(r"(?i)\bdeploy|\brelease\b|\bpublish|\bship\b")),
    ("削除", re.compile(r"(?i)\bdelete|\bremove\b|\brm\s|\bdrop\b|削除")),
    ("依存の追加", re.compile(r"(?i)\bdependenc|\binstall\b|\bpackage\b|\bnpm i\b|\bpip install")),
    ("DB・移行", re.compile(r"(?i)\bmigration|\bschema\b|\bdatabase\b|\bDB\b")),
    ("ファイル・コード", re.compile(r"(?i)\bedit\b|\bfile\b|\brewrite\b|\brefactor")),
]


def norm(t):
    if not isinstance(t, str):
        return None
    s = MARK.sub("", t.strip()).strip()
    s = WS.sub(" ", s)
    return s if 15 <= len(s) <= 400 else None


print("== 読む ==", flush=True)
d = con.sql("""select repo_id, file, text from 'data/derived/def_additions.parquet'""").df()
rp = con.sql("select repo_id, is_fork from 'data/swe-chat/repositories.parquet'").df()
forks = set(rp.loc[rp.is_fork.fillna(False), "repo_id"])
d = d[~d.repo_id.isin(forks)].copy()
d["line"] = d.text.map(norm)
d = d[d.line.notna()].drop_duplicates(["repo_id", "file", "line"])
print(f"  行 {len(d):,}・リポジトリ {d.repo_id.nunique()}", flush=True)

print("== 「人が決める」言い回しを取る ==", flush=True)


def kind_of(s):
    for name, rx in PAT:
        if rx.search(s):
            return name
    return None


def act_of(s):
    hit = [n for n, rx in ACT if rx.search(s)]
    return "・".join(hit[:2]) if hit else "(行為を言っていない)"


d["型"] = d.line.map(kind_of)
h = d[d.型.notna()].copy()
h["行為"] = h.line.map(act_of)
print(f"  当たった行 {len(h):,}(全体の {len(h) / len(d) * 100:.2f}%)・{h.repo_id.nunique()} リポジトリ", flush=True)

# 同じ言い回しをまとめる
g = (h.groupby("line")
     .agg(リポジトリ数=("repo_id", "nunique"), 型=("型", "first"), 行為=("行為", "first"),
          ファイル=("file", "first"))
     .reset_index().sort_values(["リポジトリ数", "line"], ascending=[False, True]))
g.to_parquet(f"{OUT}/human_phrases.parquet", index=False)
print(f"  異なる言い回し {len(g):,}", flush=True)

s = (h.groupby(["型", "行為"]).agg(行=("line", "size"), リポジトリ=("repo_id", "nunique"))
     .reset_index().sort_values("行", ascending=False))
s.to_csv(f"{OUT}/human_phrases_summary.csv", index=False)
print(h.groupby("型").agg(行=("line", "size"), リポジトリ=("repo_id", "nunique")).to_string(), flush=True)
print(flush=True)
print(h.groupby("行為").agg(行=("line", "size"), リポジトリ=("repo_id", "nunique"))
      .sort_values("行", ascending=False).to_string(), flush=True)

print("== 読むための抜き出し ==", flush=True)
smp = []
for k, gg in g.groupby("型"):
    smp.append(gg.head(12).assign(抜き方="よく出る"))
    rest = gg.iloc[12:]
    if len(rest):
        smp.append(rest.sample(min(12, len(rest)), random_state=0).assign(抜き方="無作為"))
smp = pd.concat(smp, ignore_index=True)
smp["judge"] = ""
smp.to_csv(f"{OUT}/audit_samples/human_phrases_2026-12-10.csv", index=False)
print(f"  {len(smp)} 行 → {OUT}/audit_samples/human_phrases_2026-12-10.csv", flush=True)
print("== 終わり ==", flush=True)

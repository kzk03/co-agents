"""T1-6 中断の精度を上げる規則: エージェントが作業の語から作ったブランチ名・パスへの当たりを落とす(2026-12-15、トラック 1)。

背景: 中断の外れ 26 要素のうち 11 は、人の言葉の作業の語が、エージェントが作ったブランチ名・パスの一部に当たったもの(主張 236)。
何をしたか: 突き合わせ(an_of)の出力から、次の規則で要素を落とす。
  R1 ブランチらしい名前(feat/・fix/・chore/ などで始まる、または a-b-c 形で 3 語以上)の T: 要素で、言葉に名前全体が出ない(部分だけの当たり)もの
  R2 R1 + 「..」を含む参照範囲(origin/master..master)・origin/ で始まる T: で名前全体が出ないもの
  R3 R2 + 新の側の T: で「/」を含むパスのうち、言葉に最後の部分(ファイル名)が丸ごと出ないもの
  規則は確かめ用 340 対の中断 160 対(T1-5 で外れの型を読んだもの = 開発用)で選んで凍結し、T1-2 の新しい標本 115 対(参照は前に書いたもの)で確かめる。
  却下でも精度・再現率が落ちないかを見る(確かめ用の却下 180 対と新しい標本の却下 55 対)。
データ: heldout.table()、storyB_t1_holdout.parquet、storyB_t1_combo/ref.py
出力: data/derived/storyB_t1_branchrule.tsv
再現: docker compose run --rm -T app python analyses/storyB_t1_branchrule/branch_rule.py
"""
import contextlib, io, re, sys
import pandas as pd
sys.path.insert(0, "analyses/triples_spec"); sys.path.insert(0, "analyses/storyB_t1_combo"); sys.path.insert(0, "analyses/triples")
with contextlib.redirect_stdout(io.StringIO()):
    from heldout import an_of, frames, table  # noqa: E402
from rivals_lib import boot  # noqa: E402
from ref import REF  # noqa: E402

BR = re.compile(r"^(feat|feature|fix|bugfix|hotfix|chore|docs|refactor|test|ci|release|build|perf|style|wip)[/-]", re.I)


def whole_in(v, txt):
    raw = v[2:].split()[-1] if v[2:].split() else ""
    last = raw.rstrip("/").split("/")[-1].lower()
    return bool(last) and re.search(r"(?<![\w.-])" + re.escape(last) + r"(?![\w-])", txt.lower()) is not None


def branchy(v):
    raw = v[2:]
    return v.startswith("T:") and (BR.match(raw) is not None or len(re.split(r"-", raw.split("/")[-1])) >= 3)


def rule(level, an, txt, R):
    out = set()
    for v in an:
        if not v.startswith("T:") or whole_in(v, txt):
            out.add(v); continue
        raw = v[2:]
        drop = branchy(v)
        if level >= 2 and (".." in raw or raw.startswith("origin/")):
            drop = True
        if level >= 3 and v not in R and "/" in raw:
            drop = True
        if not drop:
            out.add(v)
    return out


t, _, _ = table()
d = pd.read_parquet("data/derived/storyB_t1_holdout.parquet")
_, s, x = frames()
src = {"却下": s, "中断": x}
rows = []
for r in d.itertuples():
    o = src[r.kind].loc[r.src_index]
    rows.append(dict(kind=r.kind, user_id=r.user_id, norm_reason=r.norm_reason, R=sorted(o.R), df=set(r.df),
                     an=an_of(r.norm_reason, set(o.R), set(o.A)) & set(r.df), ref={r.df[k - 1] for k in REF.get((r.kind, r.pos), [])}))
h = pd.DataFrame(rows)
res = []
for nm, D in (("開発: 確かめ用の中断 160", t[t.kind == "中断"]), ("確かめ用の却下 180", t[t.kind == "却下"]),
              ("新しい標本 中断 60", h[h.kind == "中断"]), ("新しい標本 却下 55", h[h.kind == "却下"]), ("新しい標本 全体 115", h)):
    D = D.reset_index(drop=True)
    outs = {"an": [set(a) for a in D.an]}
    for lv in (1, 2, 3):
        outs[f"R{lv}"] = [rule(lv, set(a), str(tx), set(R)) for a, tx, R in zip(D.an, D.norm_reason, D.R)]
    B = boot(D, outs); B.insert(0, "群", nm); res.append(B)
out = pd.concat(res)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 20)
print(out[["群", "方法", "出力", "prec", "rec", "fa", "an−prec", "an−rec"]].to_string(index=False))
out.to_csv("data/derived/storyB_t1_branchrule.tsv", sep="\t", index=False)

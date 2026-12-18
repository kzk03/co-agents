"""feedback に書かれた「使うな」のコマンド片は、書かれた後に出にくくなるか(同じ単位の中の偽の印と比べる、2026-12-14 深夜、B)。

なぜ
  主張 211 で、feedback が書かれた後の止め率の低下は時期の変化と区別できなかった。止め率は全体の率で、書かれた中身と結びついていない。
  書かれた feedback の文から「避ける」コマンド片を取り出し、その片がエージェントの Bash に出る率を書く前と後で比べる。
  偽の対照は、ほかの人の feedback から取った片を同じ単位のコマンドに当てたもの(同じ単位・同じ時期なので時期の変化がそろう)。

定義
  feedback: md_writes の kind = メモリ で type: feedback・name: feedback・feedback_ を含む書き込み。
  避ける片: feedback の文を行・文に切り、否定の語(never・don't・do not・not・avoid・instead of・rather than・stop・禁止・しない・使わ)の
        最後の出現より後にある最初の `...`(4〜60 字)。小文字。
  単位: その書き込みのセッションの user_id × repo_id(entireio を除く)。前 = 書いたセッションより前に始まったセッション、後 = より後。
  率: 単位のエージェントの Bash のうち、片(どれか)を文字列として含む呼び出しの割合。
  対象: 前の率 > 0(前に一度でも出ている。出ていない片は減りようがない)、前・後それぞれ Bash 20 以上。
  偽: 別の人の feedback の片の組を同じ単位に当てる。同じく前の率 > 0 のものを引く(50 回まで引き直す)。1 単位あたり 20 組の平均。
  効き = (後 − 前)の本物 − 偽。人を単位の bootstrap 2,000 回・seed 0。MDE も出す。
出力
  data/derived/audit_samples/feedback_marker_event.tsv(対象になった feedback と片)
再現手順
  docker compose run --rm -T app python analyses/triples_edit/feedback_marker_event.py
"""
import re

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
NEG = re.compile(r"(?i)\b(never|don'?t|do not|not|avoid|instead of|rather than|stop)\b|禁止|しない|使わ")
w = pd.read_parquet(f"{OUT}/md_writes.parquet")
fb = w[(w.kind == "メモリ") & w.text.fillna("").str.contains(r"type: feedback|name: feedback|feedback_", regex=True)]


def avoid_spans(t):
    out = set()
    for L in re.split(r"\n|(?<=\.)\s", t or ""):
        ms = list(NEG.finditer(L))
        if not ms:
            continue
        rest = L[ms[-1].end():]
        m = re.search(r"`([^`\n]{4,60})`", rest)
        if m:
            out.add(m.group(1).strip().lower())
    return out


fb = fb.assign(spans=fb.text.map(avoid_spans))
fb = fb[fb.spans.map(len) > 0]
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
st = con.sql("""select session_id, any_value(user_id) user_id, any_value(repo_id) repo_id, min(timestamp) start
                from 'data/derived/tool_calls_cond.parquet' where timestamp is not null and not coalesce(is_entireio,false) group by session_id""").df()
fb = fb.merge(st, on="session_id", how="inner")
ev = fb.groupby(["user_id", "repo_id"]).agg(session_id=("session_id", "first"), start=("start", "min"),
                                             spans=("spans", lambda S: set().union(*S))).reset_index()
print(f"避ける片のある feedback {len(fb)}・単位 {len(ev)}・片の数 中央 {ev.spans.map(len).median():.0f}")
units = set(zip(ev.user_id, ev.repo_id))
b = con.sql("""select session_id, user_id, repo_id, command from 'data/derived/tool_calls_cond.parquet'
               where tool_name='Bash' and command is not null and timestamp is not null and not coalesce(is_entireio,false)""").df()
b = b[pd.Series(list(zip(b.user_id, b.repo_id)), index=b.index).isin(units)]
b = b.merge(st[["session_id", "start"]], on="session_id", how="left")
b["cmd"] = b.command.str.lower()
B = {k: g for k, g in b.groupby(["user_id", "repo_id"])}
rng = np.random.default_rng(0)
allsets = [(r.user_id, r.spans) for r in ev.itertuples()]


def rates(g, t0, sid, spans):
    pre, post = g[(g.start < t0) & (g.session_id != sid)], g[(g.start > t0) & (g.session_id != sid)]
    if len(pre) < 20 or len(post) < 20:
        return None
    f = lambda x: x.cmd.map(lambda c: any(s in c for s in spans)).mean()  # noqa: E731
    return f(pre), f(post)


rows = []
for r in ev.itertuples():
    g = B.get((r.user_id, r.repo_id))
    if g is None:
        continue
    x = rates(g, r.start, r.session_id, r.spans)
    if x is None or x[0] == 0:
        continue
    fake = []
    for _ in range(20):
        for _t in range(50):
            u2, sp2 = allsets[rng.integers(len(allsets))]
            if u2 == r.user_id:
                continue
            y = rates(g, r.start, r.session_id, sp2)
            if y is not None and y[0] > 0:
                fake.append(y[1] - y[0])
                break
    if not fake:
        continue
    rows.append({"user_id": r.user_id, "repo_id": r.repo_id, "pre": x[0], "post": x[1], "real": x[1] - x[0], "fake": np.mean(fake),
                 "n_fake": len(fake), "spans": " | ".join(sorted(r.spans))[:300]})
d = pd.DataFrame(rows)
d["eff"] = d.real - d.fake
print(f"対象の単位 {len(d)}(人 {d.user_id.nunique()})")
print(f"  本物の片: 前 {d.pre.mean()*100:.2f}% → 後 {d.post.mean()*100:.2f}%(後 − 前 {d.real.mean()*100:+.2f}pt)")
print(f"  偽の片(同じ単位、前に出ているもの): 後 − 前 {d.fake.mean()*100:+.2f}pt")
us = d.user_id.unique()
U = {u: d[d.user_id == u] for u in us}
bs = [pd.concat([U[u] for u in rng.choice(us, len(us))]).eff.mean() for _ in range(2000)]
print(f"  効き(本物 − 偽): {d.eff.mean()*100:+.2f}pt [{np.percentile(bs, 2.5)*100:+.2f}, {np.percentile(bs, 97.5)*100:+.2f}]・MDE {2.8*np.std(bs)*100:.2f}pt")
print(f"  本物の片が後で 0 になった単位 {(d.post == 0).sum()}/{len(d)}")
d.to_csv(f"{OUT}/audit_samples/feedback_marker_event.tsv", sep="\t", index=False)

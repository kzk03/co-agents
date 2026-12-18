"""OOO1: 人ごとの事例集。Human.md として何が取り出せたかを、根拠つきで具体的に見せる(傾向ではなく、一人ひとりの項目)。
何をするか:
  人ごとに、次の 4 種類の根拠を集め、根拠の種類が多い人から並べる。人の ID は出さず P1, P2, … と呼ぶ。
  (1) 自分でやる作業: commit・push が起きたセッションのうち、人が自分でやった割合(lib/self_commit.py、analyses/humanmd/self_push.py と同じ判定)。
      push は main・master のセッションとそれ以外で分けた割合も出す(「どんなときに」の手がかり)。
  (2) 繰り返した止めの言葉: Human.md 第 5 版(humanmd_v5_items.parquet)で Human.md・CLAUDE.md に回った項目と、その例の文。
  (3) 書いた割り振りの規則: その人のセッションでエージェントが CLAUDE.md・AGENTS.md・メモリに書き足した行(md_writes.parquet)のうち、
      重い行為を人に残す厳しめの判定(analyses/humanmd/md_sources_compare.py の STRICT、例を読むと 9 割前後正しい)に当たる行。
  (4) 計画の拒否の言葉: 計画の承認(plan_approval)を拒否したときの理由の文のうち、(3) と同じ判定か、決定権の言い回し(自分で・待って・まだ・公開しないで など)に当たるもの。
使ったデータ: data/derived/tool_calls_cond.parquet(is_entireio を除く)、data/swe-chat/checkpoints.parquet・commits.parquet(self_push.py 経由)、
  data/derived/humanmd_v5_items.parquet、data/derived/md_writes.parquet。
出力: data/derived/case_studies.csv(人ごとの根拠の数と要約)、docs/archive/humanmd/humanmd_cases.md(上位の人の事例)。
再現: pipeline → analyses/humanmd/draft_v5.py → analyses/humanmd/md_writes.py の後に
  docker compose run --rm -T app python analyses/humanmd/case_studies.py
  乱数は使わない(並べ方は根拠の種類の数 → 根拠の量の順)。
"""
import contextlib
import io
import re
import runpy
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from self_commit import sessions  # noqa: E402

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    sp = runpy.run_path("analyses/humanmd/self_push.py", run_name="sp")
    msc = runpy.run_path("analyses/humanmd/md_sources_compare.py", run_name="msc")
STRICT = msc["STRICT"]
DEC = re.compile(r"(?i)\b(myself|i'?ll (do|commit|push|merge|deploy|publish|handle)|manually|not yet|don'?t (publish|push|merge|deploy|commit)|wait for me|i need to review)\b"
                 r"|自分で|まだ(しない|やらない|公開)|待って|公開しないで|レビューしてから")
con = duckdb.connect()
meta = con.sql("""select session_id, any_value(user_id) user_id, any_value(session_branch) b from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio group by 1""").df().set_index("session_id")

# (1) 自分でやる作業
sc = sessions(con)
cu = sc.groupby("user_id").agg(c_n=("self", "size"), c_self=("self", "mean"))
ps = sp["s"].copy()
ps["main"] = ps.session_id.map(meta.b).fillna("").str.lower().isin(["main", "master"])
pu = ps.groupby("user_id").agg(p_n=("self", "size"), p_self=("self", "mean"))
pm = ps.groupby(["user_id", "main"]).self.agg(["size", "mean"]).unstack()
# (2) 止めの言葉の項目
v5 = pd.read_parquet("data/derived/humanmd_v5_items.parquet")
v5 = v5[v5.行き先.isin(["Human.md", "CLAUDE.md"])]
# (3) 書いた割り振りの規則
mw = pd.read_parquet("data/derived/md_writes.parquet")
mw["user_id"] = mw.session_id.map(meta.user_id)
rows = []
for uid, g in mw.dropna(subset=["user_id"]).groupby("user_id"):
    for t in g.text:
        for ln in str(t).splitlines():
            if STRICT.search(ln):
                rows.append((uid, " ".join(ln.split())[:160]))
wr = pd.DataFrame(rows, columns=["user_id", "line"]).drop_duplicates()
# (4) 計画の拒否の言葉
pl = con.sql("""select user_id, feedback from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio and action = 'plan_approval' and outcome = 'rejected' and feedback is not null""").df()
pl = pl[pl.feedback.map(lambda s: bool(STRICT.search(str(s)) or DEC.search(str(s))))]
pl["line"] = pl.feedback.map(lambda s: " ".join(str(s).split())[:160])

users = set(cu.index) | set(pu.index) | set(v5.user_id) | set(wr.user_id) | set(pl.user_id)
summ = []
for u in users:
    ev = []
    c_ok = u in cu.index and cu.c_n[u] >= 5 and cu.c_self[u] >= 0.8
    p_ok = u in pu.index and pu.p_n[u] >= 5 and pu.p_self[u] >= 0.8
    if c_ok or p_ok:
        ev.append("自分でやる")
    if (v5.user_id == u).any():
        ev.append("止めの言葉")
    if (wr.user_id == u).any():
        ev.append("書いた規則")
    if (pl.user_id == u).any():
        ev.append("計画の拒否")
    if ev:
        summ.append(dict(user_id=u, 根拠の種類=len(ev), 根拠="・".join(ev), commit_n=cu.c_n.get(u, 0), commit_self=cu.c_self.get(u, float("nan")) * 100,
                         push_n=pu.p_n.get(u, 0), push_self=pu.p_self.get(u, float("nan")) * 100,
                         止めの項目=int((v5.user_id == u).sum()), 書いた規則=int((wr.user_id == u).sum()), 計画の拒否=int((pl.user_id == u).sum())))
S = pd.DataFrame(summ).sort_values(["根拠の種類", "止めの項目", "書いた規則", "push_n", "user_id"], ascending=[False, False, False, False, True], kind="mergesort").reset_index(drop=True)  # 2026-12-08: 同点を user_id で決めて仮名の並びを固定
S["名前"] = [f"P{i + 1}" for i in range(len(S))]
S.drop(columns=["user_id"]).to_csv("data/derived/case_studies.csv", index=False)
print("根拠の種類の数ごとの人数:", S.根拠の種類.value_counts().sort_index().to_dict())
print("根拠の組み合わせ(上位):", S.根拠.value_counts().head(8).to_dict())

L = ["# Human.md の事例集(ログから機械的に取り出したもの)", "",
     "人ごとに、(1) 自分でやる作業、(2) 繰り返した止めの言葉、(3) エージェントが書いた割り振りの規則、(4) 計画の拒否の言葉、を根拠として並べた。",
     "根拠の種類が多い人から。人の ID は伏せて P1, P2, … と呼ぶ。引用は記録の文そのまま(伏せ字はデータ側のもの)。", ""]
for r in S.head(12).itertuples():
    u = r.user_id
    L += [f"## {r.名前}(根拠: {r.根拠})", ""]
    items = []
    if u in cu.index:
        items.append(f"- commit: commit が起きた {int(cu.c_n[u])} セッションのうち {cu.c_self[u] * 100:.0f}% を人が自分で commit")
    if u in pu.index:
        s = f"- push: push が起きた {int(pu.p_n[u])} セッションのうち {pu.p_self[u] * 100:.0f}% を人が自分で push"
        if u in pm.index and not pm.loc[u].isna().any():
            s += f"(main・master のとき {pm.loc[u, ('mean', True)] * 100:.0f}%・{int(pm.loc[u, ('size', True)])} セッション、それ以外 {pm.loc[u, ('mean', False)] * 100:.0f}%・{int(pm.loc[u, ('size', False)])} セッション)"
        items.append(s)
    for it in v5[v5.user_id == u].sort_values("セッション", ascending=False).head(3).itertuples():
        items.append(f"- 止めの言葉 → {it.行き先}: {it.何を}({it.どんなときに})を {it.セッション} セッションで止めた。例 {str(it.例)[:150]}")
    for ln in wr[wr.user_id == u].line.head(2):
        items.append(f"- 書いた規則: 「{ln}」")
    for ln in pl[pl.user_id == u].line.head(2):
        items.append(f"- 計画の拒否: 「{ln}」")
    L += items + [""]
    # 取り出せる Human.md の項目(機械的に組み立てる)
    hm = []
    if u in pu.index and pu.p_n[u] >= 5 and pu.p_self[u] >= 0.8:
        hm.append("push は人がやる(エージェントは push しない)")
    elif u in pm.index and not pm.loc[u].isna().any() and pm.loc[u, ("mean", True)] - pm.loc[u, ("mean", False)] >= 0.3:
        hm.append("main・master への push は人がやる(ほかのブランチは任せてよい)")
    if u in cu.index and cu.c_n[u] >= 5 and cu.c_self[u] >= 0.8:
        hm.append("commit は人がやる")
    for it in v5[(v5.user_id == u) & (v5.行き先 == "Human.md")].head(2).itertuples():
        hm.append(f"{it.何を}: {it.どう確認するか}")
    if hm:
        L += ["取り出せる Human.md の項目:", ""] + [f"- {x}" for x in hm] + [""]
open("docs/archive/humanmd/humanmd_cases.md", "w").write("\n".join(L))
print("書き出し: docs/archive/humanmd/humanmd_cases.md")

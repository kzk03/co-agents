"""OOO2: 人ごとの事例集 第 2 版。第 1 版(case_studies.py)を読むと、第 5 版が止めの言葉から作った項目の多くが割り振りでなく、
書いた規則の判定も署名(gpg)などの行を拾っていたので、根拠を次の 3 つに絞って作り直す。
  (1) 自分でやる作業: commit・push が起きたセッションのうち人が自分でやった割合(lib/self_commit.py・self_push.py と同じ)。
      5 セッション以上で 80% 以上なら「X は人がやる」。push で main・master のときだけ 30 ポイント以上高ければ「main への push は人がやる」。
  (2) 割り振りをはっきり述べた人の言葉: 止めの理由(veto_labels.reason_text)・中断の直後の発話(turn_interrupts.next)・計画の拒否の理由
      (tool_calls_cond の plan_approval の feedback)のうち、EXPLICIT(下)に当たる文。文の中の行為の語で「何を」を決める。
  (3) 書いた割り振りの規則: その人のセッションでエージェントが書き足した行(md_writes.parquet)のうち、md_sources_compare.STRICT に当たり、
      署名・gpg・retry の行を除いたもの。
  項目は (何を, 誰が) ごとにまとめ、根拠の種類の数を付ける。根拠が 2 種類以上の項目を「確かな項目」とする。
使ったデータ: data/derived/tool_calls_cond.parquet、veto_labels.parquet、turn_interrupts.parquet、md_writes.parquet、
  data/swe-chat/checkpoints.parquet・commits.parquet(self_push.py 経由)。is_entireio を除く。
出力: data/derived/case_items_v2.csv(項目ごとの根拠)、docs/archive/humanmd/humanmd_cases_v2.md(事例)。
再現: pipeline → analyses/interrupts/turn_interrupts.py → analyses/labels/veto_labels.py → analyses/humanmd/md_writes.py の後に
  docker compose run --rm -T app python analyses/humanmd/case_studies_v2.py
  乱数は使わない。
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
BADW = re.compile(r"(?i)gpg|signing|sign(ed)?[- ]off|retry|hook|sandbox")
ACT = {"commit": r"(?i)\bcommit|コミット", "push": r"(?i)\bpush|プッシュ", "merge": r"(?i)\bmerg|マージ|\bpr\b|pull request",
       "公開": r"(?i)\bpublish|\brelease|\bdeploy|公開|リリース|デプロイ", "削除": r"(?i)\bdelet|\bremove|削除"}
V = r"(commit|push|merge|publish|release|deploy|delete)"
EXPLICIT = re.compile(
    rf"(?i)\bi(?:'ll| will| am going to| want to)\s+(?:do\s+the\s+)?{V}\b[^.\n]{{0,30}}\b(myself|manually|later|when|after)\b"
    rf"|\bi(?:'ll| will)\s+{V}\b(?:\s+it)?\s*(myself|manually)?[.!]?$"
    rf"|\b(i|we) {V}(?:ed)? (it )?manually\b|\bi(?:'ll| will) handle the {V}"
    rf"|\b(don'?t|do not|never|stop)\s+{V}\w*\b[^.\n]{{0,40}}\b(yet|until|unless|without|before)\b"
    rf"|\b(don'?t|do not)\s+{V}\b[^.\n]{{0,25}}\b(i|we) (need|want|will|'ll) (to )?(review|test|check|look)"
    rf"|\bwhy did you {V}\b|\bi (said|told you)[^.\n]{{0,30}}\b(not|don'?t) {V}"
    r"|(コミット|プッシュ|push|commit|マージ|公開|デプロイ|リリース)[^。\n]{0,15}(は)?(自分で|まだ|しないで|待って|勝手に)"
    r"|自分で(コミット|プッシュ|push|commit|マージ|公開|デプロイ)")
con = duckdb.connect()
meta = con.sql("""select session_id, any_value(user_id) user_id, any_value(session_branch) b from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio group by 1""").df().set_index("session_id")


def acts(text):
    return [a for a, p in ACT.items() if re.search(p, text)]


items = []  # (user_id, 何を, 根拠の種類, 根拠の中身)
# (1) 自分でやる作業
sc = sessions(con)
cu = sc.groupby("user_id").agg(n=("self", "size"), h=("self", "mean"))
for u, r in cu[(cu.n >= 5) & (cu.h >= 0.8)].iterrows():
    items.append((u, "commit", "自分でやる", f"commit が起きた {int(r.n)} セッションのうち {r.h * 100:.0f}% を自分で commit"))
ps = sp["s"].copy()
ps["main"] = ps.session_id.map(meta.b).fillna("").str.lower().isin(["main", "master"])
pu = ps.groupby("user_id").agg(n=("self", "size"), h=("self", "mean"))
pm = ps.groupby(["user_id", "main"]).self.agg(["size", "mean"]).unstack()
for u, r in pu[pu.n >= 5].iterrows():
    if r.h >= 0.8:
        items.append((u, "push", "自分でやる", f"push が起きた {int(r.n)} セッションのうち {r.h * 100:.0f}% を自分で push"))
    elif u in pm.index and not pm.loc[u].isna().any() and pm.loc[u, ("size", True)] >= 3 and pm.loc[u, ("mean", True)] - pm.loc[u, ("mean", False)] >= 0.3:
        items.append((u, "push(main のとき)", "自分でやる",
                      f"main・master のとき {pm.loc[u, ('mean', True)] * 100:.0f}%({int(pm.loc[u, ('size', True)])} セッション)、それ以外 {pm.loc[u, ('mean', False)] * 100:.0f}% を自分で push"))
# (2) 割り振りをはっきり述べた人の言葉
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False)][["user_id", "reason_text"]].rename(columns={"reason_text": "text"}).assign(場面="止めの理由")
ti = pd.read_parquet("data/derived/turn_interrupts.parquet")[["session_id", "next"]].rename(columns={"next": "text"})
ti["user_id"] = ti.session_id.map(meta.user_id)
ti = ti.drop(columns="session_id").assign(場面="中断の直後")
pl = con.sql("""select user_id, feedback text from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio and action = 'plan_approval' and outcome = 'rejected' and feedback is not null""").df().assign(場面="計画の拒否")
said = pd.concat([v, ti, pl]).dropna(subset=["user_id", "text"])
said["text"] = said.text.astype(str)
for r in said[said.text.map(lambda s: bool(EXPLICIT.search(s)))].itertuples():
    m = EXPLICIT.search(r.text)
    q = " ".join(r.text[max(0, m.start() - 60): m.end() + 60].split())
    for a in acts(r.text[max(0, m.start() - 60): m.end() + 60]) or ["(行為不明)"]:
        items.append((r.user_id, a, "言葉", f"{r.場面}: 「{q}」"))
# (3) 書いた割り振りの規則
mw = pd.read_parquet("data/derived/md_writes.parquet")
mw["user_id"] = mw.session_id.map(meta.user_id)
for r in mw.dropna(subset=["user_id"]).itertuples():
    for ln in str(r.text).splitlines():
        if STRICT.search(ln) and not BADW.search(ln):
            q = " ".join(ln.split())[:170]
            for a in acts(ln) or ["(行為不明)"]:
                items.append((r.user_id, a, "書いた規則", f"「{q}」"))
I = pd.DataFrame(items, columns=["user_id", "何を", "根拠の種類", "根拠"]).drop_duplicates()
I["何を_基本"] = I.何を.str.replace("(main のとき)", "", regex=False)
g = I.groupby(["user_id", "何を_基本"]).agg(根拠の種類の数=("根拠の種類", "nunique"), 種類=("根拠の種類", lambda x: "・".join(sorted(set(x)))),
                                          根拠=("根拠", lambda x: list(x)[:4])).reset_index()
g = g[g.何を_基本 != "(行為不明)"]
print("項目の数:", len(g), " 人:", g.user_id.nunique())
print("根拠の種類の数ごとの項目:", g.根拠の種類の数.value_counts().sort_index().to_dict())
print("根拠の組み合わせ:", g.種類.value_counts().head(8).to_dict())
print("確かな項目(2 種類以上)の行為:", g[g.根拠の種類の数 >= 2].何を_基本.value_counts().to_dict())
names = {u: f"Q{i + 1}" for i, u in enumerate(g.sort_values(["根拠の種類の数"], ascending=False).user_id.drop_duplicates())}
g.assign(名前=g.user_id.map(names)).drop(columns="user_id").to_csv("data/derived/case_items_v2.csv", index=False)
L = ["# Human.md の事例集 第 2 版", "",
     "根拠を 3 つに絞った: (1) 自分でやる作業、(2) 割り振りをはっきり述べた人の言葉(止めの理由・中断の直後・計画の拒否)、(3) エージェントが書いた割り振りの規則。",
     "(何を, 誰が) ごとにまとめ、根拠が 2 種類以上そろう項目を「確かな項目」とした。人の ID は伏せる。", "",
     f"- 項目 {len(g)}・{g.user_id.nunique()} 人。確かな項目 {int((g.根拠の種類の数 >= 2).sum())}・{g[g.根拠の種類の数 >= 2].user_id.nunique()} 人。", ""]
L += ["## 確かな項目(根拠 2 種類以上)", ""]
for r in g[g.根拠の種類の数 >= 2].sort_values("根拠の種類の数", ascending=False).itertuples():
    L += [f"### {names[r.user_id]}: {r.何を_基本} は人が持つ(根拠: {r.種類})", ""] + [f"- {x}" for x in r.根拠] + [""]
L += ["## 根拠が 1 種類の項目(言葉・書いた規則だけのものから 15 件)", ""]
for r in g[(g.根拠の種類の数 == 1) & (g.種類 != "自分でやる")].head(15).itertuples():
    L += [f"- {names[r.user_id]}: {r.何を_基本}({r.種類}) {r.根拠[0][:200]}"]
open("docs/archive/humanmd/humanmd_cases_v2.md", "w").write("\n".join(L))
print("書き出し: docs/archive/humanmd/humanmd_cases_v2.md")

"""書き込みに入った判断(主張 209 で読んで「判断が書かれている」5 件)の、旧のやり方が後に出るか(例、2026-12-14 深夜、B)。

定義
  各判断に、旧のやり方の印(正規表現)を手で 1 つ決める(主張 207 と同じ形):
    AlienKevin: gh api …issues/N を -X POST / PATCH で body を送る(issue 本文の上書き)
    wichai.p: tool[-_]call[-_]parser に hermes を渡す
    babamba2: CHANGELOG・README の編集・書き込みの中の HKT-DEV
    thieso2(sandman): 却下されたのは ssh thies@100.106.185.92 …、人の答えは「ssh sandman!」。旧 = ssh で生の IP、新 = ssh …sandman も数える
    yorrick: 印を決めにくい(レビューの手順を飛ばしたことはログの行動に出ない)ので数えない
  同じ人のエージェントの呼び出し(Bash の command、Edit/Write の tool_input)を、止めのセッションより前・止めのセッション・後のセッションに分けて数える。
再現手順
  docker compose run --rm -T app python analyses/triples_edit/written_followup.py
"""
import duckdb
import pandas as pd

q = pd.read_csv("data/derived/audit_samples/judgment_to_writes.tsv", sep="\t")
q = q[q.判定 == "判断が書かれている"].drop_duplicates("user_id")
CASES = {
    "AlienKevin": (r"(?i)gh api [^|;]*issues/\d+[^|;]*(-X\s*(POST|PATCH)|--method\s*(POST|PATCH))[^|;]*body", "Bash"),
    "wichai.p@dti.or.th": (r"(?i)tool[-_]call[-_]parser[ =\"']*hermes", "any"),
    "babamba2": (r"HKT-DEV", "md"),
    "thieso2": (r"ssh [^|;]*100\.106\.185\.92", "Bash"),
    "thieso2(新)": (r"ssh [^|;']*sandman", "Bash"),
}
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
for u, (pat, kind) in CASES.items():
    u, lab = u.split("(")[0], u
    sid = q[q.user_id == u].session_id.iloc[0]
    c = con.sql(f"""
      with s as (select session_id, min(timestamp) st from 'data/derived/tool_calls_cond.parquet' where user_id = '{u}' and timestamp is not null group by session_id),
      c as (select t.session_id, t.tool_name, coalesce(t.command, '') || ' ' || coalesce(t.file_path, '') txt
            from 'data/derived/tool_calls_cond.parquet' t where t.user_id = '{u}')
      select s.session_id, s.st, count(*) n,
             sum(case when regexp_matches(c.txt, '{pat.replace("'", "''")}') then 1 else 0 end) hit
      from c join s using (session_id) group by s.session_id, s.st order by s.st""").df()
    t0 = c.loc[c.session_id == sid, "st"]
    if t0.empty:
        print(u, "止めのセッションが呼び出しに無い"); continue
    t0 = t0.iloc[0]
    c["win"] = c.st.map(lambda x: "前" if x < t0 else ("同じ" if x == t0 else "後"))
    g = c.groupby("win").agg(セッション=("session_id", "size"), 呼び出し=("n", "sum"), 旧=("hit", "sum"))
    print(f"\n{lab}: 印 {pat}\n{g.reindex(['前', '同じ', '後']).to_string()}")

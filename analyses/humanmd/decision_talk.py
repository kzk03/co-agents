"""M1・M4: 人の返事が「行為の決定権」に触れる割合(聞かれたとき 対 止めたとき)と、人が自分で書いた行数。

M1: 決定権に触れる = 「自分でやる・聞いてから・やらないで・まだ・待って・不要」の言い回し(draft_humanmd_filtered.py の SELF と同じ)。
    行為の語の有無は問わない(聞かれた場面の返事は、もともとその行為の話なので)。
    聞いた場面(厳しい版)の人の返事 と、止めた場面の理由の文 で割合を比べる。
M4: セッション単位で、Entire の記録した「人が足した行数 / 直した行数」と「エージェントが書いた行数」から、
    人が書いた行の割合を出し、止めた場面のあるセッション(止め方ごと)と、無いセッションで比べる。
出力: data/derived/decision_talk.csv、human_lines.csv
実行: docker compose run --rm -T app python analyses/humanmd/decision_talk.py
"""
import re

import duckdb
import pandas as pd

SELF = re.compile(r"(?i)\b(myself|i'?ll (do|run|handle|commit|push)|i will|let me|ask me|ask before|before (you )?(commit|push|run|do)|"
                  r"don'?t (run|do|commit|push|deploy|install|delete|touch)|do not (run|commit|push)|not yet|wait|no need)\b|"
                  r"自分で|聞いて|確認して|しないで|やらないで|まだ|待って|不要|いらない")
u = pd.read_parquet("data/derived/ask_units.parquet")
a = u[u.asked.astype(bool) & u.strict.astype(bool) & (u.cell != "除外")]
a = a.sort_values(["session_id", "t_unit", "act"], kind="stable")  # 2026-12-03: 入力の並びを固定(DuckDB の結果の順は実行ごとに変わり、乱数の当たり方が変わっていた)
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外")]
heavy = ["git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "git_merge", "deploy", "publish", "delete", "pkg_install"]
rows = [dict(場面="聞かれた後の返事(重い行為)", 件数=len(a), 決定権に触れる=a.answer.fillna("").map(lambda s: bool(SELF.search(s))).mean()),
        dict(場面="止めた理由の文(重い行為)", 件数=int(v.act.isin(heavy).sum()),
             決定権に触れる=v[v.act.isin(heavy)].reason_text.fillna("").map(lambda s: bool(SELF.search(str(s)))).mean()),
        dict(場面="止めた理由の文(全行為)", 件数=len(v), 決定権に触れる=v.reason_text.fillna("").map(lambda s: bool(SELF.search(str(s)))).mean())]
r = pd.DataFrame(rows)
r["決定権に触れる"] = (100 * r["決定権に触れる"]).round(1)
r.to_csv("data/derived/decision_talk.csv", index=False)
print("== M1 返事・理由の文が、行為の決定権に触れる割合(%)")
print(r.to_string(index=False))
ex = a[a.answer.fillna("").map(lambda s: bool(SELF.search(s)))].answer.str.slice(0, 100).sample(8, random_state=2).tolist()
print("聞かれた後の例:", ex)

# M4
s = duckdb.sql("""select s.session_id, s.human_added, s.human_modified, s.agent_lines, s.total_committed
                  from 'data/swe-chat/sessions.parquet' s join 'data/swe-chat/repositories.parquet' r using (repo_id)
                  where s.agent = 'Claude Code' and r.url not like '%/entireio/cli'""").df()
s["human"] = s.human_added.fillna(0) + s.human_modified.fillna(0)
s["tot"] = s.human + s.agent_lines.fillna(0)
s = s[s.tot > 0]
s["human_share"] = s.human / s.tot
st = pd.read_parquet("data/derived/stop_split.parquet", columns=["session_id", "stop_kind"])
lab = v[["session_id", "label_k3"]]
kind = lab.groupby("session_id").label_k3.agg(lambda x: x.value_counts().index[0])
s["止めた場面"] = s.session_id.map(kind).fillna("止めた場面なし")
res = s.groupby("止めた場面").agg(セッション=("human_share", "size"), 人が書いた行の割合_中央値=("human_share", "median"),
                                人が書いた行の割合_平均=("human_share", "mean"), 人が書いた行が1行以上=("human", lambda x: (x > 0).mean())).round(3)
res.to_csv("data/derived/human_lines.csv")
print("\n== M4 コミットされた行のうち人が書いた割合(Entire の記録があるセッション)")
print(res.to_string())

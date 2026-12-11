"""AAB1: 手放す瞬間は人が決めたのか(YYY1 の続き)。同じ人×リポジトリで、人が自分で commit・push していた後に、
初めてエージェントがそれをやったセッション(引き渡し)を見つけ、その呼び出しが人に頼まれたもの(requested_v2)か、
エージェントが頼まれずにやったものかを、ほかのエージェントの commit・push と比べる。引き渡しの前後の発話の例も出す。

何をするか:
  humanmd_method.load() の t と、cross_repo_items.py と同じリポジトリの決め方。人×リポジトリの中でセッションを時刻順に並べ、
  行為 A(commit・push)について「人が自分でやった(self)セッションが 1 つ以上あった後の、エージェントが A を実行した(attempt>0 かつ self でない)
  最初のセッション」を引き渡しとする。
  比べる相手: 同じ人×リポジトリの、引き渡しより後のエージェントの A のセッション(その後)。
  頼まれた = t.req(requested_v2: 直前の発話がその行為を頼んだか。精度は 承認 50%・言葉 25% と粗い。LLL-B 参照)。
  人ごとに 1 票(引き渡しは 1 組 1 回、その後は組の平均)。例は seed 0 で 10 件(引き渡しの直前の人の発話)。
使ったデータ: humanmd_method.load() の入力、tool_calls_cond(repo_id)、conversations.parquet(発話の例)。
出力: data/derived/handover.csv
再現: humanmd_method.py と同じ前提で docker compose run --rm -T app python analyses/method/handover.py
結果(2026-12-04): 引き渡し commit 139 組・push 222 組。頼まれた割合は引き渡しとその後で同じ(commit 52 対 52%、push 52 対 51%)。
  最初の発話が自動・手順の形の割合は 前 8% → 引き渡し 11%(commit、+3.1 [−1.7, 8.1])、push 7 → 7%。例 15 件中 14 件が手順の道具・自動の作業指示で正しい。
"""
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/method")
from humanmd_method import load  # noqa: E402

ses, t, v = load()
rp = duckdb.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and repo_id is not null group by 1, 2)
                   select session_id, repo_id from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
t = t.merge(rp, on="session_id").sort_values(["user_id", "repo_id", "st", "session_id"], kind="stable")
rows = []
for A in ["commit", "push"]:
    for (u, r), g in t[t.A == A].groupby(["user_id", "repo_id"]):
        seen_self, handed = False, None
        for x in g.itertuples():
            agent = x.attempt > 0 and not x.self
            if seen_self and agent and handed is None:
                handed = x
                rows.append(dict(A=A, user_id=u, repo_id=r, session_id=x.session_id, st=x.st, phase="引き渡し", req=bool(x.req)))
            elif handed is not None and agent:
                rows.append(dict(A=A, user_id=u, repo_id=r, session_id=x.session_id, st=x.st, phase="その後", req=bool(x.req)))
            if x.self:
                seen_self = True
H = pd.DataFrame(rows)
H.to_csv("data/derived/handover.csv", index=False)
rng = np.random.default_rng(0)
for A, g in H.groupby("A"):
    pp = g.groupby(["user_id", "repo_id", "phase"]).req.mean().unstack()
    both = pp.dropna()
    print(f"[{A}] 引き渡し {int(pp['引き渡し'].notna().sum())} 組、頼まれた割合 {pp['引き渡し'].mean() * 100:.0f}%;"
          f" その後のある組 {len(both)}: 引き渡し {both['引き渡し'].mean() * 100:.0f}% 対 その後 {both['その後'].mean() * 100:.0f}%")
    d = (both["引き渡し"] - both["その後"]).to_numpy()
    if len(d) > 5:
        bs = [rng.choice(d, len(d)).mean() for _ in range(2000)]
        print(f"   差 {d.mean() * 100:+.1f}pt [{np.percentile(bs, 2.5) * 100:+.1f}, {np.percentile(bs, 97.5) * 100:+.1f}]")
# 例: 引き渡しのセッションの最初の 3 つの人の発話
ex = H[H.phase == "引き渡し"].sample(min(12, (H.phase == "引き渡し").sum()), random_state=0)
con = duckdb.connect()
con.register("ex", ex[["session_id"]])
P = con.sql("""select session_id, turn_number, left(regexp_replace(content, '\\s+', ' ', 'g'), 140) c from 'data/swe-chat/conversations.parquet'
               where turn_type = 'user_prompt' and session_id in (select session_id from ex) and not starts_with(content, '<')""").df()
print("\n引き渡しのセッションの人の発話(最初の 3 つ):")
for x in ex.itertuples():
    pp = P[P.session_id == x.session_id].sort_values("turn_number").c.head(3).tolist()
    print(f"  [{x.A}, 頼まれた={x.req}] " + " || ".join(pp))

# ---- 確かめ: 引き渡しは、決まった手順の道具(スラッシュコマンド・自動の作業指示)に乗り換えたときに起きるか ----
# セッションの最初の人の発話が 自動・手順の形(AUTO)かを、引き渡し・その後・引き渡しより前(人が自分でやったセッション)で比べる。
# AUTO: 先頭が "/"(スラッシュコマンド)、"# "(貼り付けた指示)、"You are an autonomous"・"headless"・"Work on Linear issue"・"<"(差し込み)を含む。
pre = []
for A in ["commit", "push"]:
    for (u, r), g in t[t.A == A].groupby(["user_id", "repo_id"]):
        hs = H[(H.A == A) & (H.user_id == u) & (H.repo_id == r) & (H.phase == "引き渡し")]
        if len(hs):
            pre += [dict(A=A, user_id=u, repo_id=r, session_id=x.session_id, phase="前(人が自分で)") for x in g[(g.st < hs.st.iloc[0]) & g.self].itertuples()]
HH = pd.concat([H, pd.DataFrame(pre)], ignore_index=True)
con.register("hh", HH[["session_id"]].drop_duplicates())
# 2026-12-04 改訂: 最初の版は先頭の "<" に組み込みのコマンド(/clear・/model・/context)が大量に当たった(20 例中 17)。
# 組み込みのコマンド・差し込み(<local-command…>・Caveat)を除いた最初の発話を使い、AUTO はスラッシュコマンド(組み込み以外)・
# 貼り付けの指示(先頭 "# ")・自動の作業指示の語に絞る。
BUILTIN = r"^\s*(<command-name>)?/(clear|model|context|compact|resume|login|logout|help|cost|status|config|mcp|exit|ide|memory|permissions|add-dir|doctor|usage|plugin|agents|hooks|rewind|vim|terminal-setup|statusline|output-style|fast|effort|init|release-notes|export|bug|upgrade|privacy-settings|theme)\b"
F = con.sql("""select session_id, arg_min(content, turn_number) c from 'data/swe-chat/conversations.parquet'
               where turn_type = 'user_prompt' and session_id in (select session_id from hh)
                 and not regexp_matches(content, '^\\s*(<local-command|Caveat:|\\[Request interrupted)')
                 and not regexp_matches(content, '""" + BUILTIN.replace("'", "''") + """')
               group by 1""").df()
AUTO = r"^\s*(<command-name>)?/[\w:-]+|^\s*# |You are an autonomous|headless|Work on Linear issue|autonomous coding agent"
F["auto"] = F.c.fillna("").str.contains(AUTO, regex=True)
print("自動・手順の形に当たった最初の発話の例(seed 1):")
for c in F[F.auto].sample(min(15, int(F.auto.sum())), random_state=1).c:
    print("  -", " ".join(str(c).split())[:120])
HH = HH.merge(F[["session_id", "auto"]], on="session_id", how="left")
pp = HH.groupby(["A", "user_id", "repo_id", "phase"]).auto.mean().unstack()
for A in ["commit", "push"]:
    q = pp.loc[A].dropna(subset=["前(人が自分で)", "引き渡し"])
    print(f"[{A}] 最初の発話が自動・手順の形の割合(組の平均、前と引き渡しの両方がある {len(q)} 組): 前 {q['前(人が自分で)'].mean() * 100:.0f}%"
          f" → 引き渡し {q['引き渡し'].mean() * 100:.0f}% → その後 {q['その後'].mean() * 100:.0f}%(その後のある組)")
    d = (q["引き渡し"] - q["前(人が自分で)"]).to_numpy()
    bs = [rng.choice(d, len(d)).mean() for _ in range(2000)]
    print(f"   引き渡し − 前 {d.mean() * 100:+.1f}pt [{np.percentile(bs, 2.5) * 100:+.1f}, {np.percentile(bs, 97.5) * 100:+.1f}]")

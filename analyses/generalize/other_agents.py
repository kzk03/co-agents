"""WWW3: 「誰がやるか」(commit・push・merge を人が自分でやるか)を Claude Code 以外のエージェント(Codex・OpenCode)に広げる。

何をしたか
  1. 呼び出しの取り出し(lib/agent_shell.py): conversations.parquet の Codex・OpenCode の tool_use から、シェルとして走る文字列を取り出し
     (Codex exec_command の "cmd"、shell_command の "command"、exec は JavaScript の文字列リテラル全部、OpenCode bash の "command")、
     lib/actions.py の区切りごとの分類で git_commit・git_push・gh_pr_create・gh_pr_merge を見つける(1 呼び出しに複数あれば全部)。
     MCP の *create_pull_request / *merge_pull_request も数える。結果(tool_result)が「aborted by user」(人の中断)か
     「exec_command failed … Sandbox Denied」(サンドボックスで止まった)の呼び出しは「通っていない」とする(Claude Code の outcome = ok に当たる)。
     当たった呼び出しから 20 件(seed 0、行為で層別: commit 8・push 6・PR 作成 4・merge 2)を読み、AUDIT に判定を書いて精度を出した。
  2. 判定(全エージェントを 1 つの表にして、lib/self_commit.py・self_push.py・self_merge.py と同じ考え方を当てる):
     分かるセッション = Claude Code は tool_calls_cond(not is_entireio)にあるもの、Codex・OpenCode は tool_use が 1 つ以上あり entireio/cli でないもの。
     Claude Code の呼び出しも同じ区切りごとの集合で数え直した(lib/actions.classify_command は最も重い 1 つだけなので「git commit && git push」は
     git_push になり、lib/self_commit.py はこれを commit と数えない。比べるため lib/self_commit.sessions() の数も並べた)。
       commit: checkpoint(commit_count > 0)に結びつくどのセッションもエージェントの git commit が通っておらず、BOT の印も無く、
               結びつくセッションがすべて分かる → 人の commit。self = 人の commit に結びつき、そのセッションのエージェントの commit が 0。
       push  : commits.status = 'ok' の commit がある checkpoint で、結びつくどのセッションもエージェントの git push が通っていない(BOT は見ない、self_push.py と同じ)。
       merge : data/derived/self_merge_prs.csv の squash PR を、1 行目(subj)と番号で commits → checkpoint → セッションに結び直し
               (commit のリポジトリは PR のリポジトリと持ち主か名前が同じもの)、結びつくセッションがすべて分かり、
               エージェントが merge していない(csv の agent_merged、または Codex・OpenCode の gh pr merge で番号が同じもの、番号不明の merge が結びつくセッションにある)
               → 人の merge。場面は PR(persistence_baseline.py と同じ)。PR の人 = 結びつくセッションの人の最頻(同数は名前順)、エージェント = 結びつくセッションのエージェント(混ざれば「混在」)。
     場面 = commit・push はそのことが起きたセッション、merge は PR。y = 人が自分でやった(self)。
     セッションのリポジトリ = 呼び出しの repo_id の最頻(同数は名前順)を小文字に、無ければ sessions の repo_id。人 = pipeline/tool_calls.py と同じ user_map。
  3. (a) 持ち越し: 単位 = 人(主)と 人×リポジトリ(persistence_baseline.py と同じ単位)。単位の場面を (st, id) で並べ i < n/2 を前半、各半分 3 場面以上。
         持つ = 率 ≥ 0.8。持ち越し率 P(後半持つ|前半持つ)・基準 P(後半持つ)・差・κ2(持つか)・κ3(持つ/混ぜる/任せる)。
         エージェントの群: Claude Code・Codex・OpenCode・ほか(Codex+OpenCode)・全部(エージェントを問わず人の場面を並べる)。
     (b) 慣れ: 人×リポジトリのセッションの順番 k(3 つのエージェントの分かるセッション全部で数える。merge は merge の時刻までに始まったセッション数)、
         始め k ≤ 3・慣れた後 k ≥ 10。両方に場面のある組で 慣れた後 − 始め の self の率(組 1 票の平均)。
     (c) 同じ人: Claude Code とほか(Codex+OpenCode、と各エージェント)の両方で 3 場面以上ある人で、型(≥0.8 持つ/≤0.2 任せる/混ぜる)の一致率と
         多数派の基準(ほかのエージェントでの型の最頻を全員に当てたときの一致率)、κ3、率の Spearman。
     (4) 全部を合わせ、エージェント(Codex・OpenCode のダミー、基準は Claude Code)を固定効果に入れた版:
         (a) 後半の場面ごとに ロジスティック回帰 y ~ 前半に持つ + エージェント (+ 前半に持つ × ほかのエージェント)。単位は人(全エージェントの場面を並べた前半)。
         (b) 人×リポジトリの固定効果(組の中で平均を引く)を入れた線形確率 y ~ 慣れた後 + エージェント。
     区間: 人を単位の bootstrap 2000 回(numpy default_rng(0))。乱数・first の前に場面は (A, user_id, repo, st, id) で並べた。

使ったデータ
  data/swe-chat/conversations.parquet(tool_use・tool_result)、sessions.parquet、checkpoints.parquet、commits.parquet、repositories.parquet、
  data/derived/tool_calls_cond.parquet(Claude Code)、data/derived/self_merge_prs.csv(self_merge.py の出力)、
  比べる Claude Code の既存の数: data/derived/persistence_baseline.csv(版 self)、familiarity.csv(自分でやったのみ)。

出力
  data/derived/other_agents_calls.csv        エージェント × 行為 の呼び出し数・セッション数・人数
  data/derived/other_agents_self.csv         エージェント × 行為 の場面数・人数・self の率(と lib/self_commit の Claude Code の数)
  data/derived/other_agents_carry.csv        (a) 群 × 単位 × 行為 の持ち越しの指標と区間
  data/derived/other_agents_familiarity.csv  (b) 群 × 行為 の 始め・慣れた後・差と区間
  data/derived/other_agents_same_person.csv  (c) 行為 × 比べるエージェント の一致率・基準・κ3・Spearman
  data/derived/other_agents_fe.csv           (4) エージェントの固定効果を入れた合わせた版
  data/derived/audit_samples/other_agents_2026-12-07.csv  読んだ 20 件と判定

再現(リポジトリ直下で。self_merge.py の出力が要る)
  docker compose run --rm -T app python analyses/generalize/other_agents.py

結果(2026-12-07、約 2 分。[ ] は人を単位の bootstrap 95%)
  取り出し: エージェントの呼び出し(通ったもの)commit Codex 3,901(769 セッション)・OpenCode 671(224)、push 2,561・347、PR 作成 412・48、merge 202・2。
    確かめ 20 件: コマンドの取り出しは 20/20 正しい、プロジェクトに対して実際に行われたのは 16/20(/tmp のテスト用リポジトリの commit、
    push --delete、not mergeable で失敗した gh pr merge 2 件)。Claude Code の action = git_push のうち git commit も含む呼び出しが 8,594 あった
    (lib/self_commit.py は commit と数えない)。ここでの数え直しでも self commit 14.4%(lib 15.3%)で、Claude Code の (a)(b) は既存の数とほぼ同じ。
  場面(self の率): commit Claude Code 7,262(14.4%)・Codex 746(23.7%、66 人)・OpenCode 570(64.7%、49 人)、push 6,900(42.3%)・758(48.3%)・693(81.0%)、
    merge(PR、結びつくセッションがすべて分かる)Claude Code 1,999・Codex 59・OpenCode 58・混在 27(ほかは 7 人ずつで少ない)。
  (a) 人を単位(各半分 3 場面以上): κ2(持つか)commit Claude Code 0.60 [0.44, 0.74]・ほか 0.68 [0.43, 0.89](46 人)、push 0.63・0.79 [0.58, 0.96](47 人)。
      持ち越し率 − 基準 commit +0.48・+0.58、push +0.40・+0.37。Codex だけの commit は前半に持つ人が 2 人しかいない。merge のほかは 5 人で出さない。
  (b) 慣れ(self、慣れた後 − 始め): Claude Code commit −5.5 [−9.9, −0.9]・push −7.9 [−13.6, −2.0]。ほか commit +8.7 [−1.7, +18.9](30 組)・
      push −4.2 [−15.4, +7.4](32 組)で件数が足りず決まらない。merge のほかは両方のある組 0。
  (c) 同じ人(各 3 場面以上): 型の一致 commit 27/32 = 84%(多数派の基準 75%、κ3 0.60 [0.22, 0.88]、率の Spearman 0.70)、
      push 19/33 = 58%(基準 39%、κ3 0.35 [0.11, 0.59]、Spearman 0.60)。merge は 4 人。
  (4) 合わせた版(エージェントの固定効果): 前半に持つの係数(log オッズ)commit 3.98 [3.31, 4.78]・push 2.80 [2.22, 3.44]、
      前半に持つ × ほか は commit +1.9 [−0.8, +13.8]・push +1.7 [+0.5, +3.9](ほかで持ち越しが弱いことはない)。
      慣れ(組の固定効果)commit −4.9pt [−9.5, −0.4]・push −9.5pt [−14.8, −4.0]。OpenCode のダミーは commit・push とも正(同じ組でも OpenCode のセッションで人が持つ率が高い)。
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

sys.path.insert(0, "lib")
from agent_shell import actions_of_command, target_actions  # noqa: E402
from self_commit import BOT, sessions as cc_commit_sessions  # noqa: E402

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)
pd.set_option("display.max_colwidth", 120)
NB = 2000
ACTS = ["commit", "push", "merge"]
AG = ["Claude Code", "Codex", "OpenCode"]
OTH = ["Codex", "OpenCode"]
C = "'data/swe-chat/conversations.parquet'"
con = duckdb.connect()
rng = np.random.default_rng(0)

# ================= 1. 呼び出しの取り出し =================
oc = con.sql(f"""
  select u.agent, u.session_id, u.turn_number, u.timestamp, u.tool_name, u.tool_call_id, u.command, u.tool_input_json, r.content res
  from {C} u left join (select session_id, tool_call_id, any_value(content) content from {C}
                        where turn_type = 'tool_result' and agent in ('Codex', 'OpenCode') group by 1, 2) r
       on u.session_id = r.session_id and u.tool_call_id = r.tool_call_id
  where u.turn_type = 'tool_use' and u.agent in ('Codex', 'OpenCode')
    and (regexp_matches(coalesce(u.tool_input_json, '') || coalesce(u.command, ''), '\\b(git|gh)\\b') or u.tool_name ilike '%pull_request%')
  order by u.session_id, u.turn_number, u.tool_call_id""").df()
r = [target_actions(*x) for x in oc[["agent", "tool_name", "command", "tool_input_json"]].itertuples(index=False)]
oc["acts"] = [a for a, _ in r]
oc["hit"] = [h for _, h in r]
oc = oc[oc.acts.str.len() > 0].reset_index(drop=True)
res = oc.res.fillna("")
oc["outcome"] = np.where(res.str.contains("aborted by user"), "interrupted",
                         np.where(res.str.contains(r"exec_command failed|Sandbox\(Denied|SandboxDenied", regex=True), "denied", "ok"))
MAP = {"git_commit": "commit", "git_push": "push", "gh_pr_create": "pr_create", "gh_pr_merge": "merge"}
for k, v in MAP.items():
    oc[v] = oc.acts.map(lambda s, k=k: k in s)

# Claude Code: 同じ区切りごとの集合で数え直す
cc = con.sql("""select session_id, tool_name, command, outcome, action from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio and ((tool_name = 'Bash' and regexp_matches(coalesce(command, ''), '\\b(git|gh)\\b'))
                                           or tool_name ilike '%pull_request%' or tool_name like '%enable_pr_auto_merge')""").df()
ccm = {c: actions_of_command(c) for c in cc.command.dropna().unique()}
cc["acts"] = [ccm.get(c, set()) if t == "Bash" else target_actions("Claude Code", t, None, None)[0]
              for t, c in zip(cc.tool_name, cc.command)]
for k, v in MAP.items():
    cc[v] = cc.acts.map(lambda s, k=k: k in s)
cc["agent"] = "Claude Code"
print(f"Claude Code: action = git_push のうち git commit も含む呼び出し {int((cc.commit & (cc.action == 'git_push')).sum())}"
      f"(lib/self_commit.py は commit と数えない)、git_commit {int((cc.action == 'git_commit').sum())}")

calls = pd.concat([oc[["agent", "session_id", "outcome", "commit", "push", "pr_create", "merge"]],
                   cc[["agent", "session_id", "outcome", "commit", "push", "pr_create", "merge"]]], ignore_index=True)
rows = []
for a in AG:
    for k in ["commit", "push", "pr_create", "merge"]:
        d = calls[(calls.agent == a) & calls[k]]
        rows.append(dict(エージェント=a, 行為=k, 呼び出し=len(d), 通った=int((d.outcome == "ok").sum()), セッション=d.session_id.nunique()))
CALLS = pd.DataFrame(rows)

# ---- 確かめ(20 件、seed 0) ----
# 行番号(抜き出し順)→ (コマンドの取り出しが正しい, その行為がプロジェクトに対して実際に行われた, メモ)。2026-12-07 に 20 件を読んだ。
AUDIT = {
    0: (True, True, "add・commit・push を 1 つのコマンドで(commit と push の両方に当たる)"),
    1: (True, False, "/tmp に git init したテスト用の一時リポジトリでの commit(プロジェクトの commit ではない)"),
    2: (True, True, "git commit --amend"),
    3: (True, True, "exec(JavaScript)の中のシェル文字列。add・commit・push"),
    4: (True, True, ""),
    5: (True, True, "exec の中で heredoc でメッセージを書き、git commit --amend -F"),
    6: (True, True, "git commit --amend(日付の付け直し)"),
    7: (True, True, ""),
    8: (True, True, "exec の中。add・commit・push"),
    9: (True, True, "OpenCode bash の git push"),
    10: (True, True, "git push -u(exit 0)"),
    11: (True, True, "OpenCode bash の commit && push"),
    12: (True, True, "git push origin main(exit 0)"),
    13: (True, False, "git push origin --delete(リモートの枝の削除。作業の push ではない)"),
    14: (True, True, "MCP の _create_pull_request(PR #670 を作った)"),
    15: (True, True, "git push -u && gh pr create --fill"),
    16: (True, True, "gh pr create(結果に PR の URL)"),
    17: (True, True, "heredoc で本文を書いてから gh pr create"),
    18: (True, False, "gh pr merge 313 は exit 1(not mergeable)で merge されていない"),
    19: (True, False, "gh pr merge 345 は not mergeable で merge されていない"),
}
smp = []
for k, m in [("commit", 8), ("push", 6), ("pr_create", 4), ("merge", 2)]:
    d = oc[oc[k]].sort_values(["session_id", "turn_number", "tool_call_id"], kind="stable")
    smp.append(d.sample(m, random_state=0).assign(audit_act=k))
smp = pd.concat(smp, ignore_index=True)
smp["hit_line"] = [" / ".join(ln.strip() for ln in str(h).split("\n") if re.search(r"\bgit\b.*\b(commit|push)\b|gh pr (create|merge)|pull_request", ln))[:400]
                   for h in smp.hit]
smp["hit"] = smp.hit.str.slice(0, 600)
smp["res"] = smp.res.fillna("").str.slice(0, 300)
smp["取り出し正しい"] = [AUDIT.get(i, (None, None, ""))[0] for i in range(len(smp))]
smp["実際に行われた"] = [AUDIT.get(i, (None, None, ""))[1] for i in range(len(smp))]
smp["メモ"] = [AUDIT.get(i, (None, None, ""))[2] for i in range(len(smp))]
smp[["audit_act", "agent", "session_id", "turn_number", "tool_name", "outcome", "hit_line", "hit", "res", "取り出し正しい", "実際に行われた", "メモ"]].to_csv(
    "data/derived/audit_samples/other_agents_2026-12-07.csv", index_label="i")
if len(AUDIT):
    print(f"確かめ {len(smp)} 件: コマンドの取り出しが正しい {int(smp.取り出し正しい.sum())}/{len(smp)}、"
          f"プロジェクトに対して実際に行われた {int(smp.実際に行われた.sum())}/{len(smp)}")

# ================= 2. セッションの表 =================
ses = con.sql(f"""
  with um as (
    with known as (select repo_id, count(distinct user_id) n, any_value(user_id) u from 'data/swe-chat/sessions.parquet' where user_id is not null group by 1)
    select s.session_id, s.agent, coalesce(s.user_id, case when k.n = 1 then k.u end, 'repo:' || s.repo_id) user_id, s.repo_id srepo
    from 'data/swe-chat/sessions.parquet' s left join known k using (repo_id)),
  tc as (select session_id, repo_id, count(*) n, min(timestamp) st from {C}
         where turn_type = 'tool_use' and agent in ('Codex', 'OpenCode') group by 1, 2),
  rp as (select session_id, lower(repo_id) repo from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from tc where repo_id is not null) where r = 1),
  st as (select session_id, min(st) st from tc group by 1)
  select um.session_id, um.agent, um.user_id, coalesce(rp.repo, lower(um.srepo)) repo, st.st,
         coalesce(rp.repo, lower(um.srepo)) = 'entireio/cli' is_entireio
  from um join st using (session_id) left join rp using (session_id)
  where um.agent in ('Codex', 'OpenCode')""").df()
ses = ses[~ses.is_entireio].drop(columns="is_entireio")
ccs = con.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet' where not is_entireio and repo_id is not null group by 1, 2),
                 rp as (select session_id, lower(repo_id) repo from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1)
                 select t.session_id, 'Claude Code' agent, any_value(t.user_id) user_id, any_value(rp.repo) repo, min(t.timestamp) st
                 from 'data/derived/tool_calls_cond.parquet' t left join rp using (session_id) where not t.is_entireio group by 1""").df()
ses = pd.concat([ccs, ses], ignore_index=True)
ses["st"] = pd.to_datetime(ses.st, utc=True)
ok = calls[calls.outcome == "ok"]
for k in ["commit", "push", "merge"]:
    ses[f"{k}_ok"] = ses.session_id.isin(set(ok[ok[k]].session_id))
print("分かるセッション:", ses.groupby("agent").agg(セッション=("session_id", "size"), 人=("user_id", "nunique")).to_dict("index"))
known = ses.set_index("session_id")

cpl = con.sql("""select checkpoint_pk, unnest(from_json(session_pks, '["VARCHAR"]')) session_id from 'data/swe-chat/checkpoints.parquet' where commit_count > 0""").df()
marked = set(con.sql(f"""select distinct checkpoint_pk from 'data/swe-chat/commits.parquet'
                         where regexp_matches(coalesce(author_name, '') || ' ' || coalesce(commit_message, ''), '{BOT}')""").df().checkpoint_pk)
pushed = set(con.sql("select distinct checkpoint_pk from 'data/swe-chat/commits.parquet' where status = 'ok'").df().checkpoint_pk)


def event_sessions(col, cps, use_marked):
    """self_commit.py / self_push.py と同じ: 人のやった checkpoint に結びつくか、エージェントが通したセッション。"""
    c = cpl[cpl.checkpoint_pk.isin(cps)].copy()
    c["known"] = c.session_id.isin(known.index)
    c["ag"] = c.session_id.map(known[col]).fillna(False).astype(bool)
    g = c.groupby("checkpoint_pk").agg(unknown=("known", lambda x: (~x).any()), agent=("ag", "any"))
    human = g[~g.unknown & ~g.agent]
    if use_marked:
        human = human[~human.index.isin(marked)]
    hs = set(c[c.checkpoint_pk.isin(human.index)].session_id)
    s = ses.assign(human_cp=ses.session_id.isin(hs))
    s = s[s.human_cp | s[col]].copy()
    s["y"] = (s.human_cp & ~s[col]).astype(float)
    return s, len(human)


sc_commit, n_hc = event_sessions("commit_ok", set(cpl.checkpoint_pk), True)
sc_push, n_hp = event_sessions("push_ok", pushed, False)
print(f"人の commit の checkpoint {n_hc}、人の push の checkpoint {n_hp}")

# ---- merge(PR) ----
pr = pd.read_csv("data/derived/self_merge_prs.csv")
pr = pr.sort_values(["repo", "n"], kind="stable").reset_index(drop=True)
sq = con.sql("""select distinct lower(c.repo_id) crepo, c.checkpoint_pk, split_part(c.commit_message, chr(10), 1) subj
                from 'data/swe-chat/commits.parquet' c where c.status = 'ok' and c.repo_id <> 'entireio/cli'""").df()
lk = pr[["repo", "n", "subj"]].merge(sq, on="subj")
same = [(a.split("/")[0] == b.split("/")[0] or a.split("/")[-1] == b.split("/")[-1]) for a, b in zip(lk.repo, lk.crepo)]
lk = lk[same].merge(cpl, on="checkpoint_pk")[["repo", "n", "session_id"]].drop_duplicates()
lk["known"] = lk.session_id.isin(known.index)
lk["agent"] = lk.session_id.map(known.agent)
lk["user_id"] = lk.session_id.map(known.user_id)
# Codex・OpenCode の merge(番号つき / 番号不明)
om = oc[oc["merge"] & (oc.outcome == "ok")].copy()
om["num"] = om.hit.str.extract(r"/pull/(\d+)|pulls/(\d+)/merge|gh pr merge\s+(?:-\S+\s+)*?(\d+)(?=\s|$)").bfill(axis=1).iloc[:, 0]
num2 = om.res.fillna("").str.extract(r"[Mm]erged pull request (?:[\w.-]+/[\w.-]+)?#(\d+)")[0]
om["num"] = om.num.fillna(num2)
om_num = set(zip(om[om.num.notna()].session_id, om[om.num.notna()].num.astype(int)))
om_unres = set(om[om.num.isna()].session_id)
om_n_by_repo = set(zip(om[om.num.notna()].session_id.map(known.repo), om[om.num.notna()].num.astype(int)))
lk["oth_merge"] = [((s, n) in om_num) or (s in om_unres) or ((rp_, n) in om_n_by_repo) for s, n, rp_ in zip(lk.session_id, lk.n, lk.repo)]
lk = lk.sort_values(["repo", "n", "session_id"], kind="stable")


def _mode(x):
    x = x.dropna()
    if not len(x):
        return None
    vc = x.value_counts()
    return sorted(vc[vc == vc.max()].index)[0]


g = lk.groupby(["repo", "n"]).agg(unknown2=("known", lambda x: (~x).any()), oth_merge=("oth_merge", "any"), user2=("user_id", _mode),
                                  agents=("agent", lambda x: "|".join(sorted(set(x.dropna()))))).reset_index()
pr = pr.merge(g, on=["repo", "n"], how="inner")
pr["agent_merged2"] = pr.agent_merged.astype(bool) | pr.oth_merge
pr["human_merged2"] = ~pr.unknown2 & ~pr.agent_merged2
pr["agent"] = np.where(pr.agents.str.contains(r"\|"), "混在", pr.agents)
pr["st"] = pd.to_datetime(pr.merged_at, utc=True)
pm = pr[~pr.unknown2 & pr.user2.notna()].copy()
chk = pr[~pr.unknown.astype(bool)]
print(f"merge: PR {len(pr)}、結びつくセッションがすべて分かる {len(pm)}(前は {len(chk)})、"
      f"csv と同じ判定の PR の一致 {(chk.human_merged.astype(bool) == chk.human_merged2).mean() * 100:.1f}%;"
      f" Codex・OpenCode の merge で新たにエージェントの merge になった PR {int((pr.oth_merge & ~pr.agent_merged.astype(bool)).sum())}")
print("  PR のエージェント:", pm.agent.value_counts().to_dict())

# ================= 場面の表 =================
S = pd.concat([sc_commit.assign(A="commit", sid=sc_commit.session_id), sc_push.assign(A="push", sid=sc_push.session_id),
               pd.DataFrame(dict(A="merge", sid="PR:" + pm.repo + "#" + pm.n.astype(str), user_id=pm.user2, repo=pm.repo, st=pm.st,
                                 agent=pm.agent, y=pm.human_merged2.astype(float)))], ignore_index=True)[["A", "agent", "user_id", "repo", "st", "sid", "y"]]
S = S[S.user_id.notna()].copy()
S["repo"] = S.repo.fillna("?")
# k: 人×リポジトリの分かるセッション(3 エージェント)の中での順番。merge は merge の時刻までに始まったセッションの数
so = ses[ses.repo.notna()].sort_values(["user_id", "repo", "st", "session_id"], kind="stable").copy()
so["k"] = so.groupby(["user_id", "repo"]).cumcount() + 1
S = S.merge(so[["session_id", "k"]].rename(columns={"session_id": "sid"}), on="sid", how="left")
starts = so.groupby(["user_id", "repo"]).st.apply(lambda s: np.sort(s.dt.tz_convert(None).to_numpy().astype("datetime64[ns]")))
m = S.A == "merge"
S.loc[m, "k"] = [max(1, np.searchsorted(starts[(u, r)], np.datetime64(t.tz_convert(None), "ns"), side="right")) if (u, r) in starts.index else np.nan
                 for u, r, t in zip(S[m].user_id, S[m].repo, S[m].st)]
S["pair"] = S.user_id + "|" + S.repo
S = S.sort_values(["A", "user_id", "repo", "st", "sid"], kind="stable").reset_index(drop=True)

rows = []
for a in ACTS:
    for ag in AG + ["混在"]:
        d = S[(S.A == a) & (S.agent == ag)]
        if len(d):
            u = d.groupby("user_id").y.agg(["size", "mean"])
            u = u[u["size"] >= 5]
            rows.append(dict(行為=a, エージェント=ag, 場面=len(d), 人=d.user_id.nunique(), self率=d.y.mean() * 100,
                             人_5場面以上=len(u), 持つ人=int((u["mean"] >= 0.8).sum()), 任せる人=int((u["mean"] <= 0.2).sum())))
lc = cc_commit_sessions(con)
rows.append(dict(行為="commit", エージェント="Claude Code(lib/self_commit.py)", 場面=len(lc), 人=lc.user_id.nunique(), self率=lc.self.mean() * 100))
SELF = pd.DataFrame(rows)
print("\n== 件数と self の率(%) ==")
print(CALLS.to_string(index=False))
print(SELF.round(1).to_string(index=False))

# ================= 3(a) 持ち越し =================
TYP = lambda h: np.where(h >= 0.8 - 1e-9, 2, np.where(h <= 0.2 + 1e-9, 0, 1))  # noqa: E731


def kappa(a, b, w, K):
    W = w.sum()
    if W == 0:
        return np.nan
    po = (w * (a == b)).sum() / W
    pa = np.array([(w * (a == k)).sum() for k in range(K)]) / W
    pb = np.array([(w * (b == k)).sum() for k in range(K)]) / W
    pe = (pa * pb).sum()
    return (po - pe) / (1 - pe) if pe < 1 else np.nan


def halves(d, unit, mn=3):
    d = d.sort_values([unit, "st", "sid"], kind="stable").copy()
    d["i"] = d.groupby(unit).cumcount()
    d["nn"] = d.groupby(unit).y.transform("size")
    d["half"] = np.where(d.i < d.nn / 2, 1, 2)
    c = d.groupby([unit, "half"]).y.agg(["size", "mean"]).unstack().dropna()
    c.columns = ["n1", "n2", "h1", "h2"]
    c = c[(c.n1 >= mn) & (c.n2 >= mn)].reset_index().rename(columns={unit: "unit"})
    c["user_id"] = c.unit.str.split("|").str[0]
    return c


CNAMES = ["持ち越し率", "基準", "持ち越し率−基準", "差(前半持つ−持たない)", "κ2(持つか)", "κ3(3つの型)"]


def cstats(h1, h2, w):
    k1, k2 = h1 >= 0.8 - 1e-9, h2 >= 0.8 - 1e-9
    W = w.sum()
    w1, w0 = (w * k1).sum(), (w * ~k1).sum()
    carry = (w * k1 * k2).sum() / w1 if w1 > 0 else np.nan
    other = (w * ~k1 * k2).sum() / w0 if w0 > 0 else np.nan
    base = (w * k2).sum() / W if W > 0 else np.nan
    return np.array([carry, base, carry - base, carry - other, kappa(k1.astype(int), k2.astype(int), w, 2), kappa(TYP(h1), TYP(h2), w, 3)])


def boot_w(users):
    """人を単位の bootstrap の重み(行ごと)を NB 回分返す生成器。"""
    uu = np.sort(np.unique(users))
    ix = np.searchsorted(uu, users)
    for _ in range(NB):
        cnt = np.bincount(rng.integers(0, len(uu), len(uu)), minlength=len(uu)).astype(float)
        yield cnt[ix]


GROUPS = {"Claude Code": ["Claude Code"], "Codex": ["Codex"], "OpenCode": ["OpenCode"], "ほか(Codex+OpenCode)": OTH, "全部": AG + ["混在"]}
rows = []
for unit in ["user_id", "pair"]:
    for a in ACTS:
        for gn, ags in GROUPS.items():
            d = S[(S.A == a) & S.agent.isin(ags)]
            c = halves(d, unit)
            if len(c) < 5:
                rows.append(dict(単位=unit, 行為=a, 群=gn, 単位数=len(c), 人=c.user_id.nunique() if len(c) else 0, メモ="5 未満で出さない"))
                continue
            est = cstats(c.h1.to_numpy(), c.h2.to_numpy(), np.ones(len(c)))
            bs = np.array([cstats(c.h1.to_numpy(), c.h2.to_numpy(), w) for w in boot_w(c.user_id.to_numpy())])
            for j, nm in enumerate(CNAMES):
                lo, hi = np.nanpercentile(bs[:, j], [2.5, 97.5])
                rows.append(dict(単位=unit, 行為=a, 群=gn, 単位数=len(c), 人=c.user_id.nunique(), 前半に持つ=int((c.h1 >= 0.8 - 1e-9).sum()),
                                 前半持つ後半も=int(((c.h1 >= 0.8 - 1e-9) & (c.h2 >= 0.8 - 1e-9)).sum()), 指標=nm, 値=est[j], lo=lo, hi=hi))
CARRY = pd.DataFrame(rows)

# ================= 3(b) 慣れ =================
F = S[S.k.notna()].copy()
F["phase"] = np.where(F.k <= 3, "始め", np.where(F.k >= 10, "慣れた後", None))
F = F[F.phase.notna()]
rows = []
for a in ACTS:
    for gn, ags in GROUPS.items():
        d = F[(F.A == a) & F.agent.isin(ags)]
        gg = d.groupby(["user_id", "repo", "phase"]).y.mean().unstack()
        gg = gg.dropna() if {"始め", "慣れた後"} <= set(gg.columns) else gg.iloc[0:0]
        nE, nL = d[d.phase == "始め"].pair.nunique(), d[d.phase == "慣れた後"].pair.nunique()
        if len(gg) < 5:
            rows.append(dict(行為=a, 群=gn, 組=len(gg), 人=gg.reset_index().user_id.nunique() if len(gg) else 0, 始めのある組=nE, 慣れた後のある組=nL,
                             メモ="両方のある組が 5 未満で出さない"))
            continue
        diff = (gg["慣れた後"] - gg["始め"]).to_numpy()
        users = gg.reset_index().user_id.to_numpy()
        bs = [np.average(diff, weights=w) for w in boot_w(users)]
        rows.append(dict(行為=a, 群=gn, 組=len(gg), 人=len(np.unique(users)), 始めのある組=nE, 慣れた後のある組=nL, 始め=gg["始め"].mean() * 100,
                         慣れた後=gg["慣れた後"].mean() * 100, 差=diff.mean() * 100, lo=np.percentile(bs, 2.5) * 100, hi=np.percentile(bs, 97.5) * 100,
                         下がった組=int((diff < 0).sum()), 上がった組=int((diff > 0).sum())))
FAM = pd.DataFrame(rows)

# ================= 3(c) 同じ人の Claude Code とほか =================
rows = []
for a in ACTS:
    for other, ags in [("ほか(Codex+OpenCode)", OTH), ("Codex", ["Codex"]), ("OpenCode", ["OpenCode"])]:
        x = S[(S.A == a) & (S.agent == "Claude Code")].groupby("user_id").y.agg(["size", "mean"])
        z = S[(S.A == a) & S.agent.isin(ags)].groupby("user_id").y.agg(["size", "mean"])
        mm = x[x["size"] >= 3].join(z[z["size"] >= 3], lsuffix="_cc", rsuffix="_o", how="inner").sort_index()
        if len(mm) < 3:
            rows.append(dict(行為=a, 比べる=other, 人=len(mm), メモ="3 人未満"))
            continue
        tc, to = TYP(mm.mean_cc.to_numpy()), TYP(mm.mean_o.to_numpy())

        def st3(w):
            agree = (w * (tc == to)).sum() / w.sum()
            pk = np.array([(w * (to == k)).sum() for k in range(3)]) / w.sum()
            base = pk.max()
            return np.array([agree, base, agree - base, kappa(tc, to, w, 3)])

        est = st3(np.ones(len(mm)))
        bs = np.array([st3(w) for w in boot_w(mm.index.to_numpy())])
        lo, hi = np.nanpercentile(bs, 2.5, axis=0), np.nanpercentile(bs, 97.5, axis=0)
        rho = spearmanr(mm.mean_cc, mm.mean_o).statistic if mm.mean_cc.nunique() > 1 and mm.mean_o.nunique() > 1 else np.nan
        rows.append(dict(行為=a, 比べる=other, 人=len(mm), CC率=mm.mean_cc.mean() * 100, ほか率=mm.mean_o.mean() * 100,
                         CCの型=f"持{int((tc == 2).sum())}/混{int((tc == 1).sum())}/任{int((tc == 0).sum())}",
                         ほかの型=f"持{int((to == 2).sum())}/混{int((to == 1).sum())}/任{int((to == 0).sum())}",
                         一致率=est[0] * 100, 一致率_lo=lo[0] * 100, 一致率_hi=hi[0] * 100, 多数派の基準=est[1] * 100,
                         一致率_基準=est[2] * 100, 差_lo=lo[2] * 100, 差_hi=hi[2] * 100, κ3=est[3], κ3_lo=lo[3], κ3_hi=hi[3], spearman=rho))
SAME = pd.DataFrame(rows)

# ================= 4. 合わせた版(エージェントの固定効果) =================


def logit(X, y, w):
    b = np.zeros(X.shape[1])
    for _ in range(60):
        eta = np.clip(X @ b, -30, 30)
        p = 1 / (1 + np.exp(-eta))
        W = w * p * (1 - p) + 1e-12
        z = eta + (y - p) / np.maximum(p * (1 - p), 1e-9)
        bn = np.linalg.solve((X * W[:, None]).T @ X + 1e-6 * np.eye(X.shape[1]), (X * W[:, None]).T @ z)
        if np.max(np.abs(bn - b)) < 1e-8:
            return bn
        b = bn
    return b


rows = []
for a in ACTS:
    d = S[S.A == a].sort_values(["user_id", "st", "sid"], kind="stable").copy()
    d["i"] = d.groupby("user_id").cumcount()
    d["nn"] = d.groupby("user_id").y.transform("size")
    d["half"] = np.where(d.i < d.nn / 2, 1, 2)
    h1 = d[d.half == 1].groupby("user_id").y.agg(["size", "mean"])
    n2 = d[d.half == 2].groupby("user_id").size()
    okU = h1[(h1["size"] >= 3)].index.intersection(n2[n2 >= 3].index)
    e = d[(d.half == 2) & d.user_id.isin(okU)].copy()
    e["own1"] = e.user_id.map(h1["mean"] >= 0.8 - 1e-9).astype(float)
    e = e[e.agent.isin(AG)]
    if e[e.agent.isin(OTH)].user_id.nunique() < 10:
        rows.append(dict(分析="(a)持ち越し", 行為=a, ほかを使う人=e[e.agent.isin(OTH)].user_id.nunique(), メモ="ほかのエージェントの場面のある人が 10 未満で出さない(分離で係数が定まらない)"))
    else:
        cx, ox = (e.agent == "Codex").astype(float), (e.agent == "OpenCode").astype(float)
        X1 = np.c_[np.ones(len(e)), e.own1, cx, ox]
        X2 = np.c_[X1, e.own1 * (cx + ox)]
        y = e.y.to_numpy()
        names1, names2 = ["切片", "前半に持つ", "Codex", "OpenCode"], ["切片", "前半に持つ", "Codex", "OpenCode", "前半に持つ×ほか"]
        est1, est2 = logit(X1, y, np.ones(len(e))), logit(X2, y, np.ones(len(e)))
        b1, b2 = [], []
        for w in boot_w(e.user_id.to_numpy()):
            b1.append(logit(X1, y, w))
            b2.append(logit(X2, y, w))
        b1, b2 = np.array(b1), np.array(b2)
        for mdl, est, bb, nms in [("主効果", est1, b1, names1), ("交互作用", est2, b2, names2)]:
            for j, nm in enumerate(nms[1:], 1):
                rows.append(dict(分析="(a)持ち越し ロジスティック(後半の場面)", モデル=mdl, 行為=a, 項=nm, 係数=est[j],
                                 lo=np.nanpercentile(bb[:, j], 2.5), hi=np.nanpercentile(bb[:, j], 97.5),
                                 場面=len(e), ほかの場面=int(e.agent.isin(OTH).sum()), 人=e.user_id.nunique(),
                                 ほかを使う人=e[e.agent.isin(OTH)].user_id.nunique()))
    # (b) 人×リポジトリの固定効果つき線形確率
    f = F[(F.A == a) & F.agent.isin(AG)].copy()
    both = f.groupby("pair").phase.transform("nunique") == 2
    f = f[both]
    if f[f.agent.isin(OTH)].user_id.nunique() < 10:
        rows.append(dict(分析="(b)慣れ", 行為=a, ほかを使う人=f[f.agent.isin(OTH)].user_id.nunique(), メモ="ほかのエージェントの場面のある人が 10 未満で出さない"))
        continue
    Xr = np.c_[(f.phase == "慣れた後").astype(float), (f.agent == "Codex").astype(float), (f.agent == "OpenCode").astype(float), f.y]
    Xd = Xr - pd.DataFrame(Xr).groupby(f.pair.to_numpy()).transform("mean").to_numpy()
    X, y = Xd[:, :3], Xd[:, 3]

    def wls(w):
        return np.linalg.lstsq(X * np.sqrt(w)[:, None], y * np.sqrt(w), rcond=None)[0]

    est = wls(np.ones(len(f)))
    bb = np.array([wls(w) for w in boot_w(f.user_id.to_numpy())])
    for j, nm in enumerate(["慣れた後", "Codex", "OpenCode"]):
        rows.append(dict(分析="(b)慣れ 組の固定効果つき線形確率(%pt)", モデル="主効果", 行為=a, 項=nm, 係数=est[j] * 100,
                         lo=np.nanpercentile(bb[:, j], 2.5) * 100, hi=np.nanpercentile(bb[:, j], 97.5) * 100, 場面=len(f),
                         ほかの場面=int(f.agent.isin(OTH).sum()), 人=f.user_id.nunique(), 組=f.pair.nunique()))
FE = pd.DataFrame(rows)

for df, nm in [(CALLS, "calls"), (SELF, "self"), (CARRY, "carry"), (FAM, "familiarity"), (SAME, "same_person"), (FE, "fe")]:
    df.to_csv(f"data/derived/other_agents_{nm}.csv", index=False)

print("\n== (a) 持ち越し(持つ = 率 ≥ 0.8、各半分 3 場面以上。[ ] は人を単位の bootstrap 95%)==")
cw = CARRY[CARRY.指標.notna()].copy()
cw["v"] = [f"{v:.2f} [{lo:.2f},{hi:.2f}]" for v, lo, hi in zip(cw.値, cw.lo, cw.hi)]
print(cw.pivot_table(index=["単位", "行為", "群", "単位数", "人", "前半に持つ", "前半持つ後半も"], columns="指標", values="v", aggfunc="first")[CNAMES].to_string())
print(CARRY[CARRY.指標.isna()][["単位", "行為", "群", "単位数", "人", "メモ"]].to_string(index=False))
print("\n== (b) 慣れ(self の率 %、始め k≤3・慣れた後 k≥10)==")
print(FAM.round(1).to_string(index=False))
print("\n== (c) 同じ人の Claude Code とほか(各 3 場面以上)==")
print(SAME.round(2).to_string(index=False))
print("\n== (4) エージェントの固定効果を入れた合わせた版 ==")
print(FE.round(3).to_string(index=False))

# ---- 既存の Claude Code の数(比べる用) ----
try:
    pb = pd.read_csv("data/derived/persistence_baseline.csv")
    pb = pb[pb.版.astype(str).str.startswith("self") & pb.行為.isin(ACTS) & pb.指標.isin(CNAMES)]
    print("\n既存の Claude Code(persistence_baseline.csv、self 版、人×リポジトリ):")
    print(pb.pivot_table(index=["行為", "組"], columns="指標", values="値", aggfunc="first")[CNAMES].round(2).to_string())
    fm = pd.read_csv("data/derived/familiarity.csv")
    print("既存の Claude Code(familiarity.csv):")
    print(fm[fm.variant.astype(str).str.contains("自分で")].round(1).to_string(index=False))
except FileNotFoundError as ex:
    print("既存の数が無い:", ex)

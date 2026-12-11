"""PPP2: PR の作成・merge、公開(deploy/publish)を「人が自分でやった」跡が手元のデータにあるか。

やったこと
  1. エージェントが PR を作った/merge した記録を全セッション(entireio を除く)から集める
     - conversations の tool_use(Bash の command)に `gh pr create` / `gh pr merge` / `gh api .../pulls/N/merge`、
       MCP の *create_pull_request / *merge_pull_request / enable_pr_auto_merge。tool_result と tool_call_id で結ぶ。
     - PR 番号: create は結果の URL(github.com/O/R/pull/N)、MCP は結果の URL か入力の pullNumber。
       merge はコマンドの番号/URL(--repo があればそのリポジトリ。「2>&1」の 2 は拾わない)、無ければ結果の「merged pull request O/R#N」、
       「gh pr create … && gh pr merge」なら同じ結果に出た作成 URL の番号。
     - リポジトリはセッションの repo_id(sessions)を使い、改名・移管・fork をまとめる(セッション・会話・結びつく checkpoint の repo_id の組のうち、
       持ち主か名前が同じものだけ。entireio/* は使わない)。
       番号が取れない merge はセッションに「番号不明の merge」の印を付ける(後で保守的に「エージェントの merge」側に倒す)。
     - 結果が拒否(The user doesn't want to proceed / Permission ... denied)の merge は「止められた merge」として別に数える。
  2. GitHub の squash merge の commit を拾う: commits.status='ok' で 1 行目が「… (#N)」で終わるもの
     (「Merge pull request #N」の merge commit は commits 表に 0 件。trailer が付かず checkpoint に結びつかないため)。
     bot・エージェントの印(lib/self_commit.BOT)が author 名か 1 行目にある commit は除く
     (本文は見ない: squash の本文には枝の commit の Co-Authored-By: Claude がそのまま入るため。本文まで見ると 2256/3153 が落ちる)。
     1 行目全体がエージェントの git commit を含むコマンドに出てくるもの(エージェントが「(#N)」付きで自分で commit した)も除く。
  3. squash した PR (repo, N) ごとに、checkpoint の session_pks で結びつくセッションを見て
       unknown = 結びつくセッションが 1 つでもツール呼び出しの表(tool_calls_cond)に無い
       agent_merged = (repo, N) をどこかのセッションのエージェントが merge した(止められたものは除く)、
                      または結びつくセッションに「番号不明の merge」がある
       human_merged = unknown でも agent_merged でもない
       human_merged_strict = そのうち (#N) が PR だと手元で確かめられるもの(エージェントが作った/merge しようとした、
                      または結びつくセッションの文に pull/N・PR #N・pull request #N が出る)。issue 番号を (#N) に書いた commit を除くため。
     PR 作成も同様(agent_created = どこかのセッションのエージェントが (repo, N) を作った)。
     merge の時刻(commit_date)が結びつくセッションの最初〜最後の記録の間か後かも付ける。
  4. セッションごと(self_commit と同じ形): merge が起きた = human_merged の PR に結びつく か エージェントの merge が通った。
     self = human_merged の PR に結びつき、そのセッションのエージェントの merge が 0。
     人ごと(merge が起きたセッション 5 以上)に self の割合 → ほぼ自分で(80% 以上)/ 混ぜる / ほぼ任せる(20% 以下)。
     commit(lib/self_commit.sessions)・push(analyses/humanmd/self_push.py と同じ判定をここで再計算)を自分で持つ人との重なり。
  5. 人の発言の手がかり: user_prompt(500 文字以下)で「I merged / PR merged / マージしました」「I opened a PR」「I deployed / released / デプロイしました」。
  6. 確かめ: 人の merge とした PR の例(40 件、random_state=0)、PR ごとに「merge を人に渡す言い方」「人が merge したと言う」「セッション中に merge」の割合を
     人の merge / エージェントの merge で比べる、エージェントの merge が作業セッションの外で行われた割合、チームのリポジトリの割合、
     人が「merge した」と言ったセッションの判定との一致。

使うデータ(行数は実行時に表示)
  data/swe-chat/conversations.parquet(tool_use / tool_result / user_prompt: session_id, tool_call_id, tool_name, command, tool_input_json, content, timestamp)
  data/swe-chat/commits.parquet(status, commit_message, author_name, commit_date, checkpoint_pk, repo_id)
  data/swe-chat/checkpoints.parquet(checkpoint_pk, session_pks, commit_count)
  data/swe-chat/sessions.parquet(session_id, repo_id)、repositories.parquet(repo_id, num_contributors_in_dataset)
  data/derived/tool_calls_cond.parquet(session_id, user_id, action, outcome, command, timestamp, is_entireio)— pipeline の生成物(run_all.sh)
  lib/self_commit.py(commit を自分でする判定)

出力
  data/derived/self_merge.csv          人ごとの型(merge)と人数・重なりの表
  data/derived/self_merge_prs.csv      squash した PR ごとの判定
  data/derived/self_merge_examples.csv 人の merge とした PR の例(確かめ用)
  data/derived/self_merge_prompts.csv  人の発言の手がかりの当たり
  data/derived/self_merge_validation.csv 確かめ(PR ごとの手がかりの割合)

再現手順(リポジトリ直下で)
  前提: data/swe-chat/*.parquet(SWE-chat)、data/derived/tool_calls_cond.parquet(pipeline で生成済み)
  docker compose run --rm -T app python analyses/humanmd/self_merge.py
  乱数は例の抜き出しのみ(random_state=0)。所要 10 分ほど(conversations を数回読む)。

結果(2026-12-03 実行)
  エージェントの PR 作成 4879・merge 2636(番号つき)。squash commit 3153 → PR 2610、結びつくセッションがすべて分かる 1999:
  エージェントの merge 1224、人の merge 775(38.8%、厳しめ 517)、人の作成 439。人の merge 775 の 63% は作業セッション終了後 24 時間内。
  merge が起きたセッション 1462(165 人)、人の merge 61.2%。5 セッション以上の 57 人: ほぼ自分で 25 / 混ぜる 16 / ほぼ任せる 16
  (厳しめ 49 人: 18 / 15 / 16)。前半ほぼ自分での 23 人中 20 人が後半も 80% 以上。commit・push を自分で持つ人との重なりは 2・3 人。
  人の発言: 「merge した」262 発言・173 セッション・47 人(目視の精度 約 85%)、deploy/publish 40 発言(約 50%)、PR 作成 5 発言(2/5)。
"""
import re
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from self_commit import BOT, sessions as commit_sessions  # noqa: E402

pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 200)
con = duckdb.connect()
CONV = "'data/swe-chat/conversations.parquet'"
TC = "'data/derived/tool_calls_cond.parquet'"

# ---------- 1. エージェントの PR 作成・merge ----------
ev = con.sql(f"""
  select u.session_id, lower(coalesce(ss.repo_id, u.repo_id)) repo, lower(u.repo_id) conv_repo, u.tool_name, u.command, u.tool_input_json, u.timestamp, r.content res
  from {CONV} u left join {CONV} r on u.session_id = r.session_id and u.tool_call_id = r.tool_call_id and r.turn_type = 'tool_result'
       left join 'data/swe-chat/sessions.parquet' ss on u.session_id = ss.session_id
  where u.turn_type = 'tool_use' and u.repo_id <> 'entireio/cli'
    and (regexp_matches(coalesce(u.command, ''), 'gh pr (merge|create)|pulls/[0-9]+/merge')
         or regexp_matches(u.tool_name, '(create|merge)_pull_request|enable_pr_auto_merge'))""").df()
print(f"PR を作る・merge するエージェントの呼び出し {len(ev)}(セッション {ev.session_id.nunique()})")
REJ = re.compile(r"doesn't want to proceed|Permission for this action was denied|was rejected|denied by", re.I)
URL = re.compile(r"github\.com/([\w.-]+/[\w.-]+)/pull/(\d+)", re.I)
MERGED_RES = re.compile(r"(?:merged|Merged) pull request (?:([\w.-]+/[\w.-]+))?#(\d+)")
rows = []  # (session, kind, repo, n, rejected)
unres = set()
for e in ev.itertuples():
    res = e.res if isinstance(e.res, str) else ""
    rej = bool(REJ.search(res[:400]))
    cmd = e.command if isinstance(e.command, str) else ""
    if isinstance(e.tool_name, str) and ("pull_request" in e.tool_name or e.tool_name.endswith("enable_pr_auto_merge")):
        kind = "merge" if ("merge" in e.tool_name) else "create"
        j = e.tool_input_json if isinstance(e.tool_input_json, str) else ""
        o = re.search(r'"owner":\s*"([^"]+)"', j)
        rp = re.search(r'"repo":\s*"([^"]+)"', j)
        repo = f"{o.group(1)}/{rp.group(1)}".lower() if o and rp else e.repo
        n = re.search(r'"(?:pullNumber|pull_number|number)":\s*"?(\d+)', j)
        nums = [int(n.group(1))] if n else [int(m.group(2)) for m in URL.finditer(res)][:1]
        if not nums and kind == "merge":
            unres.add(e.session_id)
        rows += [(e.session_id, kind, repo, x, rej) for x in nums]
        continue
    for kind in ("create", "merge"):
        segs = re.findall(rf"gh pr {kind}[^\n;&|]*", cmd) if kind == "create" else re.findall(r"gh pr merge[^\n;&|]*|pulls/\d+/merge", cmd)
        for sgm in segs:
            rm = re.search(r"--repo[ =]([\w.-]+/[\w.-]+)|-R ([\w.-]+/[\w.-]+)", sgm)
            repo = (rm.group(1) or rm.group(2)).lower() if rm else e.repo
            if kind == "create":
                nums = [(m.group(1).lower(), int(m.group(2))) for m in URL.finditer(res) if "/pull/new/" not in m.group(0)]
                rows += [(e.session_id, "create", r_, n_, rej) for r_, n_ in nums[:3]]
                continue
            # 番号は「gh pr merge [オプション] N」の N(「2>&1」の 2 を拾わないよう、後ろが空白か行末のものだけ)
            m = re.search(r"/pull/(\d+)|pulls/(\d+)/merge|gh pr merge\s+(?:-\S+\s+)*?(\d+)(?=\s|$)", sgm)
            if m:
                um = URL.search(sgm)
                rows.append((e.session_id, "merge", um.group(1).lower() if um else repo, int(m.group(1) or m.group(2) or m.group(3)), rej))
            else:
                got = [(m2.group(1).lower() if m2.group(1) else repo, int(m2.group(2))) for m2 in MERGED_RES.finditer(res)]
                if not got and "gh pr create" in cmd:  # 「gh pr create … && gh pr merge」: 作った PR をそのまま merge
                    got = [(m2.group(1).lower(), int(m2.group(2))) for m2 in URL.finditer(res) if "/pull/new/" not in m2.group(0)][:1]
                if got:
                    rows += [(e.session_id, "merge", r_, n_, rej) for r_, n_ in got]
                elif not rej:
                    unres.add(e.session_id)
ag = pd.DataFrame(rows, columns=["session_id", "kind", "repo", "n", "rejected"]).drop_duplicates()
# リポジトリ名の付け替え(改名・移管)をまとめる: セッションの repo_id、会話の repo_id、結びつく checkpoint・commit の repo_id を同じものとみなす
parent = {}


def find(x):
    parent.setdefault(x, x)
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


def union(a, b):
    # entireio/* は多くのリポジトリのセッションとつながり、無関係なリポジトリを 1 つにまとめてしまうので使わない
    # 改名・移管・fork に限るため、持ち主か名前が同じ組だけまとめる(違うと無関係なリポジトリが 1 つにまとまってしまう)
    if isinstance(a, str) and isinstance(b, str) and not a.startswith("entireio/") and not b.startswith("entireio/") \
            and "/" in a and "/" in b and (a.split("/")[0] == b.split("/")[0] or a.split("/")[1] == b.split("/")[1]):
        parent[find(a)] = find(b)


for a, b in ev[["repo", "conv_repo"]].drop_duplicates().itertuples(index=False):
    union(a, b)
for a, b in con.sql("""select distinct lower(s.repo_id), lower(c.repo_id) from 'data/swe-chat/checkpoints.parquet' c,
                        unnest(from_json(c.session_pks, '["VARCHAR"]')) u(sid) join 'data/swe-chat/sessions.parquet' s on s.session_id = u.sid
                        where s.repo_id is not null""").fetchall():
    union(a, b)
# 2026-12-04: 組の代表の名前を、まとめた順(SQL の結果の順で変わる)ではなく、組の中で名前の順に最初のものに固定する
_members = {}
for _r in list(parent):
    _members.setdefault(find(_r), []).append(_r)
CANON = {root: min(ms) for root, ms in _members.items()}


def canon(x):
    return CANON.get(find(x), x)


ag["repo"] = ag.repo.map(canon)
grp = pd.Series({r: find(r) for r in list(parent)}).reset_index().groupby(0)["index"].apply(sorted)
print(f"リポジトリ名をまとめた組 {int((grp.str.len() > 1).sum())}(最大 {grp.str.len().max()} 個): {grp[grp.str.len() > 2].head(5).tolist()}")
print(f"番号の取れたエージェントの PR 作成 {int((ag.kind == 'create').sum())}、merge {int((ag.kind == 'merge').sum())}(うち止められた {int(((ag.kind == 'merge') & ag.rejected).sum())})、番号不明の merge があるセッション {len(unres)}")
agent_created = set(map(tuple, ag[(ag.kind == "create") & ~ag.rejected][["repo", "n"]].values))
agent_merged = set(map(tuple, ag[(ag.kind == "merge") & ~ag.rejected][["repo", "n"]].values))
agent_merge_rejected = set(map(tuple, ag[(ag.kind == "merge") & ag.rejected][["repo", "n"]].values)) - agent_merged
merge_sess_ok = set(ag[(ag.kind == "merge") & ~ag.rejected].session_id) | unres

# ---------- 2. squash merge の commit ----------
cm = con.sql(f"""select distinct c.commit_sha, lower(c.repo_id) repo, c.checkpoint_pk, c.commit_date, c.author_name,
                        split_part(c.commit_message, chr(10), 1) subj,
                        regexp_matches(coalesce(c.author_name, '') || ' ' || split_part(c.commit_message, chr(10), 1), '{BOT}') marked
                 from 'data/swe-chat/commits.parquet' c where c.status = 'ok' and c.repo_id <> 'entireio/cli'""").df()
print(f"GitHub で見つかる commit(checkpoint との組){len(cm)}、commit {cm.commit_sha.nunique()}")
cm["repo"] = cm.repo.map(canon)
cm["n"] = cm.subj.str.extract(r"\(#(\d+)\)\s*$")[0]
sq = cm[cm.n.notna()].copy()
sq["n"] = sq.n.astype(int)
print(f"1 行目が (#N) で終わる commit {sq.commit_sha.nunique()}(PR {sq[['repo', 'n']].drop_duplicates().shape[0]}、リポジトリ {sq.repo.nunique()})、うち bot・エージェントの印 {sq[sq.marked].commit_sha.nunique()}")
agent_commit_cmds = con.sql(f"select session_id, command from {TC} where not is_entireio and regexp_matches(coalesce(command, ''), 'git commit') and regexp_matches(coalesce(command, ''), '\\(#[0-9]+\\)')").df()
self_typed = {s for s in sq.subj.unique() if agent_commit_cmds.command.str.contains(s, regex=False).any()} if len(agent_commit_cmds) else set()
print(f"1 行目がエージェントのコマンド(git commit など)に出てくる(自分で (#N) を付けた){len(self_typed)} 件 → 除く")
sq = sq[~sq.marked & ~sq.subj.isin(self_typed)]

s = con.sql(f"""select session_id, any_value(user_id) user_id, lower(any_value(repo_id)) repo, min(timestamp) st, max(timestamp) en,
                      sum((action = 'git_commit' and outcome = 'ok')::int) commit_ok, sum((action = 'git_push' and outcome = 'ok')::int) push_ok
               from {TC} where not is_entireio group by 1""").df()
cp = con.sql("""select checkpoint_pk, unnest(from_json(session_pks, '["VARCHAR"]')) session_id from 'data/swe-chat/checkpoints.parquet' where commit_count > 0""").df()
link = sq[["repo", "n", "checkpoint_pk", "commit_date", "subj", "author_name"]].merge(cp, on="checkpoint_pk")
link = link.merge(s[["session_id", "st", "en", "user_id"]], on="session_id", how="left")  # 2026-12-04: user_id も持たせる(人ごとの merge の持ち越し用)
link["known"] = link.st.notna()
link["unres_merge"] = link.session_id.isin(unres)
link["ag_merge_sess"] = link.session_id.isin(merge_sess_ok)
link = link.sort_values(["repo", "n", "commit_date", "subj", "author_name", "session_id"], kind="stable")  # 2026-12-04: "first" を決まった順に
pr = link.groupby(["repo", "n"]).agg(subj=("subj", "first"), author=("author_name", "first"), merged_at=("commit_date", "max"),
                                    sessions=("session_id", "nunique"), unknown=("known", lambda x: (~x).any()),
                                    unres=("unres_merge", "any"), st=("st", "min"), en=("en", "max"),
                                    user_id=("user_id", lambda x: x.dropna().mode().iloc[0] if x.notna().any() else None)).reset_index()
pr["agent_merged"] = pd.Series([(r, n) in agent_merged for r, n in zip(pr.repo, pr.n)], index=pr.index) | pr.unres
pr["merge_rejected"] = [(r, n) in agent_merge_rejected for r, n in zip(pr.repo, pr.n)]
pr["agent_created"] = [(r, n) in agent_created for r, n in zip(pr.repo, pr.n)]
pr["human_merged"] = ~pr.unknown & ~pr.agent_merged
# 厳しめ: (#N) が PR だと手元で確かめられるもの(エージェントが作った/merge しようとした、または結びつくセッションの文に pull/N・PR #N・pull request #N が出る)
lsid = link[["session_id"]].drop_duplicates()
con.register("lsid", lsid)
ment = con.sql(f"""select distinct session_id, cast(unnest(regexp_extract_all(content, '(?i)(?:pull/|\\bPR\\s*#?|pull request\\s*#?)([0-9]+)', 1)) as int) n
                    from {CONV} where session_id in (select session_id from lsid) and content is not null""").df()
mset = set(map(tuple, link.merge(ment, on=["session_id", "n"])[["repo", "n"]].values))
pr["confirmed_pr"] = pd.Series([(r, n) in mset for r, n in zip(pr.repo, pr.n)], index=pr.index) | pr.agent_created | pr.merge_rejected | pr.agent_merged
pr["human_merged_strict"] = pr.human_merged & pr.confirmed_pr
pr["human_created"] = ~pr.unknown & ~pr.agent_created
pr["timing"] = pd.cut((pd.to_datetime(pr.merged_at, utc=True) - pd.to_datetime(pr.en, utc=True)).dt.total_seconds() / 3600,
                      [-1e9, 0, 24, 1e9], labels=["セッション中", "終了後24時間内", "それ以降"])
pr.to_csv("data/derived/self_merge_prs.csv", index=False)
k = pr[~pr.unknown]
print(f"\nsquash した PR {len(pr)}、結びつくセッションがすべて分かる {len(k)}")
print(f"  エージェントが merge {int(k.agent_merged.sum())}(うち番号不明の merge で倒した {int((k.unres & ~k[['repo', 'n']].apply(tuple, axis=1).isin(agent_merged)).sum())})、人が merge {int(k.human_merged.sum())}({k.human_merged.mean() * 100:.1f}%)")
print(f"  エージェントが作成 {int(k.agent_created.sum())}、人が作成 {int(k.human_created.sum())}({k.human_created.mean() * 100:.1f}%)")
print(f"  人が merge のうちエージェントが作った PR {int((k.human_merged & k.agent_created).sum())}、エージェントの merge が止められた PR {int((k.human_merged & k.merge_rejected).sum())}")
print(f"  厳しめ(PR だと確かめられる)の人の merge {int(k.human_merged_strict.sum())}、確かめられない {int((k.human_merged & ~k.confirmed_pr).sum())}")
print("  人が merge の時刻(結びつくセッションの最後の記録との差):", k[k.human_merged].timing.value_counts().to_dict())
print("  エージェントが merge の時刻:", k[k.agent_merged].timing.value_counts().to_dict())

# ---------- 4. セッション・人ごと ----------
def merge_sessions(mask):
    hs = set(link[link.set_index(["repo", "n"]).index.isin(pr[mask].set_index(["repo", "n"]).index)].session_id)
    x = s.assign(human_pr=s.session_id.isin(hs), agent_merge=s.session_id.isin(merge_sess_ok))
    x = x[x.human_pr | x.agent_merge].copy()
    x["self"] = x.human_pr & ~x.agent_merge
    return x


ms = merge_sessions(pr.human_merged)
print(f"\nmerge が起きたセッション {len(ms)}(人 {ms.user_id.nunique()})、うち人が merge {ms.self.mean() * 100:.1f}%")


def types(df, col="self", nmin=5):
    u = df.groupby("user_id").agg(n=(col, "size"), h=(col, "mean"))
    u = u[u.n >= nmin]
    u["型"] = pd.cut(u.h, [-0.01, 0.2, 0.8, 1.0], labels=["ほぼ任せる", "混ぜる", "ほぼ自分で"])
    return u


um = types(ms)
print(f"merge が起きたセッション 5 以上の人 {len(um)}:", um.型.value_counts().to_dict())
ms2 = merge_sessions(pr.human_merged_strict)
um2 = types(ms2)
print(f"厳しめ: merge が起きたセッション {len(ms2)}、人が merge {ms2.self.mean() * 100:.1f}%、5 以上の人 {len(um2)}:", um2.型.value_counts().to_dict())
# 前半・後半で型が保たれるか
x = ms.sort_values(["user_id", "st"]).copy()
x["i"] = x.groupby("user_id").cumcount()
x["half"] = x.i >= x.groupby("user_id").user_id.transform("size") / 2
ph = x.groupby(["user_id", "half"]).agg(n=("self", "size"), h=("self", "mean")).unstack()
ph = ph[(ph[("n", False)] >= 3) & (ph[("n", True)] >= 3)]
pre = ph[("h", False)] >= 0.8
print(f"前半で merge を「ほぼ自分で」の {int(pre.sum())} 人のうち、後半も 80% 以上 {int((pre & (ph[('h', True)] >= 0.8)).sum())} 人(後半の平均 {ph[pre][('h', True)].mean() * 100:.0f}%、ほかの {int((~pre).sum())} 人 {ph[~pre][('h', True)].mean() * 100:.0f}%)")
# 同じ人で、エージェントがその人のリポジトリで merge したことがあるか(merge を任せることがある人か)
# commit・push を自分で持つ人
sc = types(commit_sessions(con))
pushed = set(con.sql("select distinct checkpoint_pk from 'data/swe-chat/commits.parquet' where status = 'ok'").df().checkpoint_pk)
pcp = cp[cp.checkpoint_pk.isin(pushed)].merge(s[["session_id", "push_ok"]], on="session_id", how="left")
g = pcp.groupby("checkpoint_pk").agg(unknown=("push_ok", lambda x: x.isna().any()), agent=("push_ok", lambda x: (x.fillna(0) > 0).any()))
phs = set(pcp[pcp.checkpoint_pk.isin(g[~g.unknown & ~g.agent].index)].session_id)
ps = s[s.session_id.isin(phs) | (s.push_ok > 0)].copy()
ps["self"] = ps.session_id.isin(phs) & (ps.push_ok == 0)
up = types(ps)
mk, ck, pk = set(um[um.h >= 0.8].index), set(sc[sc.h >= 0.8].index), set(up[up.h >= 0.8].index)
out = []
for name, other, base in [("commit", ck, sc), ("push", pk, up)]:
    both = set(um.index) & set(base.index)
    out.append(dict(比べる相手=name, 両方判定できる人=len(both), merge_ほぼ自分で=len(mk & both), 相手_ほぼ自分で=len(other & both), 両方_ほぼ自分で=len(mk & other & both)))
ov = pd.DataFrame(out)
print(ov.to_string(index=False))
print(f"merge だけで新しく増える「ほぼ自分で」の人(commit・push のどちらも持たない){len(mk - ck - pk)}")
tab = um.groupby("型", observed=True).agg(人数=("h", "size"), セッション=("n", "sum"), 自分での平均=("h", "mean")).reset_index()
tab["区分"] = "merge の型"
ov["区分"] = "重なり"
pd.concat([tab, ov]).to_csv("data/derived/self_merge.csv", index=False)

# 確かめ: 人の merge とした PR の、結びつくセッションの最後のほうの発言と PR の状態を見た結果
ex = pr[pr.human_merged].sample(min(40, int(pr.human_merged.sum())), random_state=0)
exl = link.merge(ex[["repo", "n"]], on=["repo", "n"])
sid = tuple(exl.session_id.unique())
tail = con.sql(f"""select session_id, turn_type, timestamp, content from {CONV}
                   where session_id in {sid} and turn_type in ('user_prompt', 'assistant_response', 'tool_result')
                     and (turn_type <> 'tool_result' or regexp_matches(content, '(?i)merged|MERGED|pull/[0-9]+'))""").df()
tail = tail.sort_values("timestamp")
recs = []
for r in ex.itertuples():
    ss = set(exl[(exl.repo == r.repo) & (exl.n == r.n)].session_id)
    t = tail[tail.session_id.isin(ss)]
    mention = t[t.content.str.contains(rf"#{r.n}\b|/pull/{r.n}\b", regex=True, na=False)]
    last_u = t[t.turn_type == "user_prompt"].content.tail(2).str.replace("\n", " ").str[:200].tolist()
    last_a = t[t.turn_type == "assistant_response"].content.tail(1).str.replace("\n", " ").str[-300:].tolist()
    recs.append(dict(repo=r.repo, n=r.n, subj=r.subj, timing=r.timing, agent_created=r.agent_created, strict=r.human_merged_strict, sessions=r.sessions,
                     mentions_pr=len(mention), last_mention=(mention.content.tail(1).str.replace("\n", " ").str[:300].tolist() or [""])[0],
                     last_user=" || ".join(last_u), last_agent=(last_a or [""])[0]))
pd.DataFrame(recs).to_csv("data/derived/self_merge_examples.csv", index=False)

# ---------- 5. 人の発言の手がかり ----------
sess_user = s.set_index("session_id").user_id
p = con.sql(f"""select session_id, timestamp, content from {CONV}
                where turn_type = 'user_prompt' and repo_id <> 'entireio/cli' and length(content) <= 500""").df()
PAT = {
    "merge": r"(?i)\b(?:i|we)(?:'ve| have)? (?:just |already |now )?(?:squash[- ])?merged\b|^\W*(?:ok\W*|okay\W*|done\W*|great\W*)?(?:the |that |this )?(?:pr|pull request)(?: #?\d+)? (?:is |was |has been |got )?merged|\bmerged (?:the|that|your) (?:pr|pull request)|マージ(?:しました|した|しておきました|しといた|済みです|完了)",
    "create": r"(?i)\b(?:i|we)(?:'ve| have)? (?:just |already )?(?:opened|created|made|raised|submitted) (?:a |the |an )?(?:pr|pull request)\b|(?:PR|プルリク(?:エスト)?)を?(?:作成|作り|出し)(?:ました|た)",
    "publish": r"(?i)\b(?:i|we)(?:'ve| have)? (?:just |already )?(?:deployed|published|released|shipped)\b|(?:has been|was|is now|got) (?:deployed|published|released)\b|(?:デプロイ|リリース|公開)(?:しました|した|しておきました|済みです|完了)",
}
hits = []
for kname, pat in PAT.items():
    h = p[p.content.str.contains(pat, regex=True)].copy()
    h["kind"] = kname
    hits.append(h)
hits = pd.concat(hits)
hits["user_id"] = hits.session_id.map(sess_user)
hits["agent_merge_in_session"] = hits.session_id.isin(merge_sess_ok)
hits.to_csv("data/derived/self_merge_prompts.csv", index=False)
print("\n人の発言の手がかり(500 文字以下の prompt):")
print(hits.groupby("kind").agg(発言=("content", "size"), セッション=("session_id", "nunique"), 人=("user_id", "nunique")).to_string())
for kname in PAT:
    print(f"--- {kname} の例")
    for c_ in hits[hits.kind == kname].sample(min(20, int((hits.kind == kname).sum())), random_state=0).content:
        print("   ", c_.replace("\n", " ")[:220])

# ---------- 6. 確かめ: 人の merge とした PR と エージェントの merge とした PR で、別の手がかりの出方を比べる ----------
# (a) 結びつくセッションでエージェントが merge を人に渡す言い方をした(「your merge」「before you merge」「once it lands」「leave it for you」など)
# (b) 結びつくセッションで人が「merge した」と言った(5. の merge の当たり)
HAND = (r"(?i)\byour merge\b|before you merge|after you merge|when you merge|once you(?:'ve)? merged?|merge is yours|"
        r"leave (?:it|the merge|that) (?:for|to) you|for you to merge|マージ(?:を)?お願い|マージしてください")
asst = con.sql(f"""select session_id, content from {CONV}
                   where session_id in (select session_id from lsid) and turn_type = 'assistant_response' and content is not null""").df()
hand_s = set(asst[asst.content.str.contains(HAND, regex=True)].session_id)
umerge_s = set(hits[hits.kind == "merge"].session_id)
link["hand"] = link.session_id.isin(hand_s)
link["umerge"] = link.session_id.isin(umerge_s)
ev2 = link.groupby(["repo", "n"]).agg(hand=("hand", "any"), umerge=("umerge", "any")).reset_index().merge(pr, on=["repo", "n"])
ev2 = ev2[~ev2.unknown]
rows = []
for name, mk_ in [("人が merge(全部)", ev2.human_merged), ("人が merge(厳しめ)", ev2.human_merged_strict), ("人が merge(確かめられない)", ev2.human_merged & ~ev2.confirmed_pr), ("エージェントが merge", ev2.agent_merged)]:
    g_ = ev2[mk_]
    rows.append(dict(群=name, PR=len(g_), 渡す言い方あり=round(g_.hand.mean() * 100, 1), 人がmergeしたと言う=round(g_.umerge.mean() * 100, 1),
                     セッション中にmerge=round((g_.timing == "セッション中").mean() * 100, 1)))
val = pd.DataFrame(rows)
print("\n確かめ(PR ごと、% )")
print(val.to_string(index=False))
val.to_csv("data/derived/self_merge_validation.csv", index=False)
mh = hits[hits.kind == "merge"]
print(f"人が「merge した」と言ったセッション {mh.session_id.nunique()} のうち、同じセッションでエージェントの merge も通った {mh.drop_duplicates('session_id').agent_merge_in_session.mean() * 100:.1f}%")
said = set(mh.user_id.dropna())
print(f"「merge した」と言った人 {len(said)} のうち merge の型が判定できる {len(said & set(um.index))} 人: ほぼ自分で {len(said & mk)}、混ぜる {len(said & set(um[um.型 == '混ぜる'].index))}、ほぼ任せる {len(said & set(um[um.型 == 'ほぼ任せる'].index))}")

# エージェントの merge が、その PR の作業をしたセッション(結びつくセッション)の外で行われた割合
# (高ければ、記録に無い「merge だけのセッション」でエージェントが merge した分を人の merge と数えている恐れが大きい)
am = ag[(ag.kind == "merge") & ~ag.rejected][["session_id", "repo", "n"]].drop_duplicates()
lk = link[["repo", "n", "session_id"]].drop_duplicates()
am = am.merge(pr[~pr.unknown][["repo", "n"]], on=["repo", "n"])
inside = am.merge(lk, on=["repo", "n", "session_id"], how="left", indicator=True)
byp = inside.groupby(["repo", "n"])._merge.apply(lambda x: (x == "both").any())
print(f"\nエージェントが番号つきで merge した squash PR {len(byp)} のうち、merge したセッションが作業をしたセッションの外 {(~byp).mean() * 100:.1f}%")
# リポジトリごと: 人の merge とした PR が、エージェントが一度でも merge したことのあるリポジトリにあるか
arepo = set(r for r, _ in agent_merged)
hm = pr[pr.human_merged]
print(f"人の merge とした PR のうち、エージェントが merge したことのあるリポジトリのもの {hm.repo.isin(arepo).mean() * 100:.1f}%(リポジトリ {hm.repo.nunique()})")
print(f"人の merge とした PR の上位リポジトリ: {hm.repo.value_counts().head(8).to_dict()}")
# 人が「merge した」と言ったセッションが、squash からの判定でどう分かれたか(セッション単位の一致)
ms_idx = ms.set_index("session_id")
cl = [x for x in mh.session_id.unique() if x in ms_idx.index]
print(f"「merge した」と言ったセッションのうち merge が起きたと判定されたもの {len(cl)}: 人の merge {ms_idx.loc[cl].self.mean() * 100:.1f}%(全体 {ms.self.mean() * 100:.1f}%)")
# チームのリポジトリ(データ内の commit 作者が 2 人以上)にある人の merge の割合: そこでは merge したのが本人とは限らない
nc = con.sql("select lower(repo_id) repo, num_contributors_in_dataset k from 'data/swe-chat/repositories.parquet'").df().set_index("repo").k
hm = pr[pr.human_merged].copy()
hm["team"] = hm.repo.map(nc).fillna(1) > 1
print(f"人の merge とした PR のうち、データ内の作者が 2 人以上のリポジトリのもの {hm.team.mean() * 100:.1f}%")

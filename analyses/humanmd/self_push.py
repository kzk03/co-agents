"""DDD9: 「push は人がやる」も行動から取れるか(commit の DDD1・2 と同じ考え方)。
checkpoint ごとに: commit が GitHub 上で見つかる(commits.status = 'ok' が 1 つ以上 = どこかで push された)、
  かつ結びつくどのセッションでもエージェントの git_push が通っていない、かつ結びつくセッションがすべてツール呼び出しの表にある
  → 人(か別の手段)が push した checkpoint。
セッションごとに: push が起きた = 人が push した checkpoint に結びつく か、エージェントの git_push が通った。
人ごとに(push が起きたセッション 5 以上)、人が push した割合で ほぼ自分で(80% 以上)/ 混ぜる / ほぼ任せる(20% 以下)に分け、
エージェントの push を止める率を比べる。前半・後半で型が保たれるかも見る。
注意: GitHub で見つかる commit は、PR の merge や別の手で入ったものも含む(push した人の判定は粗い)。
出力: data/derived/self_push.csv
実行: docker compose run --rm -T app python analyses/humanmd/self_push.py
"""
import duckdb
import pandas as pd

con = duckdb.connect()
s = con.sql("""select session_id, any_value(user_id) user_id, min(timestamp) st,
                      sum((action = 'git_push' and outcome = 'ok')::int) ok, sum((action = 'git_push')::int) n,
                      sum((action = 'git_push' and outcome in ('rejected','interrupted'))::int) v
               from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1""").df()
pushed = con.sql("""select distinct checkpoint_pk from 'data/swe-chat/commits.parquet' where status = 'ok'""").df().checkpoint_pk
cp = con.sql("""select checkpoint_pk, unnest(from_json(session_pks, '["VARCHAR"]')) session_id from 'data/swe-chat/checkpoints.parquet' where commit_count > 0""").df()
cp = cp[cp.checkpoint_pk.isin(pushed)].merge(s[["session_id", "ok"]], on="session_id", how="left")
g = cp.groupby("checkpoint_pk").agg(unknown=("ok", lambda x: x.isna().any()), agent=("ok", lambda x: (x.fillna(0) > 0).any()))
human = g[~g.unknown & ~g.agent].index
hs = set(cp[cp.checkpoint_pk.isin(human)].session_id)
s["human_cp"] = s.session_id.isin(hs)
s = s[s.human_cp | (s.ok > 0)].copy()
s["self"] = s.human_cp & (s.ok == 0)
print(f"push が起きたセッション {len(s)}、うち人が push した {s.self.mean() * 100:.1f}%")
u = s.groupby("user_id").agg(セッション=("self", "size"), 自分で=("self", "mean"), 呼んだ=("n", "sum"), 止めた=("v", "sum"))
u = u[u.セッション >= 5]
u["型"] = pd.cut(u.自分で, [-0.01, 0.2, 0.8, 1.0], labels=["ほぼ任せる", "混ぜる", "ほぼ自分で"])
t = u.groupby("型", observed=True).agg(人数=("自分で", "size"), エージェントのpush=("呼んだ", "sum"), 止めた=("止めた", "sum"))
t["止める率(‰)"] = (1000 * t.止めた / t.エージェントのpush).round(2)
t.to_csv("data/derived/self_push.csv")
print(f"push が起きたセッションが 5 以上の人 {len(u)} 人")
print(t.to_string())
s = s.sort_values(["user_id", "st"])
s["i"] = s.groupby("user_id").cumcount()
s["k"] = s.groupby("user_id").user_id.transform("size")
s["half"] = s.i >= s.k / 2
ph = s.groupby(["user_id", "half"]).agg(n=("self", "size"), h=("self", "mean")).unstack()
ph = ph[(ph[("n", False)] >= 3) & (ph[("n", True)] >= 3)]
pre = ph[("h", False)] >= 0.8
print(f"前半で「ほぼ自分で」の {int(pre.sum())} 人のうち、後半も 80% 以上 {int((pre & (ph[('h', True)] >= 0.8)).sum())} 人(後半の平均 {ph[pre][('h', True)].mean() * 100:.0f}%、ほかの人 {ph[~pre][('h', True)].mean() * 100:.0f}%)")
# commit を自分で持つ人(lib/self_commit.py)との重なり
import sys  # noqa: E402

sys.path.insert(0, "lib")
from self_commit import sessions  # noqa: E402

sc = sessions(con).groupby("user_id").agg(n=("self", "size"), h=("self", "mean"))
ck = set(sc[(sc.n >= 5) & (sc.h >= 0.8)].index)
pk = set(u[u.自分で >= 0.8].index)
both = set(sc[sc.n >= 5].index) & set(u.index)
print(f"両方を判定できる {len(both)} 人: push を持つ {len(pk & both)}、commit を持つ {len(ck & both)}、両方 {len(pk & ck & both)}")
print(f"Human.md の行動の項目を持つ人(commit か push): {len(pk | ck)} 人")

# 確かめ: commit が 1 つも GitHub で見つからないリポジトリ(非公開など)では人の push が数えられないので、見つかるリポジトリのセッションだけで数え直す
rf = con.sql("""select repo_id, avg((status = 'ok')::int) f from 'data/swe-chat/commits.parquet' group by 1""").df().set_index("repo_id").f
rp = con.sql("select session_id, any_value(repo_id) repo_id from 'data/derived/tool_calls_cond.parquet' group by 1").df().set_index("session_id").repo_id
s["rf"] = s.session_id.map(rp).map(rf)
print(f"\nリポジトリの commit が GitHub で見つかる割合: 0% のセッション {(s.rf == 0).mean() * 100:.1f}%、不明 {s.rf.isna().mean() * 100:.1f}%")
s2 = s[s.rf > 0]
u2 = s2.groupby("user_id").agg(セッション=("self", "size"), 自分で=("self", "mean"))
u2 = u2[u2.セッション >= 5]
print(f"見つかるリポジトリだけ: push が起きたセッション {len(s2)}、人が push {s2.self.mean() * 100:.1f}%。5 セッション以上の {len(u2)} 人のうち ほぼ自分で(80% 以上){int((u2.自分で >= 0.8).sum())} 人")
# 確かめ: 人の push としたセッションで、エージェントのコマンドの文に git push・gh pr create・gh pr merge が入っていないか(別の行為として数えた複合コマンド)
cmdp = con.sql("""select distinct session_id from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and outcome = 'ok' and regexp_matches(command, 'git push|gh pr (create|merge)|gh repo sync')""").df().session_id
hit = s[s.self].session_id.isin(cmdp)
print(f"人の push としたセッションのうち、エージェントのコマンドに push・PR が入っている {hit.mean() * 100:.1f}%")
s3 = s.copy()
s3.loc[s3.session_id.isin(cmdp), "self"] = False
u3 = s3.groupby("user_id").agg(セッション=("self", "size"), 自分で=("self", "mean"))
u3 = u3[u3.セッション >= 5]
print(f"それを除くと: 人が push {s3.self.mean() * 100:.1f}%、ほぼ自分で {int((u3.自分で >= 0.8).sum())} / {len(u3)} 人")

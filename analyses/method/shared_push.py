"""ZZZ4(2026-12-08): 人とエージェントが同じセッションで両方 push した「分け合う」セッションを、今の「人の push」の判定
(analyses/humanmd/self_push.py: そのセッションでエージェントの push が一度も通らず、GitHub に commit がある = 人の push)から分け、
持ち越し・慣れの push の数字が動くかを確かめる(TTT4 の「! の git push 26 セッションのうち 23 はエージェントの push もあり、
エージェントの push 側に入る」= 人の push を少なめに数える向き、への答え)。

何をしたか
  1. セッションの push の 3 つの型(self_push.py の s = push が起きたセッションの上で。s は runpy、to_csv は何もしない関数に替えて既存の出力を書き換えない):
       人だけ   = self_push の self(エージェントの push が通らず、人(か別の手段)が push した checkpoint に結びつく)。
       分け合う = エージェントの git_push が通った(ok > 0)うえで、人の push の手がかりがある。手がかりは 2 つ:
         (E1) 人が ! で打った git push(<bash-input>、push_merge_bang_check.py と同じ取り方)。主は成功の印を問わない(出力が残らないことが
              多い)。印あり版も数える = 出力に成功の印(「->」「up-to-date」
              「Everything up」かつ [rejected]・fatal:・error: が無い)。
         (E2) エージェントの push で説明できない GitHub の commit: そのセッションに結びつく checkpoint(commit_count > 0)の commit のうち
              status = 'ok'(GitHub で見つかる)で、
                - commit_date(committer の時刻)がセッションの中(最初の tool call − 0 分 〜 最後の tool call + 10 分)、
                - 件名が PR の squash・merge の commit でない(「(#N)」で終わる・「Merge pull request」「Merge branch」で始まるものを除く)、
                - そのセッションのエージェントの push に当たる呼び出し(下の広い定義)の最後の通った時刻 + 5 分より後、
                - commit のリポジトリ(checkpoint の repo_id、小文字)で、どの人・どのセッションでも commit_date から 7 日以内にエージェントの push に当たる
                  呼び出しが通っていない(呼び出しのリポジトリは tool_calls_cond の repo_id)、
              もの。push の時刻は GitHub から取っていない(データに無い。commits.parquet は作った時刻と branch だけ)ので、「その後のエージェントの
              push で送られたはずがない」を時刻の順で近似した。branch はエージェントの push のコマンドから確実には取れないので使っていない。
              エージェントの push に当たる呼び出し(広い): action = 'git_push'、または Bash のコマンドに git push・gh pr create・gh repo sync、
              または tool_name に push_files・create_or_update_file・push(MCP)。outcome = 'ok' のもの。
       エージェントだけ = エージェントの push が通り、E1・E2 のどちらも無い。
     参考: 人の発話の「I pushed」「pushed it」「プッシュした」等(E3)も数える(型には使わない)。
     例を読む: 分け合うから 16 件(E1 のみ・E2 のみ・両方から、session_id で並べ random_state=0)の抜き書き(人の発話のうち push 等に触れるもの、
       ! のコマンド、エージェントの push 系の呼び出しと結果、E2 の commit の時刻・件名・branch と最後のエージェントの push の時刻)を作って読み、
       JUDGED に yes(人もこのセッションの仕事を push した) / partly / no / 不明 を付けた。
  2. 割合: push が起きたセッションのうち 3 つの型の割合。人ごと・人 × リポジトリ(5 場面以上)で、率 ≥ 0.8 の型(なければ 混ぜる)。
  3. 持ち越し・慣れ(push だけ。command_timed.py の場面・組・bootstrap の作り方を写した = persistence_baseline.py・familiarity.py と同じ):
       場面 = humanmd_method.load() の t の push の行(happened)。share = 場面のセッションが分け合う。
       (a) 今の判定: y = owned(自分で・止めた・聞いて人が決めた)。self 版 y = self。
       (b) 分け合うを人が持つ側に: y = owned or share。self 版 y = self or share。
       (b') 手がかりを E1(! の push)だけにした (b)。
       (c) 分け合うを別の型に: 場面の型 = 人が持つ(owned)/ 分け合う(owned でなく share)/ 任せる。
           組の半分の型(率 ≥ 0.8、なければ 混ぜる)の前半 → 後半の移り変わりの表、型ごとの持ち越し率と基準。
           同じ組で続く 2 場面の型の移り変わり(P(次の型 | 今の型))。慣れで 3 つの型の割合がどう変わるか。
       持ち越し: 人 × リポジトリ(リポジトリ = tool_calls_cond の repo_id の最頻、同数は名前順、小文字)。組の中で (st, session_id) 順に真ん中で前半・
         後半、各半分 3 場面以上。持ち越し率 P(後半 ≥0.8 | 前半 ≥0.8)、基準 P(後半 ≥0.8)、差。人を単位の bootstrap(default_rng(0)、2000 回)。
       慣れ: 人 × repo_id(大文字小文字そのまま)でセッションの順番 k、始め k ≤ 3、慣れた後 k ≥ 10、両方に場面のある組で差、組 1 票、人を単位の
         bootstrap(default_rng(0)、2000 回)。(b)−(a) の差も同じ bootstrap で区間を出す。

使ったデータ
  data/derived/tool_calls_cond.parquet、data/swe-chat/conversations.parquet(<bash-input>・<bash-stdout>、user_prompt、tool_use・tool_result、
  assistant_response)、data/swe-chat/checkpoints.parquet・commits.parquet・sessions.parquet、humanmd_method.load() の入力。

出力
  data/derived/shared_push_sessions.csv   push が起きたセッションごとの型・手がかり(E1・E2・E3)
  data/derived/shared_push.csv            割合・組の型・持ち越し・慣れ・移り変わりの表(section 列)
  data/derived/audit_samples/shared_push_2026-12-08.csv  読んだ 16 件(judge・note・抜き書き)

再現(リポジトリ直下で。humanmd_method.py・self_push.py の前提がそろっていること)
  docker compose run --rm -T app python analyses/method/shared_push.py
  乱数は例の抽出(random_state=0)と bootstrap(default_rng(0))だけ。2 回流して出力の md5 が一致することを確かめた。

結果(2026-12-08、約 1 分)
  1. 型: push が起きたセッション 6,861(527 人)= 人だけ 2,882(42.0%)・分け合う 114(1.7%、82 人)・エージェントだけ 3,865(56.3%)。
     エージェントの push が通った 3,979 のうち E1(! の push)23(成功の印あり 16。印ありは 5 人。分け合うの最多の人は 12 セッション)、E2(説明できない commit)92(75 人。
     窓を 1 日にすると 135)、両方 1。E3(人が push したと言う、参考)31、うち E1・E2 の無いもの 28。
     例 16 件: E1 のある 6 件は 6 件とも yes。E2 だけの 10 件は yes 1・整合 4・不明 4・no 1(Entire の道具・GitHub の rebase merge・
     続きのセッションの可能性が残る)→ E2 は弱い手がかり。E1 だけの版 (b') も出した。
  2. 人 × リポジトリ(5 セッション以上)283 組: 3 つの型で 人だけ 83(29%)・分け合う 0・エージェントだけ 97(34%)・混ぜる 103(36%)
     (今の二分ではエージェントだけ 105・混ぜる 95)。分け合うが 1 セッションでもある組 53(19%)、率 ≥ 0.2 は 6 組。分け合うは組の型にならない。
  3. push の場面 6,912 のうち分け合う 114(うち owned = 止めた・聞いて決めたで既に人の側 33、self 0)。(c) 人が持つ 49.7%・分け合う 1.2%・任せる 49.1%。
     持ち越し(259 組): (a) 102 → 63(62%)、基準 30%、+32 [+25, +39] → (b) 102 → 65(64%)、基準 31%、+33 [+26, +40]。(b') 63%・31%。
       (b)−(a) +1.2pt [+0.0, +3.1]。self: 65%・27% → 68%・29%、(b)−(a) +1.0 [−1.8, +3.9]。
       (c) 組の型(≥0.8)に分け合うは前半・後半とも 0。分け合うが 1 場面でもある組: 前半 20 → 後半も 4(20%)、基準 10%、+10 [−4, +25]。
       続く 2 場面: 分け合うの次は 人が持つ 43%・任せる 54%・分け合う 2%(46 回)。人が持つの次は 人が持つ 75%、任せるの次は 任せる 75%。
     慣れ(198 組): owned (a) −11.2 [−16.6, −5.9] → (b) −11.7 [−17.2, −6.1]・(b') −12.0。self (a) −8.2 [−13.9, −2.6] → (b) −8.9・(b') −9.4。
       (b)−(a) の差 −0.5 [−2.6, +1.4]、self −0.8 [−3.2, +1.4]。分け合うの割合そのものは 2.2% → 1.7%(−0.5)。
  読み: 論文の push の数字(持ち越し 62% 対 30%、慣れ −11.2、自分で push −8.2)は、分け合うを人の側に数えても別の型にしても 1pt 前後しか
    動かない(向きは慣れの減りがわずかに大きくなる側)。分け合うは場面の 1〜2% と少なく、組の中で続かず(続く場面の 2%)、人の持ち方の型ではなく
    その場の出来事に近い。人の push の少なめの数え方は、今の結論を変えない。
  限界: push の時刻は無く(commits.parquet は作った時刻)、E2 は時刻の順の近似。サブエージェント・別の道具(Entire・IDE・CI)・共同作業者の push は
    人と区別できない。E1 は ! で打った人だけ(ターミナルや IDE で push した人は E2 でしか見えない)。E1 は少数の人に偏る(TTT4 では ! の push の 36 セッション・10 人のうち 1 人が 15)。
"""
import re
import runpy
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/method")
from humanmd_method import load  # noqa: E402

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)
pd.set_option("display.max_colwidth", 400)
NB = 2000
OUT = []
MARGIN_MIN = 5  # エージェントの push の呼び出しの時刻(呼び出しの始まり)から commit_date までの余裕(commit && push の 1 コマンド・hook の時間)
con = duckdb.connect()
CONV = "'data/swe-chat/conversations.parquet'"

# ---------------- 1. 型 ----------------
_to_csv = pd.DataFrame.to_csv
pd.DataFrame.to_csv = lambda *a, **k: None
import contextlib  # noqa: E402
import io  # noqa: E402

with contextlib.redirect_stdout(io.StringIO()):
    sp = runpy.run_path("analyses/humanmd/self_push.py", run_name="sp")
pd.DataFrame.to_csv = _to_csv
s = sp["s"][["session_id", "user_id", "st", "ok", "n", "v", "human_cp", "self"]].copy().sort_values("session_id").reset_index(drop=True)

# E1: ! の git push
b = con.sql(f"""select c.session_id, c.turn_number, regexp_extract(c.content, '<bash-input>(.*?)</bash-input>', 1) cmd
                from {CONV} c where c.agent = 'Claude Code' and c.content like '%<bash-input>%'
                  and c.turn_type in ('system_injected', 'user_prompt') order by c.session_id, c.turn_number""").df()
b = b[b.cmd.str.contains(r"\bgit\s+push\b", regex=True)].copy()
out = con.sql(f"""select session_id, turn_number, left(content, 300) out from {CONV}
                  where agent = 'Claude Code' and (content like '%<bash-stdout>%' or content like '%<bash-stderr>%')
                    and session_id in (select distinct session_id from b)""").df()
b = b.merge(out.assign(turn_number=out.turn_number - 1), on=["session_id", "turn_number"], how="left")
b2 = b.merge(out.assign(turn_number=out.turn_number - 2), on=["session_id", "turn_number"], how="left", suffixes=("", "2"))
b["out"] = b.out.fillna(b2.out2)
o = b.out.fillna("")
b["push_ok"] = o.str.contains(r"->|up-to-date|Everything up", regex=True) & ~o.str.contains(r"\[rejected\]|fatal:|error:", regex=True)
e1 = b.groupby("session_id").agg(bang=("cmd", "size"), bang_ok=("push_ok", "sum")).reset_index()

# エージェントの push に当たる呼び出し(広い)
ap = con.sql("""select session_id, user_id, lower(repo_id) repo, timestamp ts, tool_name, action, command
                from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio and outcome = 'ok' and (action = 'git_push'
                      or regexp_matches(coalesce(command, ''), 'git push|gh pr create|gh repo sync')
                      or regexp_matches(coalesce(tool_name, ''), '(?i)push_files|create_or_update_file|mcp__.*push'))""").df()
span = con.sql("""select session_id, any_value(user_id) user_id, min(timestamp) t0, max(timestamp) t1 from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio group by 1""").df()
srepo = con.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and repo_id is not null group by 1, 2)
                   select session_id, repo_id from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
span = span.merge(srepo.assign(repo=srepo.repo_id.str.lower())[["session_id", "repo"]], on="session_id", how="left")

# E2: エージェントの push で説明できない GitHub の commit
cpx = con.sql("""select checkpoint_pk, lower(repo_id) cp_repo, unnest(from_json(session_pks, '["VARCHAR"]')) session_id
                 from 'data/swe-chat/checkpoints.parquet' where commit_count > 0""").df()
cm = con.sql("""select distinct checkpoint_pk, commit_sha, commit_date, author_name, branch, split_part(commit_message, chr(10), 1) subj
                from 'data/swe-chat/commits.parquet' where status = 'ok'""").df()
cs = cpx[cpx.session_id.isin(set(s.session_id[s.ok > 0]))].merge(cm, on="checkpoint_pk").merge(span, on="session_id")
cs = cs.drop_duplicates(["session_id", "commit_sha"]).copy()
cs["commit_date"] = pd.to_datetime(cs.commit_date, utc=True)
cs["in_session"] = (cs.commit_date >= cs.t0) & (cs.commit_date <= cs.t1 + pd.Timedelta(minutes=10))
cs["merge_like"] = cs.subj.fillna("").str.contains(r"\(#\d+\)\s*$|^Merge (?:pull request|branch|remote)", regex=True)
last_ap = ap.groupby("session_id").ts.max().rename("last_agent_push")
cs = cs.merge(last_ap, on="session_id", how="left")
cs["after_last"] = cs.commit_date > cs.last_agent_push + pd.Timedelta(minutes=MARGIN_MIN)
# commit のリポジトリ(checkpoint の repo_id、小文字)で commit_date から 7 日以内に通ったエージェントの push(どの人・どのセッションでも)
apk = ap.dropna(subset=["repo"]).sort_values("ts")
apd = {k: g.ts.to_numpy() for k, g in apk.groupby("repo")}


def later_push(r, t, days):
    x = apd.get(r)
    if x is None:
        return False
    t = np.datetime64(t.tz_convert(None))
    x = x.astype("datetime64[ns]") if x.dtype != "datetime64[ns]" else x
    i = np.searchsorted(x, t, side="right")
    return i < len(x) and x[i] <= t + np.timedelta64(days, "D")


apd = {k: pd.to_datetime(v_, utc=True).tz_convert(None).to_numpy() for k, v_ in apd.items()}
cand = cs[cs.in_session & ~cs.merge_like & cs.after_last].copy()
cand["later7"] = [later_push(r, t, 7) for r, t in zip(cand.cp_repo, cand.commit_date)]
cand["later1"] = [later_push(r, t, 1) for r, t in zip(cand.cp_repo, cand.commit_date)]
e2 = cand[~cand.later7].groupby("session_id").agg(e2_commits=("commit_sha", "size")).reset_index()
e2_1 = cand[~cand.later1].groupby("session_id").size().rename("e2_1d").reset_index()
print(f"E2 の段: エージェントの push が通ったセッションに結びつく GitHub の commit {len(cs)}、セッション中 {int(cs.in_session.sum())}、"
      f"merge でない {int((cs.in_session & ~cs.merge_like).sum())}、最後のエージェントの push の後 {len(cand)}、"
      f"7 日以内に後のエージェントの push 無し {int((~cand.later7).sum())}(1 日なら {int((~cand.later1).sum())})")

# E3: 人の発話(参考)
E3P = r"(?i)\bI(?:'ve| have)? (?:just |already )?(?:force[- ])?pushed\b|\bpushed it\b|\bjust pushed\b|プッシュしました|プッシュした|pushしました|pushした|已推送|我推送了"
e3 = con.sql(f"""select session_id, count(*) e3 from {CONV} where agent = 'Claude Code' and turn_type = 'user_prompt'
                 and regexp_matches(content, '{E3P.replace("'", "''")}')
                 and session_id in (select session_id from s) group by 1""").df()

s = s.merge(e1, on="session_id", how="left").merge(e2, on="session_id", how="left").merge(e2_1, on="session_id", how="left").merge(e3, on="session_id", how="left")
for c in ["bang", "bang_ok", "e2_commits", "e2_1d", "e3"]:
    s[c] = s[c].fillna(0).astype(int)
s["E1"] = (s.bang_ok > 0)
s["E1any"] = (s.bang > 0)
s["E2"] = s.e2_commits > 0
s["agent"] = s.ok > 0
s["share"] = s.agent & (s.E1any | s.E2)  # 主: ! の push は出力が残らないことが多いので成功の印を問わない(印あり版は E1)
s["share_e1"] = s.agent & s.E1any
s["type"] = np.where(s.self, "人だけ", np.where(s.share, "分け合う", "エージェントだけ"))
s = s.merge(span[["session_id", "repo", "t0", "t1"]], on="session_id", how="left")
s.sort_values("session_id").to_csv("data/derived/shared_push_sessions.csv", index=False)

print(f"\n== 1・2. push が起きたセッション {len(s)}(人 {s.user_id.nunique()})==")
vc = s.type.value_counts()
for k in ["人だけ", "分け合う", "エージェントだけ"]:
    print(f"  {k}: {vc.get(k, 0)}({vc.get(k, 0) / len(s) * 100:.1f}%)、人 {s[s.type == k].user_id.nunique()}")
    OUT.append(dict(section="session_types", type=k, n=int(vc.get(k, 0)), pct=vc.get(k, 0) / len(s) * 100, users=s[s.type == k].user_id.nunique()))
A = s[s.agent]
print(f"  エージェントの push が通った {len(A)} のうち: E1(! の push、成功の印){int(A.E1.sum())}、E1 印を問わず {int(A.E1any.sum())}、"
      f"E2(説明できない commit){int(A.E2.sum())}(1 日の窓なら {int((A.e2_1d > 0).sum())})、両方 {int((A.E1 & A.E2).sum())}、"
      f"E3(人が push したと言う、参考){int((A.e3 > 0).sum())}、E3 かつ E1・E2 無し {int(((A.e3 > 0) & ~A.share).sum())}")
for k, val in [("E1", A.E1.sum()), ("E1any", A.E1any.sum()), ("E2", A.E2.sum()), ("E2_1d", (A.e2_1d > 0).sum()), ("E1&E2", (A.E1 & A.E2).sum()),
               ("E3", (A.e3 > 0).sum()), ("E3_only", ((A.e3 > 0) & ~A.share).sum())]:
    OUT.append(dict(section="evidence", type=k, n=int(val), pct=val / len(A) * 100, users=A[A.E1 if k == "E1" else A.E2 if k == "E2" else A.e3 > 0].user_id.nunique() if k in ("E1", "E2", "E3") else np.nan))
print(f"  E1 の人 {A[A.E1].user_id.nunique()}・E2 の人 {A[A.E2].user_id.nunique()}。分け合うの人ごとの偏り(上位 5):",
      s[s.share].user_id.fillna("(なし)").value_counts().head(5).to_dict())

# ---------------- 例を読む(分け合う 16 件) ----------------
def pick(df, n):
    return df.sort_values("session_id").sample(min(n, len(df)), random_state=0).session_id.tolist()


SH = s[s.share]
samp = pick(SH[SH.E1any & ~SH.E2], 5) + pick(SH[SH.E1any & SH.E2], 1) + pick(SH[~SH.E1any & SH.E2], 10)
sd = pd.DataFrame(dict(session_id=samp))
con.register("sd", sd)
conv = con.sql(f"""select session_id, turn_number, turn_type, tool_name, tool_call_id, command, timestamp, content
                   from {CONV} where session_id in (select session_id from sd)
                     and turn_type in ('user_prompt', 'assistant_response', 'tool_use', 'tool_result', 'system_injected')""").df()
conv = conv.sort_values(["session_id", "turn_number"], kind="stable")
KEY = r"(?i)\bpush|\bPR\b|pull request|commit|deploy|プッシュ|コミット"


def excerpt(sid):
    c = conv[conv.session_id == sid]
    up = c[(c.turn_type == "user_prompt") & ~c.content.fillna("").str.startswith("<")]
    parts = []
    if len(up):
        parts.append("最初: " + up.content.iloc[0][:150].replace("\n", " "))
    for x in up[up.content.fillna("").str.contains(KEY, regex=True)].content.tail(5):
        parts.append("人: " + x[:200].replace("\n", " "))
    for r in c[c.content.fillna("").str.contains("<bash-input>", regex=False)].itertuples():
        if re.search(r"push|commit", r.content):
            parts.append("! " + r.content[:150].replace("\n", " "))
    tu = c[(c.turn_type == "tool_use") & (c.command.fillna("").str.contains(r"git push|gh pr create|git commit", regex=True)
                                          | c.tool_name.fillna("").str.contains(r"(?i)push", regex=True))]
    tr = c[c.turn_type == "tool_result"].drop_duplicates("tool_call_id").set_index("tool_call_id").content
    for r in tu.tail(6).itertuples():
        res = tr.get(r.tool_call_id, "")
        res = res if isinstance(res, str) else ""
        cmd = r.command if isinstance(r.command, str) else r.tool_name
        parts.append(f"エ {str(r.timestamp)[11:19]}: {cmd[:140]} ⇒ {res[:140]}".replace("\n", " "))
    ar = c[c.turn_type == "assistant_response"]
    if len(ar):
        parts.append("エ最後: " + str(ar.content.iloc[-1])[:250].replace("\n", " "))
    r = s[s.session_id == sid].iloc[0]
    g = cand[(cand.session_id == sid) & ~cand.later7]
    parts.append(f"セッション {str(r.t0)[:19]}〜{str(r.t1)[11:19]}、最後のエージェントの push {str(last_ap.get(sid))[:19]}")
    for x in g.sort_values("commit_date").head(4).itertuples():
        parts.append(f"E2 commit {str(x.commit_date)[:19]} 枝 {x.branch} 作者 {x.author_name}: {str(x.subj)[:70]}")
    return "\n".join(parts)


sd["E1any"] = sd.session_id.map(s.set_index("session_id").E1any)
sd["E2"] = sd.session_id.map(s.set_index("session_id").E2)
sd["excerpt"] = [excerpt(x) for x in sd.session_id]
# 読んだ判断(2026-12-08、抜き書きを読んで付けた)。鍵 = session_id の頭 8 字。
#   yes  = 人もこのセッションの push をした手がかりがログにある(! の push、エージェントが push を人に渡して終わり、その commit が GitHub にある)
#   整合 = エージェントの最後の push の後にエージェントが commit し、push の呼び出しは無く、その commit が GitHub にある(矛盾は無いが人とは確かめられない)
#   不明 = 別の道具(Entire の auto-commit・GitHub の rebase merge・続きのセッション)の可能性が残る
#   no   = エージェントが別の形で push したと読める
JUDGED = {
    "f90b7ca5": ("yes", "! git push。エージェントは push の後に 2 回 commit して終わる"),
    "8f4bcd74": ("yes", "! git push。エージェントも master に push"),
    "ca783cfb": ("yes", "! git push 2 回。エージェントの push の後の commit 3 つ"),
    "b7582709": ("yes", "! git push。エージェントは commit を続ける"),
    "07a3508b": ("yes", "! git push。エージェントは commit を続ける"),
    "0475faa1": ("yes", "! git push 3 回。E2 の 3 commit(fix/article-rendering)はエージェントが push していない枝"),
    "046da0d2": ("整合", "最後の commit(fix/postcard-image-thumbnail)をエージェントは push せず終わり、GitHub にある。同じ人は別のセッションで ! git push を使う"),
    "1a2edf5a": ("no", "E2 の commit は Entire の checkpoint を付ける空 commit。エージェントの backfill の手順(entire の道具)で送られたと読める"),
    "8e55029c": ("整合", "最後の commit をエージェントは push せず終わり、GitHub にある"),
    "7be2cdd0": ("不明", "件名はエージェントの commit と同じで、時刻はセッション後 6 分。GitHub の rebase merge などで作り直された commit の可能性"),
    "f9e1cc56": ("不明", "セッションの終わりの後の別の枝の commit。人の commit か続きのセッション(サブエージェント)か分からない"),
    "56297eea": ("yes", "jj のリポジトリで git commit した後、エージェントは「jj で push する必要」と人に説明して終わる。commit は GitHub にある"),
    "83b54a53": ("整合", "エージェントの最後の push の後の commit 3 つ、push の呼び出し無し、GitHub にある。同じ人は別のセッションで VSCode から push すると言う"),
    "80e7c62f": ("整合", "人が「commit the readme」、エージェントは commit して終わる。GitHub にある"),
    "9893c8cb": ("不明", "人はエージェントに push・merge・publish まで頼み、エージェントは commit の途中で終わる。続きのセッション(リポジトリ名が違う)で送った可能性"),
    "fdd49a8e": ("不明", "件名「1. verify tools work again.」は人の発話。entire の auto-commit の戦略で作られた commit で、送ったのも道具の可能性"),
}
sd["judge"] = [JUDGED.get(x[:8], ("", ""))[0] for x in sd.session_id]
sd["note"] = [JUDGED.get(x[:8], ("", ""))[1] for x in sd.session_id]
sd[["session_id", "E1any", "E2", "judge", "note", "excerpt"]].to_csv("data/derived/audit_samples/shared_push_2026-12-08.csv", index=False)
if not all(sd.judge):
    for r in sd.itertuples():
        print(f"\n######## {r.session_id} E1={r.E1any} E2={r.E2}\n{r.excerpt}")
t_ = pd.crosstab(np.where(sd.E1any, "E1 あり", "E2 のみ"), sd.judge)
print("\n例 16 件の読み(分け合う):")
print(t_.to_string())
for k_, r in t_.iterrows():
    OUT.append(dict(section="audit", type=k_, n=int(r.sum()), note=" / ".join(f"{c} {int(r.get(c, 0))}" for c in ["yes", "整合", "不明", "no"])))

# ---------------- 2. 人 × リポジトリの型 ----------------
s["pair"] = s.user_id + "|" + s.repo
P = s.dropna(subset=["pair"]).groupby("pair").agg(n=("type", "size"), h=("self", "mean"), sh=("share", "mean"), user_id=("user_id", "first"))
P = P[P.n >= 5].copy()
P["a"] = 1 - P.h - P.sh
P["type3"] = np.select([P.h >= 0.8 - 1e-9, P.sh >= 0.8 - 1e-9, P.a >= 0.8 - 1e-9], ["人だけ", "分け合う", "エージェントだけ"], "混ぜる")
P["type_now"] = np.select([P.h >= 0.8 - 1e-9, P.h <= 0.2 + 1e-9], ["人だけ", "エージェントだけ(今)"], "混ぜる")
P["type_b"] = np.select([P.h + P.sh >= 0.8 - 1e-9, P.h + P.sh <= 0.2 + 1e-9], ["人が持つ(b)", "任せる(b)"], "混ぜる")
print(f"\n== 2. 人 × リポジトリ(push が起きたセッション 5 以上){len(P)} 組 ==")
for col in ["type3", "type_now", "type_b"]:
    vc = P[col].value_counts()
    print(f"  {col}: " + "・".join(f"{k} {v_}({v_ / len(P) * 100:.0f}%)" for k, v_ in vc.items()))
    for k, v_ in vc.items():
        OUT.append(dict(section="pair_types", variant=col, type=k, n=int(v_), pct=v_ / len(P) * 100))
print(f"  分け合うが 1 セッション以上ある組 {int((P.sh > 0).sum())}({(P.sh > 0).mean() * 100:.0f}%)、分け合うの率 ≥ 0.2 の組 {int((P.sh >= 0.2).sum())}、"
      f"組の分け合うの率の平均 {P.sh.mean() * 100:.1f}%")
OUT.append(dict(section="pair_types", variant="share>0", n=int((P.sh > 0).sum()), pct=(P.sh > 0).mean() * 100))
OUT.append(dict(section="pair_types", variant="share>=0.2", n=int((P.sh >= 0.2).sum()), pct=(P.sh >= 0.2).mean() * 100))
U = s.dropna(subset=["user_id"]).groupby("user_id").agg(n=("type", "size"), sh=("share", "mean"))
U = U[U.n >= 5]
print(f"  人(5 セッション以上){len(U)}: 分け合うが 1 以上 {int((U.sh > 0).sum())}、率 ≥ 0.2 {int((U.sh >= 0.2).sum())}")
OUT.append(dict(section="user_share", n=len(U), type="share>0", pct=(U.sh > 0).mean() * 100, users=int((U.sh > 0).sum())))

# ---------------- 3. 持ち越し・慣れ ----------------
ses, t0, v = load()
t = t0[t0.A == "push"].copy()
sx = s.set_index("session_id")
t["share"] = t.session_id.map(sx.share).fillna(False).astype(bool)
t["share_e1"] = t.session_id.map(sx.share_e1).fillna(False).astype(bool)
t["share_e1ok"] = t.session_id.map(sx.agent & sx.E1).fillna(False).astype(bool)
print(f"\n== 3. push の場面 {len(t)}、分け合う {int(t.share.sum())}(うち owned {int((t.share & t.owned).sum())}・self {int((t.share & t.self).sum())})==")
t["y_a"] = t.owned.astype(float)
t["y_b"] = (t.owned | t.share).astype(float)
t["y_b1"] = (t.owned | t.share_e1).astype(float)
t["s_a"] = t.self.astype(float)
t["s_b"] = (t.self | t.share).astype(float)
t["s_b1"] = (t.self | t.share_e1).astype(float)
t["c_sh"] = (~t.owned & t.share).astype(float)  # (c) 分け合う(owned でないもの)
t["c_dl"] = (~t.owned & ~t.share).astype(float)  # (c) 任せる
t["ctype"] = np.where(t.owned, "人が持つ", np.where(t.share, "分け合う", "任せる"))
vc = t.ctype.value_counts()
print("  (c) 場面の型: " + "・".join(f"{k} {vc.get(k, 0)}({vc.get(k, 0) / len(t) * 100:.1f}%)" for k in ["人が持つ", "分け合う", "任せる"]))
for k in ["人が持つ", "分け合う", "任せる"]:
    OUT.append(dict(section="scene_types_c", type=k, n=int(vc.get(k, 0)), pct=vc.get(k, 0) / len(t) * 100))
VARS = [("y_a", "(a) owned(今)"), ("y_b", "(b) owned or 分け合う"), ("y_b1", "(b') owned or 分け合う(! の push のみ)"),
        ("s_a", "self (a)(今)"), ("s_b", "self or 分け合う (b)"), ("s_b1", "self or 分け合う(! のみ)(b')")]


def boot_users(users, fn, seed=0):
    rng = np.random.default_rng(seed)
    uu = np.unique(users)
    idx = {u: np.flatnonzero(users == u) for u in uu}
    return np.array([fn(np.concatenate([idx[u] for u in rng.choice(uu, len(uu))])) for _ in range(NB)])


def ci(bs):
    return np.nanpercentile(bs, 2.5) * 100, np.nanpercentile(bs, 97.5) * 100


def carry(h1, h2, x=0.8):
    k1, k2 = h1 >= x - 1e-9, h2 >= x - 1e-9
    return np.array([k2[k1].mean() if k1.any() else np.nan, k2.mean(), k1.sum(), (k1 & k2).sum()])


# 持ち越し(command_timed.py と同じ組・半分)
rp = srepo
S = t.merge(rp.assign(repo=rp.repo_id.str.lower())[["session_id", "repo"]], on="session_id")
S["st"] = pd.to_datetime(S.st, utc=True)
S["pair"] = S.user_id + "|" + S.repo
S = S.sort_values(["user_id", "repo", "st", "session_id"], kind="stable").reset_index(drop=True)
S["i"] = S.groupby("pair").cumcount()
S["nn"] = S.groupby("pair").y_a.transform("size")
S["half"] = np.where(S.i < S.nn / 2, 1, 2)
cols = [v_ for v_, _ in VARS] + ["c_sh", "c_dl"]
g = S.groupby(["pair", "half"])[cols].mean().unstack()
n = S.groupby(["pair", "half"]).size().unstack()
okp = (n.get(1, 0) >= 3) & (n.get(2, 0) >= 3)
g = g[okp.reindex(g.index).fillna(False)]
users = np.array([p.split("|")[0] for p in g.index])
print("== 3. 持ち越し(人 × リポジトリ、各半分 3 場面以上、≥0.8 = 持つ。[ ] は人を単位の bootstrap 95%)==")
for v_, lab in VARS:
    h1, h2 = g[(v_, 1)].to_numpy(), g[(v_, 2)].to_numpy()
    e = carry(h1, h2)
    lo, hi = ci(boot_users(users, lambda ix: (lambda r: r[0] - r[1])(carry(h1[ix], h2[ix]))))
    print(f"  {lab}: 組 {len(g)}、前半に持つ {int(e[2])} → 後半も {int(e[3])}({e[0] * 100:.0f}%)、基準 {e[1] * 100:.0f}%、差 {(e[0] - e[1]) * 100:+.0f}pt [{lo:+.0f}, {hi:+.0f}]")
    OUT.append(dict(section="persistence", variant=lab, n=len(g), k1=int(e[2]), k12=int(e[3]), carry=e[0] * 100, base=e[1] * 100,
                    diff=(e[0] - e[1]) * 100, lo=lo, hi=hi))
for va, vb, lab in [("y_a", "y_b", "owned: (b) − (a)"), ("y_a", "y_b1", "owned: (b') − (a)"), ("s_a", "s_b", "self: (b) − (a)")]:
    h1a, h2a, h1b, h2b = g[(va, 1)].to_numpy(), g[(va, 2)].to_numpy(), g[(vb, 1)].to_numpy(), g[(vb, 2)].to_numpy()
    f = lambda ix: (lambda ra, rb: (rb[0] - rb[1]) - (ra[0] - ra[1]))(carry(h1a[ix], h2a[ix]), carry(h1b[ix], h2b[ix]))  # noqa: E731
    lo, hi = ci(boot_users(users, f))
    d0 = f(np.arange(len(g))) * 100
    print(f"  {lab} の 持ち越し率−基準: {d0:+.1f}pt [{lo:+.1f}, {hi:+.1f}]")
    OUT.append(dict(section="persistence_diff", variant=lab, diff=d0, lo=lo, hi=hi))

# (c) 3 つの型の組の前半 → 後半
def ptype(h, sh, dl):
    return np.select([h >= 0.8 - 1e-9, sh >= 0.8 - 1e-9, dl >= 0.8 - 1e-9], ["人が持つ", "分け合う", "任せる"], "混ぜる")


T1 = ptype(g[("y_a", 1)].to_numpy(), g[("c_sh", 1)].to_numpy(), g[("c_dl", 1)].to_numpy())
T2 = ptype(g[("y_a", 2)].to_numpy(), g[("c_sh", 2)].to_numpy(), g[("c_dl", 2)].to_numpy())
tr = pd.crosstab(pd.Series(T1, name="前半"), pd.Series(T2, name="後半"))
print("  (c) 組の型(≥0.8)の前半 → 後半:")
print(tr.to_string())
for a_ in tr.index:
    for b_ in tr.columns:
        OUT.append(dict(section="pair_transition_c", type=f"{a_}→{b_}", n=int(tr.loc[a_, b_])))
sh1, sh2 = g[("c_sh", 1)].to_numpy(), g[("c_sh", 2)].to_numpy()
e = carry((sh1 > 0).astype(float), (sh2 > 0).astype(float), 1.0)
lo, hi = ci(boot_users(users, lambda ix: (lambda r: r[0] - r[1])(carry((sh1[ix] > 0).astype(float), (sh2[ix] > 0).astype(float), 1.0))))
print(f"  (c) 分け合うが 1 場面でもある: 前半 {int(e[2])} 組 → 後半も {int(e[3])}({e[0] * 100:.0f}%)、基準 {e[1] * 100:.0f}%、差 {(e[0] - e[1]) * 100:+.0f} [{lo:+.0f}, {hi:+.0f}]")
OUT.append(dict(section="share_persistence_any", n=len(g), k1=int(e[2]), k12=int(e[3]), carry=e[0] * 100, base=e[1] * 100, diff=(e[0] - e[1]) * 100, lo=lo, hi=hi))
# 続く 2 場面の型
S["next"] = S.groupby("pair").ctype.shift(-1)
m = pd.crosstab(S.ctype, S.next.dropna(), normalize="index") * 100
cnt = S.dropna(subset=["next"]).ctype.value_counts()
print("  (c) 同じ組の続く 2 場面: P(次の型 | 今の型)(%):")
print(m.round(1).to_string())
for a_ in m.index:
    for b_ in m.columns:
        OUT.append(dict(section="scene_transition_c", type=f"{a_}→{b_}", n=int(cnt.get(a_, 0)), pct=m.loc[a_, b_]))
print("  次の場面の基準(全体の型の割合 %):", (S.dropna(subset=["next"]).next.value_counts(normalize=True) * 100).round(1).to_dict())

# 慣れ
ss = ses.merge(rp, on="session_id").sort_values(["user_id", "repo_id", "st", "session_id"], kind="stable")
ss["k"] = ss.groupby(["user_id", "repo_id"]).cumcount() + 1
F = t.merge(ss[["session_id", "repo_id", "k"]], on="session_id")
F["phase"] = np.where(F.k <= 3, "始め", np.where(F.k >= 10, "慣れた後", None))
F = F[F.phase.notna()]
print("== 3. 慣れ(push、始め k ≤ 3 と 慣れた後 k ≥ 10、組 1 票、人を単位の bootstrap)==")
FV = VARS + [("c_sh", "(c) 分け合う(owned でない)の割合"), ("c_dl", "(c) 任せるの割合")]
G = F.groupby(["user_id", "repo_id", "phase"])[[v_ for v_, _ in FV]].mean().unstack().dropna()
gu = G.reset_index().user_id.to_numpy()
for v_, lab in FV:
    diff = (G[(v_, "慣れた後")] - G[(v_, "始め")]).to_numpy()
    lo, hi = ci(boot_users(gu, lambda ix: diff[ix].mean()))
    print(f"  {lab}: 組 {len(G)}、始め {G[(v_, '始め')].mean() * 100:.1f}% → 慣れた後 {G[(v_, '慣れた後')].mean() * 100:.1f}%、差 {diff.mean() * 100:+.1f} [{lo:+.1f}, {hi:+.1f}]")
    OUT.append(dict(section="familiarity", variant=lab, n=len(G), early=G[(v_, "始め")].mean() * 100, late=G[(v_, "慣れた後")].mean() * 100,
                    diff=diff.mean() * 100, lo=lo, hi=hi))
for va, vb, lab in [("y_a", "y_b", "owned: (b) − (a)"), ("y_a", "y_b1", "owned: (b') − (a)"), ("s_a", "s_b", "self: (b) − (a)")]:
    da = (G[(va, "慣れた後")] - G[(va, "始め")]).to_numpy()
    db = (G[(vb, "慣れた後")] - G[(vb, "始め")]).to_numpy()
    dd = db - da
    lo, hi = ci(boot_users(gu, lambda ix: dd[ix].mean()))
    print(f"  {lab} の 慣れの差: {dd.mean() * 100:+.1f} [{lo:+.1f}, {hi:+.1f}]")
    OUT.append(dict(section="familiarity_diff", variant=lab, diff=dd.mean() * 100, lo=lo, hi=hi))
pd.DataFrame(OUT).to_csv("data/derived/shared_push.csv", index=False)
print("\n書いた: data/derived/shared_push_sessions.csv、shared_push.csv、audit_samples/shared_push_2026-12-08.csv")

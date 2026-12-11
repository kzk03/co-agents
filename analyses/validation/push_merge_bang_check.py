"""TTT4 (2): 「人が push した」「人が merge した」の判定(self_push.py・self_merge.py)の当たり外れを、人が ! で打ったコマンドで確かめ、例を読む。

何をしたか
  (1) 判定を作り直さず、そのまま使う: analyses/humanmd/self_push.py と self_merge.py を runpy で走らせ(to_csv は何もしない関数に替えて
      既存の出力を書き換えない)、push が起きたセッションの表 s(self = 人が push)と merge が起きたセッションの表 ms(self = 人が merge)、
      PR ごとの表 pr を取る。
  (2) 正例: 人が Claude Code の中で ! を付けて打ったコマンド(<bash-input>、analyses/validation/human_bang_commands.py と同じ取り方)。
      git push を含むもの(「git commit … && git push」も含む。human_bang_commands.csv の「git push」57 件は commit を含まないものだけ)、
      gh pr merge、git merge(ローカルの merge。self_merge は GitHub の squash merge だけを見るので、そもそも対象が違う)。
      直後の <bash-stdout>/<bash-stderr> の頭を付け、成功したか(push は「->」か「up-to-date」、gh pr merge は「Merged」等)を見る。
      セッションごとに、判定が どうなったか(人の push/エージェントの push/判定の外)と、外れた理由(ツール呼び出しの表に無い・commit の
      ある checkpoint が無い・GitHub で見つかる commit が無い・結びつく別のセッションが表に無い)を付ける。
      gh pr merge は番号が取れれば (repo, N) を pr の表で引く(human_merged か・agent_merged か・squash の表に無いか)。
  (3) 精度: s の 人の push・エージェントの push、ms の 人の merge・エージェントの merge から 20 件ずつ(session_id で並べ random_state=0)。
      セッションの抜き書き(人の発話のうち push・merge 等に触れるもの、! のコマンド、エージェントの push・PR・merge 系の呼び出しと結果、
      最後のエージェントの文、GitHub で見つかる結びつく commit の作者・時刻・件名、merge なら結びつく PR)を作り、読んで JUDGED に
      正しい / 誤り / 不明 を付けた。
      読みの基準: 人の push が「正しい」= 人(か人の手の別の道具)が push した手がかりがあり(! の push、「push した」と言う、エージェントが
      push を人に渡して終わる、エージェントは commit まで)、エージェントが別の形(gh pr create・MCP・スクリプト・サブエージェント)で
      push していない。「誤り」= エージェントが別の形で push した・GitHub の commit が別の人・別のセッションのもの。手がかりが無ければ「不明」。
      エージェントの push が「正しい」= エージェントの push の結果が本当に送れた(「->」など)。「誤り」= 送れていない(拒否・up-to-date のみ・
      失敗)のに ok と数えた、または人が打った push。merge も同じ考え方(エージェントの merge の結果に Merged、人の merge は手がかり)。

使ったデータ
  data/swe-chat/conversations.parquet(<bash-input>・<bash-stdout>、user_prompt、assistant_response、tool_use・tool_result)、
  data/swe-chat/checkpoints.parquet・commits.parquet・sessions.parquet、data/derived/tool_calls_cond.parquet、
  ほかは self_push.py・self_merge.py の入力すべて。

出力
  data/derived/push_merge_bang_sessions.csv   ! で push・merge したセッションごとの判定の結果と外れた理由
  data/derived/push_merge_bang_check.csv      要の数字(再現率・精度)
  data/derived/audit_samples/push_merge_judgment_2026-12-08.csv  読んだ 80 件の抜き書きと判断(kind, session_id, judge, note, 抜き書き)

再現手順
  docker compose run --rm -T app python analyses/validation/push_merge_bang_check.py(約 12 分。大半は self_merge.py)
  乱数は例の抽出だけ(session_id で並べてから random_state=0)。

結果(2026-12-08)
  ! のコマンド 946: git push を含む 57(36 セッション・10 人。うち 15 セッションは 1 人)、gh pr merge 13(9・3 人)、git merge 6(5・1 人)。
  push の再現率: ! の push の 36 セッションのうち判定のある 26 で「人の push」は 3(12%)。残る 23 は同じセッションでエージェントの push も
    通っている混ざったセッション(エージェントの通った push 中央値 3 回、うち 2 セッションはエージェントの push が拒否された後に人が ! で push)。
    判定の外 10: GitHub の commit が別のセッションのエージェントの push に結びつく 6、commit のある checkpoint 無し 2、ツール呼び出しの表に無い 2。
    → self_push の「人の push」は「そのセッションでエージェントが一度も push しなかった」の意味で、人が push したセッションの大半(混ざった
      セッション)はエージェントの push 側に入る。人の push の取りこぼしは「誤り」より定義の狭さ(セッション単位の二分)による。
  merge の再現率: ! の gh pr merge の 9 セッションのうち判定のある 7 で「人の merge」3、エージェントの merge 4(同じセッションでエージェントも
    merge)。PR 番号で引ける 11 本のうち squash の表にあるのは 3 本(3 本とも人の merge)、8 本は表に無い(merge commit・rebase の merge は
    self_merge の対象外)。git merge(ローカル)は 5 セッション中 4 が merge の起きたセッションでない(そもそも対象が違う)。
  精度の読み(20 件ずつ、正しい/誤り/不明): エージェントの push 18/0/2、エージェントの merge 17/0/3、人の push 1/0/19、人の merge 4/0/16。
    人の側の「不明」の多くは「エージェントは commit まで・push の呼び出しは無い・GitHub に commit がある」で矛盾は無いが、人がやったと
    ログからは確かめられないもの(人の push 13、人の merge 12)。残りは checkpoint の結びつきが広い(commit・merge が数日〜数週間後、
    スウォームの手渡し・自動の実行)もの。誤りと言えるものは見つからなかった。
"""
import re
import runpy
import sys

import duckdb
import pandas as pd

pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 400)

_to_csv = pd.DataFrame.to_csv
pd.DataFrame.to_csv = lambda *a, **k: None
sp = runpy.run_path("analyses/humanmd/self_push.py", run_name="sp")
sm = runpy.run_path("analyses/humanmd/self_merge.py", run_name="sm")
pd.DataFrame.to_csv = _to_csv
print("\n================ TTT4 (2) ================")
s = sp["s"].copy()  # push が起きたセッション、self = 人が push
ms = sm["ms"].copy()  # merge が起きたセッション、self = 人が merge
pr = sm["pr"].copy()
canon = sm["canon"]
con = duckdb.connect()
CONV = "'data/swe-chat/conversations.parquet'"

# ---------- (2) ! のコマンド ----------
b = con.sql(f"""select c.session_id, c.turn_number, c.timestamp, s.user_id, lower(s.repo_id) repo,
                       regexp_extract(c.content, '<bash-input>(.*?)</bash-input>', 1) cmd
                from {CONV} c left join 'data/swe-chat/sessions.parquet' s using (session_id)
                where c.agent = 'Claude Code' and c.content like '%<bash-input>%' and c.turn_type in ('system_injected', 'user_prompt')
                order by c.session_id, c.turn_number""").df()
out = con.sql(f"""select session_id, turn_number, left(content, 300) out from {CONV}
                  where agent = 'Claude Code' and (content like '%<bash-stdout>%' or content like '%<bash-stderr>%')
                    and session_id in (select distinct session_id from b)""").df()
b = b.merge(out.assign(turn_number=out.turn_number - 1), on=["session_id", "turn_number"], how="left")
b2 = b.merge(out.assign(turn_number=out.turn_number - 2), on=["session_id", "turn_number"], how="left", suffixes=("", "2"))
b["out"] = b.out.fillna(b2.out2)
b["push"] = b.cmd.str.contains(r"\bgit\s+push\b", regex=True)
b["ghmerge"] = b.cmd.str.contains(r"\bgh\s+pr\s+merge\b", regex=True)
b["gitmerge"] = b.cmd.str.contains(r"\bgit\s+merge\b", regex=True) & ~b.ghmerge
o = b.out.fillna("")
b["push_ok"] = b.push & o.str.contains(r"->|up-to-date|Everything up", regex=True) & ~o.str.contains(r"\[rejected\]|fatal:|error:", regex=True)
b["merge_ok"] = b.ghmerge & o.str.contains(r"(?i)merged|squash", regex=True) & ~o.str.contains(r"(?i)fatal|error|not mergeable|failed", regex=True)
print(f"! のコマンド {len(b)}: git push を含む {int(b.push.sum())}(セッション {b[b.push].session_id.nunique()}・人 {b[b.push].user_id.nunique()})、"
      f"gh pr merge {int(b.ghmerge.sum())}({b[b.ghmerge].session_id.nunique()}・{b[b.ghmerge].user_id.nunique()})、"
      f"git merge {int(b.gitmerge.sum())}({b[b.gitmerge].session_id.nunique()}・{b[b.gitmerge].user_id.nunique()})")
print(f"  push の出力に成功の印 {int(b.push_ok.sum())} / {int(b.push.sum())}、gh pr merge の出力に merged {int(b.merge_ok.sum())} / {int(b.ghmerge.sum())}")

# セッションの手がかり(push の判定の外れた理由)
tcs = set(con.sql("select distinct session_id from 'data/derived/tool_calls_cond.parquet' where not is_entireio").df().session_id)
cp = con.sql("""select checkpoint_pk, unnest(from_json(session_pks, '["VARCHAR"]')) session_id
                from 'data/swe-chat/checkpoints.parquet' where commit_count > 0""").df()
pushed = set(sp["pushed"])
cp["pushed"] = cp.checkpoint_pk.isin(pushed)
cp["known"] = cp.session_id.isin(tcs)
cpk = cp.groupby("checkpoint_pk").agg(allknown=("known", "all"))
cp = cp.merge(cpk, on="checkpoint_pk")


def push_status(sid):
    if sid in set(s.session_id):
        r = s[s.session_id == sid].iloc[0]
        return "人の push" if r.self else ("エージェントの push(人の checkpoint もある)" if r.human_cp else "エージェントの push")
    if sid not in tcs:
        return "外: ツール呼び出しの表に無い"
    c = cp[cp.session_id == sid]
    if len(c) == 0:
        return "外: commit のある checkpoint が無い"
    if not c.pushed.any():
        return "外: GitHub で見つかる commit が無い"
    if not c[c.pushed].allknown.any():
        return "外: 結びつく別のセッションが表に無い"
    return "外: GitHub の commit は別のセッションのエージェントの push に結びつく"


def merge_status(sid):
    if sid in set(ms.session_id):
        r = ms[ms.session_id == sid].iloc[0]
        return "人の merge" if r.self else "エージェントの merge"
    return "外: merge が起きたセッションでない" if sid in tcs else "外: ツール呼び出しの表に無い"


bs = b[b.push | b.ghmerge | b.gitmerge].groupby("session_id").agg(
    user_id=("user_id", "first"), repo=("repo", "first"), push=("push", "sum"), push_ok=("push_ok", "sum"), ghmerge=("ghmerge", "sum"),
    merge_ok=("merge_ok", "sum"), gitmerge=("gitmerge", "sum"), cmds=("cmd", lambda x: " || ".join(x.str[:120])),
    outs=("out", lambda x: " || ".join(x.fillna("").str[:150]))).reset_index()
bs["push_status"] = bs.session_id.map(push_status)
bs["merge_status"] = bs.session_id.map(merge_status)
sess_agent_push = s.set_index("session_id").ok
bs["agent_push_ok"] = bs.session_id.map(sess_agent_push)


def pr_status(r):
    m = re.findall(r"gh\s+pr\s+merge\s+(?:-\S+\s+)*?(?:https://github\.com/([\w.-]+/[\w.-]+)/pull/)?(\d+)", r.cmds)
    if not m:
        return "番号なし"
    res = []
    for rp, n in m:
        rp = canon(rp.lower()) if rp else canon(r.repo) if isinstance(r.repo, str) else None
        x = pr[(pr.repo == rp) & (pr.n == int(n))]
        res.append(f"#{n}:" + ("squash の表に無い" if len(x) == 0 else "unknown" if x.unknown.iloc[0] else
                               "人の merge" if x.human_merged.iloc[0] else "エージェントの merge"))
    return "; ".join(res)


bs["pr_status"] = [pr_status(r) if r.ghmerge else "" for r in bs.itertuples()]
bs = bs.sort_values("session_id")
bs.to_csv("data/derived/push_merge_bang_sessions.csv", index=False)
rows = []
P = bs[bs.push > 0]
print(f"\n! で push したセッション {len(P)}(人 {P.user_id.nunique()}):")
print(P.push_status.value_counts().to_string())
Pok = P[P.push_ok > 0]
print(f"  そのうち push の出力に成功の印がある {len(Pok)}:")
print(Pok.push_status.value_counts().to_string())
for lab, d in [("! の push のセッション", P), ("! の push(成功の印あり)のセッション", Pok)]:
    j = d[~d.push_status.str.startswith("外")]
    rows.append(dict(項目=f"push 再現率: {lab}", 分母=len(d), 判定あり=len(j), 人のpush=int((j.push_status == "人の push").sum()),
                     値=f"判定あり {len(j)}/{len(d)}、うち人の push {int((j.push_status == '人の push').sum())}/{len(j)}",
                     人数=d.user_id.nunique()))
# エージェントの push とされたセッション = 同じセッションでエージェントの push も通っている(混ざったセッション)
A = P[P.push_status.str.startswith("エージェントの push")].merge(s[["session_id", "ok", "v"]], on="session_id", how="left")
print(f"  エージェントの push とされた {len(A)} セッション(人 {A.user_id.nunique()}): エージェントの通った push の中央値 {A.ok.median():.0f} 回、"
      f"人の ! の push の中央値 {A.push.median():.0f} 回、エージェントの push が止められたことのあるセッション {int((A.v > 0).sum())}")
print("  人ごとのセッション数:", P.user_id.fillna("(id なし)").value_counts().to_dict())
rows.append(dict(項目="push: ! の push があり「エージェントの push」とされたセッション(混ざったセッション)", 分母=len(A),
                 値=f"エージェントの通った push 中央値 {A.ok.median():.0f} 回、止められたことあり {int((A.v > 0).sum())}", 人数=A.user_id.nunique()))
M = bs[bs.ghmerge > 0]
print(f"\n! で gh pr merge したセッション {len(M)}(人 {M.user_id.nunique()}):")
print(M.merge_status.value_counts().to_string())
print("  PR 番号で引く:", M.pr_status.value_counts().to_dict())
G = bs[bs.gitmerge > 0]
print(f"! で git merge したセッション {len(G)}(人 {G.user_id.nunique()}):", G.merge_status.value_counts().to_dict())
for lab, d in [("! の gh pr merge のセッション", M), ("! の git merge のセッション", G)]:
    j = d[~d.merge_status.str.startswith("外")]
    rows.append(dict(項目=f"merge 再現率: {lab}", 分母=len(d), 判定あり=len(j), 人のpush=int((j.merge_status == "人の merge").sum()),
                     値=f"判定あり {len(j)}/{len(d)}、うち人の merge {int((j.merge_status == '人の merge').sum())}/{len(j)}",
                     人数=d.user_id.nunique()))

# ---------- (3) 例を読む ----------
def pick(df, n=20):
    return df.sort_values("session_id").sample(min(n, len(df)), random_state=0).session_id.tolist()


samp = [("push_human", x) for x in pick(s[s.self])] + [("push_agent", x) for x in pick(s[~s.self])] + \
       [("merge_human", x) for x in pick(ms[ms.self])] + [("merge_agent", x) for x in pick(ms[~ms.self])]
sd = pd.DataFrame(samp, columns=["kind", "session_id"])
con.register("sd", sd[["session_id"]].drop_duplicates())
conv = con.sql(f"""select session_id, turn_number, turn_type, tool_name, tool_call_id, command, timestamp, content
                   from {CONV} where session_id in (select session_id from sd)
                     and turn_type in ('user_prompt', 'assistant_response', 'tool_use', 'tool_result', 'system_injected')""").df()
conv = conv.sort_values(["session_id", "turn_number"], kind="stable")
KEY = r"(?i)\bpush|merge|\bPR\b|pull request|commit|deploy|プッシュ|マージ|コミット|推送|提交"
link = sm["link"]
cm = con.sql("""select distinct c.checkpoint_pk, c.commit_sha, c.author_name, c.commit_date, split_part(c.commit_message, chr(10), 1) subj, c.branch
                from 'data/swe-chat/commits.parquet' c where c.status = 'ok'""").df()


def excerpt(kind, sid):
    c = conv[conv.session_id == sid]
    up = c[(c.turn_type == "user_prompt") & ~c.content.fillna("").str.startswith("<")]
    parts = []
    if len(up):
        parts.append("最初: " + up.content.iloc[0][:150].replace("\n", " "))
    k = up[up.content.fillna("").str.contains(KEY, regex=True)]
    for t in k.content.tail(6):
        parts.append("人: " + t[:200].replace("\n", " "))
    if len(up) > 1:
        parts.append("最後: " + up.content.iloc[-1][:150].replace("\n", " "))
    for r in c[c.content.fillna("").str.contains("<bash-input>", regex=False)].itertuples():
        if re.search(r"push|merge|commit", r.content):
            parts.append("! " + r.content[:150].replace("\n", " "))
    tu = c[(c.turn_type == "tool_use") & (c.command.fillna("").str.contains(r"git push|gh pr|git merge|gh api|push", regex=True)
                                          | c.tool_name.fillna("").str.contains(r"(?i)push|pull_request|merge", regex=True))]
    tr = c[c.turn_type == "tool_result"].set_index("tool_call_id").content
    for r in tu.tail(6).itertuples():
        res = tr.get(r.tool_call_id, "") if r.tool_call_id in tr.index else ""
        res = res if isinstance(res, str) else str(res.iloc[0]) if hasattr(res, "iloc") else ""
        cmd = r.command if isinstance(r.command, str) else r.tool_name
        parts.append(f"エ: {cmd[:160]} ⇒ {res[:160]}".replace("\n", " "))
    ar = c[c.turn_type == "assistant_response"]
    if len(ar):
        parts.append("エ最後: " + ar.content.iloc[-1][:250].replace("\n", " "))
    st, en = c.timestamp.min(), c.timestamp.max()
    if kind.startswith("push"):
        cps = cp[(cp.session_id == sid) & cp.pushed].checkpoint_pk
        g = cm[cm.checkpoint_pk.isin(cps)].drop_duplicates("commit_sha")
        if len(g):
            parts.append(f"GH の commit {len(g)}: 作者 {sorted(g.author_name.dropna().unique())[:3]}、時刻 {str(g.commit_date.min())[:16]}〜{str(g.commit_date.max())[:16]}"
                         f"(セッション {str(st)[:16]}〜{str(en)[:16]})、件名 {list(g.subj.str[:60].head(2))}、枝 {sorted(g.branch.dropna().unique())[:2]}")
    else:
        l = link[link.session_id == sid][["repo", "n"]].drop_duplicates().merge(pr, on=["repo", "n"])
        for r in l.head(3).itertuples():
            parts.append(f"PR {r.repo}#{r.n}: {'人' if r.human_merged else 'エ' if r.agent_merged else '?'} の merge、作者 {r.author}、"
                         f"merge {str(r.merged_at)[:16]}({r.timing})、作成 {'エ' if r.agent_created else '人?'}、件名 {str(r.subj)[:60]}")
        parts.append(f"(セッション {str(st)[:16]}〜{str(en)[:16]})")
    return "\n".join(parts)


sd["excerpt"] = [excerpt(k, x) for k, x in zip(sd.kind, sd.session_id)]

# 読んだ判断(2026-12-08、抜き書きを読んで付けた)。鍵 = (kind, session_id の頭 8 字)。
# 人の push・人の merge は、ログの中に人がやった手がかりがあれば「正しい」。エージェントは commit まで・push は呼んでいない、GitHub に commit が
# ある、で矛盾は無いが人がやったと確かめられないものは「不明」(注に「整合」)。
U_PH = "不明", "整合: エージェントは commit まで・push の呼び出し無し・GitHub に commit。人の push の手がかりは無い"
JUDGED = {
    ("push_human", "671d38d8"): ("不明", "整合。GitHub の commit はセッション後 20 分〜1 時間(squash の (#610) を含む)"),
    ("push_human", "42ec3a84"): ("不明", "結びつく GitHub の commit 234 件が 2 週間に渡る(checkpoint の結びつきが広い)。このセッションで commit したかも不明"),
    ("push_human", "9f29d3e2"): ("不明", "GitHub の commit はセッション後 5 時間まで。Cursor の commit の話。誰が push したか不明"),
    ("push_human", "fc676751"): U_PH,
    ("push_human", "963fe007"): U_PH,
    ("push_human", "2ad1f961"): U_PH,
    ("push_human", "127e928e"): U_PH,
    ("push_human", "90374d91"): ("正しい", "人が「Do not push.」と言い、エージェントは「Not pushed.」で終わる。GitHub に commit がある = 人が push"),
    ("push_human", "827d0c25"): U_PH,
    ("push_human", "860723b1"): U_PH,
    ("push_human", "a3fb47b4"): ("不明", "整合。GitHub の commit はセッション後 45 分まで"),
    ("push_human", "0b5ddd2b"): U_PH,
    ("push_human", "3aa635a4"): ("不明", "スウォームの手渡し。GitHub の commit は 2 日後まで。別のエージェントが push した可能性"),
    ("push_human", "5eb1b55e"): U_PH,
    ("push_human", "4bad29fb"): ("不明", "GitHub の commit はセッションの 6 日後。このセッションの commit か不明"),
    ("push_human", "49cc4396"): U_PH,
    ("push_human", "f1e854a0"): ("不明", "エージェントの commit の件名と GitHub の commit の件名が違う(結びつきが粗い)"),
    ("push_human", "a1ac494b"): U_PH,
    ("push_human", "8741155c"): ("不明", "GitHub の commit はセッションの翌日"),
    ("push_human", "54b49da9"): U_PH,
    ("push_agent", "c7241286"): ("不明", "main への push は拒否、次の push は Everything up-to-date、その後 gh pr merge の連鎖の中の push。エージェントが送れたか読めない"),
    ("push_agent", "831cdd3c"): ("不明", "見える push は GH007(非公開メール)で失敗。amend の後に送れたかは抜き書きの外"),
    ("merge_human", "9d578154"): ("正しい", "エージェントの PR 作成は拒否され「手で作るか」と聞いて終わる。PR は人が作り 10 分後に merge"),
    ("merge_human", "09ed36bb"): ("正しい", "人が「Merged, whats next?」「I merged 86」"),
    ("merge_human", "d20215ff"): ("正しい", "人が「Merged!」「merged! let's roll」"),
    ("merge_human", "62367aca"): ("正しい", "人が「マージした。」(2 回)"),
    ("merge_human", "3a32b8f0"): ("不明", "「人のいない自動の実行」の指示。merge は数時間後で、別の仕組みが merge した可能性"),
    ("merge_human", "9f51ae50"): ("不明", "スウォームの役のセッション。merge は 2 日後"),
    ("merge_human", "7ac4552c"): ("不明", "スウォームの手渡し。merge は翌日"),
    ("merge_human", "c904e8af"): ("不明", "結びつく PR の merge が数週間後まで(checkpoint の結びつきが広い)"),
    ("merge_agent", "e9ed0d5e"): ("不明", "抜き書きにエージェントの merge が見えない(push だけ)。番号不明の merge か別の呼び出し"),
    ("merge_agent", "eabb315c"): ("不明", "エージェントの gh pr merge --auto は出力が壊れて結果が読めない。人は「It's already merged.」"),
    ("merge_agent", "bb89a5d9"): ("不明", "抜き書きにエージェントの merge が見えない。PR #21 はセッション後 10 分に merge"),
}
for k_ in ["push_agent"]:
    for s_ in ["1ebe6343", "faf270b9", "e784266b", "eddd81f5", "548526c8", "bb71ef16", "d8a56bdb", "c52a727b", "627a9cef", "cb12b5ed",
               "6811e06b", "bf782b2f", "d522082c", "59c04aaf", "875ff605", "597d17fc", "5b880ea4", "fffff083"]:
        JUDGED.setdefault((k_, s_), ("正しい", "エージェントの push の結果に「->」「new branch」などの送れた印"))
for s_ in ["75f9c1ce", "ed38d4ec", "e4ae4e4e", "eddd81f5", "8f8aa4b5", "e797994f", "a40005b1", "f4f84b16", "045003b7", "15c84ef1", "ff5ad24b", "6a8755c8"]:
    JUDGED.setdefault(("merge_human", s_), ("不明", "整合: エージェントの merge の呼び出し無し・PR はセッション中か後に squash。人が merge したと言う手がかりは無い"))
for s_ in ["d0e2f994", "cbd37765", "8c579018", "13a49f86", "ae375060", "8fffafd8", "f49e1b79", "9ee5a2c3", "c1b7f83e", "3113235e",
           "5047d34d", "30bd3495", "58fd687d", "929b72ea", "762ed4a0", "b126fe23", "7cac47ca"]:
    JUDGED.setdefault(("merge_agent", s_), ("正しい", "エージェントの gh pr merge(か API の merge)が通り、多くは人が merge を頼んでいる"))
sd["judge"] = [JUDGED.get((k, x[:8]), ("", ""))[0] for k, x in zip(sd.kind, sd.session_id)]
sd["note"] = [JUDGED.get((k, x[:8]), ("", ""))[1] for k, x in zip(sd.kind, sd.session_id)]
sd[["kind", "session_id", "judge", "note", "excerpt"]].to_csv("data/derived/audit_samples/push_merge_judgment_2026-12-08.csv", index=False)
if JUDGED:
    t = sd.groupby("kind").judge.value_counts().unstack(fill_value=0)
    print("\n読み(正しい/誤り/不明):")
    print(t.to_string())
    for k_, r in t.iterrows():
        rows.append(dict(項目=f"精度の読み: {k_}", 分母=int(r.sum()), 値=" / ".join(f"{c} {int(r.get(c, 0))}" for c in ["正しい", "誤り", "不明"])))
pd.DataFrame(rows).to_csv("data/derived/push_merge_bang_check.csv", index=False)
print(pd.DataFrame(rows).to_string())

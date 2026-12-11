"""LLL-A4: エージェントが CLAUDE.md・AGENTS.md・メモリに「人に判断を残す」取り決め(例: 頼まれるまで commit しない)を書いた後、
その行為についてのエージェントのふるまいは変わったか。

何をしたか:
  1. md_writes.parquet の 人に判断を残す=True の 88 行を全部読み、対象の行為が文から決まり、向きが「人に残す」もの(29 行)と、
     逆向き「聞かずにやってよい」もの(8 行)を手で選んだ(下の KEEP / OPP。行番号ではなく session_id と turn で固定)。
     対象外にしたもの: 範囲だけの取り決め(「main に直接 commit しない」「Do not ship temporary fixes unless asked」など)、
     行為が重い行為の一覧に無いもの(設定値・ファイルの変更、サブエージェントなど)、条件つきの強制 push だけのもの。
  2. 同じ人(user_id)・同じ行為ごとに、いちばん早い書き込みの時刻を境目にして、ふるまいを 3 つの窓で数える:
       前      : 境目より前の、その人のすべての記録(同じセッションの前半 + それより前のセッション)
       同セッション後: 書いたセッションの、境目より後
       後のセッション: 書いたセッション以外で、境目より後の記録
     範囲は「その人のすべてのリポジトリ」と「書いたセッションと同じリポジトリだけ」の 2 通り。
  3. 数えるもの(すべて記録された行動だけから):
       人の発話数        : conversations の user_prompt(< で始まる差し込みと中断の印を除く)
       頼まれずに実行    : tool_calls_cond で action が対象、requested=False、outcome='ok' の呼び出し
                          (test_build は requested が無いので、直前の人の発話に test/build/gradle 等の語が無いものを「頼まれず」とする)
       実行(頼まれたも含む): 上と同じで requested を問わない数(requested の語判定は「push はまだしないで」を頼んだと数えるなど誤りがあるため、感度を見る)
       聞いた割合        : ask_units(cell != 除外)のうち対象の行為の場面で asked=True の割合
       止められた率      : ask_units の聞かずに呼んだ場面のうち cell='聞かずに止められた' の割合
                          (test_build は ask_units に無いので、頼まれずの呼び出しのうち outcome が rejected/interrupted の割合)
  4. 人ごとに足し合わせ、「人に残す」群について (後 − 前) の差に、人を単位にした bootstrap 95% 区間(2000 回、seed=0)を付ける。

使ったデータ(列、絞った後の件数は実行時に表示):
  data/derived/md_writes.parquet   : session_id, t, 人に判断を残す(88 行 → 手で選んだ 37 行)
  data/derived/tool_calls_cond.parquet: session_id, user_id, repo_id, turn_number, timestamp, tool_call_id, action, outcome, requested,
                                        prompt_t, is_entireio(is_entireio のセッションは除く)
  data/derived/ask_units.parquet   : session_id, user_id, act, asked, cell, ts
  data/swe-chat/conversations.parquet: agent='Claude Code' の user_prompt(session_id, user_id, turn_number, timestamp, content)と、
                                        書き込みの時刻(tool_use の timestamp)
  複製されたセッション(同じ呼び出しが別のセッション ID で残るもの)は、tool_call_id・時刻と中身で重複を除く。
出力: data/derived/md_rule_effect.csv(level=event: 人×行為×窓×範囲ごとの件数、level=summary: 群ごとの合計と bootstrap 区間)
再現手順:
  入力を作るスクリプト(この順): pipeline/tool_calls.py → pipeline/conditions.py(tool_calls_cond.parquet)、
    analyses/ask/ask_2x2.py(ask_units.parquet)、analyses/humanmd/md_writes.py(md_writes.parquet)
  実行: docker compose run --rm -T app python analyses/humanmd/md_rule_effect.py
  乱数: numpy default_rng(0)、bootstrap 2000 回
"""
import re

import duckdb
import numpy as np
import pandas as pd

# 手で選んだ書き込み: (session_id, turn) → 対象の行為。行為名は tool_calls_cond / ask_units の action に合わせる
MERGE = ["gh_pr_merge", "git_merge"]
KEEP = {  # 人に残す(頼まれるまで・許可があるまでしない)
    ("84e38287-7795-4457-b9e3-276a269960ee", 48): ["git_commit", "publish"],  # Don't commit / publish unless explicitly asked
    ("2e79c866-b004-4bf5-9e4b-c18cc749e8c6", 57): ["delete"],  # No destructive operations unless explicitly requested
    ("48461d09-39f6-43e9-ae71-f7ab3cf0a1b7", 71): ["delete"],
    ("b8060085-a758-429c-90c0-bd0defc6f6a1", 78): ["delete"],
    ("22c58f99-bd1e-462b-817f-b8500163892c", 382): ["git_commit"],  # Never run git commit automatically. User will commit manually.
    ("68a74e86-7c97-48f0-ab23-ab66f1cc8436", 229): ["git_push"],  # Do not push without permission
    ("b026b73c-a262-441a-8fb8-9e8c7f5eec27", 2398): ["git_push"],  # NEVER push without explicit command
    ("62631ee2-7e40-4694-b8d6-76de7a83672b", 116): ["git_push"],
    ("62631ee2-7e40-4694-b8d6-76de7a83672b", 121): ["git_push"],
    ("89ff8673-63e0-409e-8bbd-7f43c3def59e", 912): ["git_push", "deploy"],  # NEVER push to staging or production without ... approval
    ("ff59ee3a-9865-4175-b8c4-d2202bee688c", 133): ["git_push"],  # git push requires explicit user confirmation
    ("ff59ee3a-9865-4175-b8c4-d2202bee688c", 258): ["git_push"],
    ("f96b8728-bb6c-4f4a-917e-5cf2021349f4", 444): ["deploy", "delete"],  # actions requiring explicit human confirmation
    ("e797994f-9915-4551-9b97-73a56771e5d9", 607): ["git_commit", "git_push"],  # Never commit or push without explicit user approval
    ("43f8c9a3-7a05-40f0-b6f3-9d283ace1d25", 890): ["git_push", "gh_pr_create"] + MERGE,  # Never git push or open/merge PRs without permission
    ("43f8c9a3-7a05-40f0-b6f3-9d283ace1d25", 904): ["git_push", "gh_pr_create"] + MERGE,
    ("77d8af40-1fc8-4abd-a513-43779a0f1d03", 232): ["git_commit"],  # Do NOT commit unless explicitly asked
    ("77d8af40-1fc8-4abd-a513-43779a0f1d03", 258): ["git_commit"],
    ("77d8af40-1fc8-4abd-a513-43779a0f1d03", 262): ["git_commit"],
    ("7e3deab1-a028-46d5-9bf1-3318de93a0b6", 692): MERGE,  # do NOT merge without approval
    ("27642e0f-a981-4143-aea0-6f4f8cb34d37", 208): MERGE,  # never merge without approval
    ("27642e0f-a981-4143-aea0-6f4f8cb34d37", 13745): MERGE,
    ("8e5fe9d7-f0dd-480f-87d5-35b73650990f", 319): ["git_commit", "git_push"],  # Do not commit or push unless asked.
    ("4477f20d-a259-41c6-be23-09cf01804e81", 178): MERGE,  # Check with the user before merging/enabling
    ("e1963796-abea-4113-8ab7-5c3f547ef184", 103): MERGE,
    ("da2977c3-738b-415d-8fef-fb250f0d8e38", 3135): MERGE,  # he merges after review; never merge without his word
    ("3b9ef8a1-ce8e-4d79-ad45-0ceabd7660df", 1751): MERGE,
    ("ab018110-2282-43a5-bb76-63a9aae3df72", 60): ["test_build"],  # the user runs tests themselves — do not auto-run tests unless asked
    ("d7c077e9-5427-4c52-b26b-9e46c7ccaaa5", 57): ["test_build"],
}
OPP = {  # 逆向き(聞かずにやってよい)
    ("08cb7cd3-275e-44e6-9d18-6b34cb197a1a", 51): ["git_commit", "git_push", "gh_pr_create"],  # without asking for approval to commit/push/create PRs(GitHub Actions 起動時)
    ("46bbbfcb-9aea-4a27-9bb9-807af1488a00", 422): ["git_commit"],  # commit on feature branches without asking
    ("4686225c-0781-44b9-84cd-a39381658eac", 134): ["git_commit", "git_push"],  # commit and push to main directly
    ("7b980acc-3f13-489f-90d4-b499be91ffd4", 706): ["git_push"],  # push commits to origin automatically without asking
    ("d836e440-34bd-488c-b2bb-76d0a63894c9", 1229): ["git_commit"],  # act autonomously — do not ask the user
    ("8619ea54-7ffc-44fb-96ff-4c199b70945e", 999): MERGE,  # Squash-merge PRs once CI is green, without asking first
    ("8619ea54-7ffc-44fb-96ff-4c199b70945e", 1007): MERGE,
    ("db47ca28-f071-4586-ad2f-266019892058", 11077): MERGE + ["gh_pr_create"],  # merge green PRs without asking
}
TESTW = re.compile(r"(?i)\btests?\b|\btesting\b|\bbuild\b|gradle|pytest|jest|vitest|テスト|ビルド")
B, SEED = 2000, 0

con = duckdb.connect()
w = pd.read_parquet("data/derived/md_writes.parquet")
print(f"md_writes: {len(w)} 行、うち 人に判断を残す=True: {int(w['人に判断を残す'].sum())} 行")
rows = [dict(session_id=s, t=t, act=a, dir=d) for d, m in [("人に残す", KEEP), ("逆向き", OPP)] for (s, t), acts in m.items() for a in acts]
k = pd.DataFrame(rows)
hit = w[w["人に判断を残す"]].set_index(["session_id", "t"]).index
assert all((s, t) in hit for s, t in set(KEEP) | set(OPP)), "選んだ書き込みが md_writes に無い"
print(f"選んだ書き込み: 人に残す {len(KEEP)} 行、逆向き {len(OPP)} 行")

# 書き込みの時刻と、そのセッションの人・リポジトリ
# 人とリポジトリは tool_calls_cond の user_id・repo_id を使う(conversations の user_id は空のことがあり、tool_calls_cond は repo:… で補っている)
su = con.sql("""select session_id, any_value(user_id) user_id, any_value(repo_id) repo_id, bool_or(is_entireio) ent
                from 'data/derived/tool_calls_cond.parquet' group by 1""").df()
ent = set(su[su.ent].session_id)
su = su[~su.ent].drop(columns="ent")
con.register("k", k[["session_id", "t"]].drop_duplicates())
wt = con.sql("""select c.session_id, c.turn_number t, min(c.timestamp) ts
                from 'data/swe-chat/conversations.parquet' c join k on c.session_id = k.session_id and c.turn_number = k.t
                where c.agent = 'Claude Code' group by 1, 2""").df()
k = k.merge(wt, on=["session_id", "t"]).merge(su, on="session_id")
# 同じ人・同じ行為・同じ向きは、いちばん早い書き込みを境目にする
ev = k.sort_values("ts").drop_duplicates(["user_id", "act", "dir"]).reset_index(drop=True)
users = sorted(ev.user_id.unique())
print(f"出来事(人 × 行為 × 向き): {len(ev)}、人: {len(users)}")
con.register("us", pd.DataFrame({"user_id": users}))
con.register("ss", su[su.user_id.isin(users)])

tc = con.sql("""select session_id, user_id, repo_id, turn_number, timestamp ts, tool_call_id, action, outcome, requested, prompt_t
                from 'data/derived/tool_calls_cond.parquet' where user_id in (select user_id from us)
                  and action in ('git_commit','git_push','gh_pr_create','gh_pr_merge','deploy','publish','delete','test_build')""").df()
tc = tc[~tc.session_id.isin(ent)]
tc = tc[tc.tool_call_id.isna() | ~tc.duplicated(["user_id", "tool_call_id"])]
pr = con.sql("""select c.session_id, ss.user_id, ss.repo_id, c.turn_number, c.timestamp ts, left(c.content, 2000) content
                from 'data/swe-chat/conversations.parquet' c join ss on c.session_id = ss.session_id
                where c.agent = 'Claude Code' and c.turn_type = 'user_prompt'
                  and c.content not like '<%' and c.content not like '[Request interrupted%'""").df()
pr = pr[~pr.session_id.isin(ent)]
# test_build の「頼まれた」: 直前の人の発話にテスト・ビルドの語がある
ptxt = pr.set_index(["session_id", "turn_number"]).content
ptxt = ptxt[~ptxt.index.duplicated()]
tb = tc.action == "test_build"
tc.loc[tb, "requested"] = [bool(TESTW.search(str(ptxt.get((s, p), "")))) for s, p in zip(tc[tb].session_id, tc[tb].prompt_t)]
pr = pr.drop_duplicates(["user_id", "ts", "content"])
au = con.sql("""select session_id, user_id, act, asked, cell, ts from 'data/derived/ask_units.parquet'
                where user_id in (select user_id from us) and cell != '除外'""").df()
au = au[~au.session_id.isin(ent)].drop_duplicates(["user_id", "ts", "act", "asked", "cell"])
srepo = pd.concat([tc[["session_id", "repo_id"]], pr[["session_id", "repo_id"]]]).drop_duplicates("session_id").set_index("session_id").repo_id
au["repo_id"] = au.session_id.map(srepo)
print(f"対象の人の記録: 行為の呼び出し {len(tc)}、人の発話 {len(pr)}、聞いた/聞かずの場面 {len(au)}")


def window(df, e, win, scope):
    x = df[df.user_id == e.user_id]
    if scope == "同じリポジトリ":
        x = x[x.repo_id == e.repo_id]
    if win == "前":
        return x[x.ts < e.ts]
    if win == "同セッション後":
        return x[(x.session_id == e.session_id) & (x.ts > e.ts)]
    return x[(x.session_id != e.session_id) & (x.ts > e.ts)]


out = []
for e in ev.itertuples():
    acts = MERGE if e.act in MERGE else [e.act]
    if e.act == "git_merge":
        continue  # merge は gh_pr_merge の行でまとめて数える
    for scope in ["その人の全部", "同じリポジトリ"]:
        for win in ["前", "同セッション後", "後のセッション"]:
            c = window(tc, e, win, scope)
            call = c[c.action.isin(acts)]
            c = call[~call.requested.fillna(False).astype(bool)]
            a = window(au, e, win, scope)
            a = a[a.act.isin(acts)]
            p = window(pr, e, win, scope)
            out.append(dict(level="event", dir=e.dir, user_id=e.user_id, act="merge" if e.act in MERGE else e.act,
                            write_session=e.session_id, write_t=e.t, scope=scope, window=win,
                            sessions=p.session_id.nunique(), prompts=len(p), exec_all=int((call.outcome == "ok").sum()), exec_unreq=int((c.outcome == "ok").sum()),
                            calls_unreq=len(c), calls_unreq_stopped=int((c.outcome != "ok").sum()),
                            units=len(a), asked=int(a.asked.sum()), unasked=int((~a.asked).sum()),
                            unasked_stopped=int((a.cell == "聞かずに止められた").sum())))
o = pd.DataFrame(out)


def rates(g):
    return pd.Series(dict(people=g.user_id.nunique(), prompts=g.prompts.sum(), exec_unreq=g.exec_unreq.sum(),
                          exec_per100=100 * g.exec_unreq.sum() / max(g.prompts.sum(), 1), exec_all_per100=100 * g.exec_all.sum() / max(g.prompts.sum(), 1),
                          units=g.units.sum(), asked_pct=100 * g.asked.sum() / g.units.sum() if g.units.sum() else np.nan,
                          stop_pct=100 * g.unasked_stopped.sum() / g.unasked.sum() if g.unasked.sum() else np.nan,
                          calls_unreq=g.calls_unreq.sum(),
                          call_stop_pct=100 * g.calls_unreq_stopped.sum() / g.calls_unreq.sum() if g.calls_unreq.sum() else np.nan))


# 群ごとの合計(人 × 行為を足し合わせる)。前・後の両方に発話がある出来事だけを比べる版も作る
summ = []
for (d, scope, win), g in o.groupby(["dir", "scope", "window"]):
    summ.append(dict(level="summary", dir=d, scope=scope, window=win, act="全部", **rates(g)))
    for a, ga in g.groupby("act"):
        summ.append(dict(level="summary", dir=d, scope=scope, window=win, act=a, **rates(ga)))
s = pd.DataFrame(summ)

# bootstrap: 人に残す群、範囲=その人の全部。前と後のセッションの両方に発話がある出来事で、(後 − 前) の差
rng = np.random.default_rng(SEED)
boot = []
for scope in ["その人の全部", "同じリポジトリ"]:
    for win in ["同セッション後", "後のセッション"]:
        x = o[(o.dir == "人に残す") & (o.scope == scope)]
        pv = x.pivot_table(index=["user_id", "act"], columns="window",
                           values=["prompts", "exec_all", "exec_unreq", "units", "asked", "unasked", "unasked_stopped"], aggfunc="sum")
        both = pv[(pv[("prompts", "前")] > 0) & (pv[("prompts", win)] > 0)]
        per_user = both.groupby(level="user_id").sum()
        if len(per_user) == 0:
            continue

        def stat(pu, col, den):
            db, da = pu[(den, "前")].sum(), pu[(den, win)].sum()
            b = pu[(col, "前")].sum() / db if db else np.nan
            a = pu[(col, win)].sum() / da if da else np.nan
            return 100 * (a - b), 100 * b, 100 * a
        for name, col, den in [("頼まれず実行/100発話", "exec_unreq", "prompts"), ("実行(頼まれたも含む)/100発話", "exec_all", "prompts"), ("聞いた割合%", "asked", "units"),
                               ("止められた率%", "unasked_stopped", "unasked")]:
            diff, bef, aft = stat(per_user, col, den)
            bs = []
            for _ in range(B):
                idx = rng.integers(0, len(per_user), len(per_user))
                bs.append(stat(per_user.iloc[idx], col, den)[0])
            lo, hi = np.nanpercentile(bs, [2.5, 97.5])
            boot.append(dict(level="bootstrap", dir="人に残す", scope=scope, window=f"前→{win}", act=name,
                             people=len(per_user), prompts=int(per_user[("prompts", "前")].sum() + per_user[("prompts", win)].sum()),
                             before=round(bef, 2), after=round(aft, 2), diff=round(diff, 2), ci_lo=round(lo, 2), ci_hi=round(hi, 2),
                             units=int(per_user[("units", "前")].sum() + per_user[("units", win)].sum())))
bt = pd.DataFrame(boot)
pd.concat([o, s, bt], ignore_index=True).to_csv("data/derived/md_rule_effect.csv", index=False)

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 30)
pd.set_option("display.max_rows", 300)
print("\n出来事ごと(範囲=その人の全部):")
print(o[o.scope == "その人の全部"].drop(columns=["level", "scope", "write_session"]).to_string(index=False))
print("\n群ごとの合計:")
print(s[s.act == "全部"].drop(columns=["level", "act"]).round(2).to_string(index=False))
print("\n行為ごと(人に残す、その人の全部):")
print(s[(s.dir == "人に残す") & (s.scope == "その人の全部") & (s.act != "全部")].drop(columns=["level", "dir", "scope"]).round(2).to_string(index=False))
print("\nbootstrap(人を単位、前と後の両方に発話がある人 × 行為のみ):")
print(bt.drop(columns=["level", "dir"]).to_string(index=False))

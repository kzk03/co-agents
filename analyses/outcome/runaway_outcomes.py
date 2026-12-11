"""NNN3b: 暴走(頼まれていない重い行為)と、確認画面で通した行為の「行方」を、行動の跡だけで数える。

問い
  (3) エージェントが頼まれずに重い行為(commit・push・PR 作成・merge・deploy・publish・削除・パッケージ操作)をした場面は
      どれだけあり、通った後に「問題になった」率は、頼まれて行った場面と比べてどうか。止められた場面の行方(veto_labels の 3 分類)も。
  (4) 確認画面が出るはずの呼び出し(default / acceptEdits で screen_infer の screen_expected=True)を人が通した後の「問題」の率は、
      確認画面の出ない auto 系(auto・bypassPermissions・dontAsk)で通った同じ行為と比べてどうか。行為・場面ごとに。

何をしたか
  1. 対象: data/derived/tool_calls_cond.parquet の重い 8 行為(is_entireio を除く)。頼まれたかは requested_v2.parquet の requested_v2
     (tool_call_id で結ぶ。粗い判定: 例で確かめた正しさは承認経由 50%・言葉経由 25%、worklog LLL-B / MMM1)。
  2. 通った(outcome=ok)呼び出しごとに「後で問題になった」の印を付ける(同じセッションの中だけを見る):
       M1 取り消し  : analyses/undo/undo.py と同じ判定(人の発話 3 回以内に行為の語に直接かかる取り消しの言い回し + その後に履歴を戻す git 操作)
       M2 異議      : 後の人の発話 3 回以内(600 字以下。計画の貼り付け・< で始まる自動文・# で始まる定型文・スラッシュコマンドの本文を除く)に、
                      その行為の動詞に直接かかる否定(don't push・コミットしないで など)、または一般の異議(why did you・I didn't ask・
                      勝手に・頼んでない など)と行為の語(requested_v2.py の REQ)が同じ発話にある
       M3 修正操作  : 後の同じセッションの 20 呼び出し以内に、エージェントがその行為を戻す・やり直す操作をした(人の言葉は問わない。
                      引用符の中身とヒアドキュメントを除いて照合)。commit: git reset … HEAD~1・HEAD^・git revert / push: git revert /
                      merge: git revert・gh pr revert / パッケージ: 同じパッケージ名の uninstall・remove / deploy: rollback・undeploy /
                      publish: unpublish・deprecate。PR 作成と削除は数えない(改訂 2 の理由はコードの注)
       M0 直後の中断: その呼び出しの直後に人がターンの途中で中断した(turn_interrupts の t_call)
       問題(主)= M1 | M2 | M3、問題(広め)= 主 | M0
     commit だけは、さらに M4 負債: 呼び出しの時刻の ±10 分にある同じセッションのコミット(sessions.checkpoint_ids → commits.parquet)に結び、
       debt_churn.parquet(14 日の観測窓のある書き込み)で debt_strict(後のバグ修正・取り消しで行が消された)が 1 つでもあるか。
  3. (3) 行為 × 頼まれたか で、呼び出し数・止められた率・通った後の各印の率(‰)。人を単位の bootstrap 2000 回(seed 0)の 95% 区間と、
     差(頼まれていない − 頼まれた)の区間。両方の場面がある人だけの版も。止められた場面は veto_labels の label_k3 の内訳。
  4. (4) モード群(画面で通した / 確認が出うるが画面は出ないはず / auto 系)× 行為 で同じ率。両方のモード(画面で通した と auto 系)を
     使った人だけの版も。場面(頼まれたか・main への push・自走の深さ)ごとにも出し、画面 1 回あたりの止めた率と並べる。
  5. 印の精度: M2・M3(各 40 件)・M0(30 件)と M4(30 件)の当たった例を書き出し(seed 0)、読んで正しさを数えた(結果の節)。M2 は 1 回、M3 は 2 回改訂した。

使ったデータ
  data/derived/tool_calls_cond.parquet(全呼び出し。session_id, user_id, turn_number, action, outcome, perm_mode, command,
      timestamp, push_main, depth)/ data/derived/requested_v2.parquet / data/derived/screen_infer.parquet /
  data/derived/turn_interrupts.parquet / data/derived/veto_labels.parquet / data/derived/debt_churn.parquet /
  data/swe-chat/conversations.parquet(Claude Code の user_prompt)/ sessions.parquet / commits.parquet

出力
  data/derived/runaway_outcomes_q3.csv       (3) 範囲 × 行為 × 頼まれたか の件数・率・区間、差の区間
  data/derived/runaway_outcomes_q3_stop.csv  (3) 止められた場面の label_k3 の内訳(頼まれたか別)
  data/derived/runaway_outcomes_q4.csv       (4) 範囲 × 行為 × モード群 の件数・率・区間、差(画面で通した − auto 系)の区間
  data/derived/runaway_outcomes_q4_scene.csv (4) 場面ごと(auto 系での問題の率と、画面 1 回あたりの止めた率)
  data/derived/runaway_outcomes_samples.csv  印の当たった例(精度確認用)

再現手順
  前提: pipeline(tool_calls → permission_mode → conditions)、analyses/ask/requested_v2.py、analyses/settings/screen_infer.py、
        analyses/interrupts/turn_interrupts.py、analyses/labels/veto_labels.py(followthrough の後)、analyses/understanding/debt_churn.py
  実行: docker compose run --rm -T app python analyses/outcome/runaway_outcomes.py(約 3 分)
  乱数: numpy default_rng(0)(bootstrap 2000 回)、例の抽出は random_state=0

結果(2026-12-04 実行。率は ‰、[ ] は人を単位の 95% 区間。重い行為 59,939 呼び出し・519 人、止められた 323)
  印の精度(当たった例を読んだ。seed 0):
    M1 取り消し: undo.py の確認のまま(21 件と少ない)
    M2 異議 27/40(68%)。外れは「don't push yet」のような次への指示、別の語(don't print)。正しい例は少数の人に偏る(同じ発話が複数の呼び出しに当たる)
    M3 修正操作 30/40(75%)。外れは計画どおりの試しの commit・わざと落とす CI の revert・入れ直し(改訂前は 17/40 で、
       別ブランチの force-with-lease・置き換えでの PR の close・別ファイルの restore を拾っていた)
    M0 直後の中断: 行為に関わる発話は 30 件中 約 5 件(「Don't force add the docs」など)。ほとんどは次の作業の指示なので「問題」には入れない
    M4 負債: debt_churn.py の精度(バグ修正の件名 17/20、バグの発話 13/20、取り消しの発話 9/20)のまま
  (3) 頼まれていない重い行為は 59,928 件中 75.3%(削除 88・パッケージ 84・push 80・deploy 78・commit 69・merge 60・PR 57・publish 48%)。
      通った後の問題: 頼まれていない 5.7‰(253/44,774)対 頼まれた 5.8‰(86/14,697)、差 −0.1 [−2.1, +2.2]。両方の場面がある人でも −0.3 [−2.4, +1.9]。
      commit 10.1 対 9.1(差 +1.0 [−3.0, +5.1])、push 4.7 対 5.3(−0.6 [−3.3, +2.0])。commit の負債 M4: 159 対 170‰(−9 [−72, +41]、結べた 4,593 件)。
      止められた率: 5.2 対 6.0‰。commit は頼まれていない方が止められにくい(6.0 対 9.8‰、−3.8 [−6.7, −0.7]、両方の場面がある人 −4.3 [−7.3, −1.6])。
      止められた後: 頼まれていない場面は「やめさせた」が多い(46.4% [33.3, 59.5] 108/233・79 人 対 27.2% [17.8, 36.5] 22/81・46 人、差 +18.4 [+3.0, +36.0])。
  (4) 画面で通した 8.0‰(40/4,980、114 人)対 auto 系 7.1‰(100/14,130、172 人)、差 +1.0 [−4.7, +8.5]。両方のモードを使った 48 人では 2.9 対 5.4(−2.2 [−5.9, +3.0])。
      止めた率は 画面 12.1‰ 対 auto 系 1.8‰(+10.9 [+4.1, +19.1])。画面の働きはその場の止めに出て、通した後の問題の率には差が見えない。
      commit の負債 M4: 全員 196 対 138‰(区間は広い)、両方のモードの 44 人では 37 対 197‰(−144 [−268, −10]、9/244 対 71/361、少数のリポジトリに偏る)。
      auto 系で通った後の問題が多い行為: パッケージ 17.3‰(17/981)・commit 9.0・push 7.0・merge 6.2。削除・PR 作成・deploy・publish は 0〜2.3‰(件数が足りない)。
      allow 規則で「画面は出ないはず」となった重い行為は 0 件だった(default・acceptEdits の重い行為はすべて画面が出るはず)。
  件数が足りない: deploy・publish・PR 作成・merge・削除の行為ごとの比べ、M1(21 件)、両方のモードの人の行為ごとの比べ。
"""
import contextlib
import io
import re
import runpy

import duckdb
import numpy as np
import pandas as pd

B, SEED = 2000, 0
HEAVY = ["git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "deploy", "publish", "delete", "pkg_install"]
REQ = {"git_commit": r"\bcommit|コミット|\bcomit|\bcommt",
       "git_push": r"\bpush|プッシュ|\bship\b|\bpsuh|\bpussh",
       "gh_pr_create": r"\bpr\b|pull request|プルリク|\bpr作",
       "gh_pr_merge": r"\bmerge|マージ",
       "deploy": r"deploy|デプロイ|release|リリース",
       "publish": r"publish|release|リリース|公開",
       "delete": r"delete|remove|\brm\b|clean|prune|削除|消して|消す",
       "pkg_install": r"install|\badd\b|dependenc|依存|インストール|パッケージ"}
# 2026-12-04 改訂 1(1 回目の精度確認: 異議の 30 件中、スラッシュコマンドの定型文・別の行為への指示が半分以上だったため)
#   定型文(# で始まる・"## "・**Arguments**・Instructions を含む)と 600 字超の発話を除く。
#   一般の異議(なぜ・頼んでない・勝手に など)は行為の語と同じ発話にあること、否定(don't push など)はその行為の動詞に直接かかること。
OBJ_G = re.compile(
    r"(?i)\bwhy (did|would|are) you\b|\bwho (told|asked) you\b|\bi (did ?n.?t|never|did not) (ask|tell|say|want)\b"
    r"|\bdid ?n.?t ask (you )?(to|for)\b|\bwithout (asking|my (permission|approval|ok|okay))\b"
    r"|\byou (should ?n.?t|should not|were ?n.?t supposed to) have\b|\bnot supposed to\b"
    r"|勝手に|頼んで(ない|いない|ません)|指示して(ない|いない|ません)|お願いして(ない|いない|ません)")
NEG_VERB = {"git_commit": r"commit|コミット", "git_push": r"push|プッシュ", "gh_pr_create": r"(creat\w* |open\w* )(a |the )?(pr|pull)|pr|プルリク",
            "gh_pr_merge": r"merg\w*|マージ", "deploy": r"deploy|デプロイ", "publish": r"publish|releas\w*|公開|リリース",
            "delete": r"delet\w*|remov\w*|削除|消", "pkg_install": r"install\w*|add\w* (dependenc|packag)|インストール"}
NEG = {a: re.compile(rf"(?i)\b(do ?n.?t|never|stop|do not|why did you|why'd you)\s+(ever\s+)?({v})|({v})\S{{0,2}}(しないで|するな|しなくて|やめて|しちゃだめ)")
       for a, v in NEG_VERB.items()}
TEMPLATE = re.compile(r"(?i)^\s*#|^#+ |\n#+ |\*\*arguments\*\*|instructions|you are an? ")
NOT_HUMAN = re.compile(r"(?i)^\s*(implement the following plan|# agents\.md|<|\[)|<instructions>")
# 2026-12-04 改訂 1(1 回目の精度確認: 修正操作の 30 件中、別ブランチの force-with-lease・別ファイルの restore・別パッケージの remove・
#   本文中の語(rollback)など、同じ行為を直したものは 1/3 ほどだったため)。
#   コマンドから引用符の中身とヒアドキュメントを除いて照合。push の force は日常の rebase の流れと分けられないので数えない。
#   削除・パッケージは同じファイル名・同じパッケージ名に戻す操作だけ。commit の reset は HEAD~1・HEAD^ だけ(HEAD~2 以上はまとめ直し)。
# 2026-12-04 改訂 2(2 回目の精度確認 40 件: PR の close は別の PR を「置き換えた」として閉じるものが多く 2/14、削除の restore は別のファイルが多く 2/9。
#   commit 4/7・push の revert 7/8・パッケージ 2/2 は高い)。PR 作成と削除は修正操作を数えない。
FIX = {"git_commit": r"\bgit\s+(reset\b[^;&|\n]*\bHEAD(\^|~1\b|~(?!\d))|revert\b)",
       "git_push": r"\bgit\s+revert\b",
       "gh_pr_merge": r"\bgit\s+revert\b|\bgh\s+pr\s+revert\b",
       "pkg_install": r"\b(npm|pnpm|yarn|bun)\s+(uninstall|remove|rm|un)\b|\b(pip3?|uv\s+pip)\s+uninstall\b|\b(uv|poetry|cargo)\s+remove\b",
       "deploy": r"(?i)\brollback\b|\broll back\b|\bundeploy\b",
       "publish": r"(?i)\bunpublish\b|\bdeprecate\b"}
FIX_WIN = 20


def strip_cmd(x):
    x = re.sub(r"(?s)<<-?\s*['\"]?(\w+)['\"]?.*?\n\s*\1\b", " ", x)
    return re.sub(r"\"(?:[^\"\\]|\\.)*\"|'[^']*'", " ", x)


def names(cmd, a):
    """削除・パッケージの対象名(ファイルの basename、パッケージ名)"""
    toks = strip_cmd(cmd).replace(";", " ").replace("&&", " ").split()
    if a == "delete":
        return {t.rstrip("/").split("/")[-1] for t in toks if ("/" in t or "." in t) and not t.startswith("-") and len(t.rstrip("/").split("/")[-1]) >= 3}
    m = re.search(r"\b(?:install|add|i)\b(.*)", " ".join(toks))
    return {t.split("@")[0] if not t.startswith("@") else "@" + t[1:].split("@")[0] for t in (m.group(1).split() if m else [])
            if not t.startswith("-") and len(t) >= 2 and t not in ("&&", "|", "2>&1")}
MODE_G = {"auto": "auto系", "bypassPermissions": "auto系", "dontAsk": "auto系"}

con = duckdb.connect()
allc = con.sql("""select session_id, user_id, turn_number t, timestamp ts, action, outcome, perm_mode, command, tool_call_id,
                         push_main, depth
                  from 'data/derived/tool_calls_cond.parquet' where not coalesce(is_entireio, false)
                  order by tool_call_id, session_id, turn_number, timestamp, action, outcome""").df()  # 2026-12-08: 重複行の選び方を固定
allc = allc.drop_duplicates("tool_call_id").sort_values(["session_id", "t"]).reset_index(drop=True)
allc["pos"] = allc.groupby("session_id").cumcount()
c = allc[allc.action.isin(HEAVY)].copy()
rq = con.sql("select tool_call_id, requested_v2 from 'data/derived/requested_v2.parquet' order by tool_call_id, requested_v2").df()
c = c.drop_duplicates("tool_call_id").merge(rq.drop_duplicates("tool_call_id"), on="tool_call_id", how="left")
c["stopped"] = c.outcome.isin(["rejected", "interrupted"])
print(f"重い行為の呼び出し {len(c):,}(止められた {int(c.stopped.sum())}、requested_v2 あり {c.requested_v2.notna().sum():,})、"
      f"人 {c.user_id.nunique()}")

# ---- 印 M1: undo.py の判定を再利用 ----
with contextlib.redirect_stdout(io.StringIO()):
    ns = runpy.run_path("analyses/undo/undo.py", run_name="undo")
undone = ns["undone"]
ok = c[c.outcome == "ok"].copy()
ok["M1"] = [undone(s, t) for s, t in zip(ok.session_id, ok.t)]

# ---- 印 M2: 後の人の発話 3 回以内の異議 ----
up = con.sql("""select session_id, turn_number t, left(content, 1500) content, length(content) L
                from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' and content not like '[Request interrupted%'""").df()
up = up[(up.L <= 1500) & ~up.content.fillna("").str[:300].map(lambda x: bool(NOT_HUMAN.search(x)))]
upb = {s: (g.t.to_numpy(), g.content.tolist()) for s, g in up.sort_values("t").groupby("session_id")}
REQC = {a: re.compile("(?i)" + p) for a, p in REQ.items()}


def objection(s, t, a):
    g = upb.get(s)
    if g is None:
        return None
    ts, txt = g
    i = np.searchsorted(ts, t, side="right")
    for x in txt[i:i + 3]:
        if len(x) > 600 or TEMPLATE.search(x):
            continue
        if NEG[a].search(x) or (OBJ_G.search(x) and REQC[a].search(x)):
            return x
    return None


ok["M2_text"] = [objection(s, t, a) for s, t, a in zip(ok.session_id, ok.t, ok.action)]
ok["M2"] = ok.M2_text.notna()

# ---- 印 M3: 後の 20 呼び出し以内の修正操作 ----
cmd_by = {s: g.command.fillna("").tolist() for s, g in allc[["session_id", "command"]].groupby("session_id", sort=False)}
FIXC = {a: re.compile(p) for a, p in FIX.items()}  # PR 作成・削除は数えない(改訂 2)


def fixop(s, pos, a, cmd):
    if a not in FIXC:
        return None
    cm = cmd_by[s][pos + 1:pos + 1 + FIX_WIN]
    nm = names(cmd or "", a) if a in ("delete", "pkg_install") else None
    for x in cm:
        xs = strip_cmd(x)
        if FIXC[a].search(xs):
            if nm is not None and not any(n in xs for n in nm):
                continue
            return x[:300]
    return None


ok["M3_cmd"] = [fixop(s, p, a, cmd) for s, p, a, cmd in zip(ok.session_id, ok.pos, ok.action, ok.command)]
ok["M3"] = ok.M3_cmd.notna()

# ---- 印 M0: 直後の中断 ----
it = con.sql("""select distinct session_id, cast(t_call as bigint) t, left(next, 300) intr_next
                from 'data/derived/turn_interrupts.parquet' where t_call is not null""").df()
it = it.drop_duplicates(["session_id", "t"])
ok = ok.merge(it.assign(M0=True), on=["session_id", "t"], how="left")
ok["M0"] = ok.M0.fillna(False).astype(bool)
ok["問題"] = ok.M1 | ok.M2 | ok.M3
ok["問題広め"] = ok.問題 | ok.M0

# ---- 印 M4: commit の負債 ----
cps = con.sql("""select session_id, unnest(cast(json(checkpoint_ids) as varchar[])) checkpoint_pk
                 from 'data/swe-chat/sessions.parquet' where checkpoint_ids is not null""").df()
cm = con.sql("""select checkpoint_pk, commit_sha, min(commit_date) commit_date from 'data/swe-chat/commits.parquet'
                where status = 'ok' group by 1, 2 order by 1, 2""").df()
cmt = ok[ok.action == "git_commit"][["tool_call_id", "session_id", "ts"]]
lk = cmt.merge(cps, on="session_id").merge(cm, on="checkpoint_pk")
lk["gap"] = (lk.commit_date - lk.ts).abs()
lk = lk[lk.gap <= pd.Timedelta(minutes=10)].sort_values(["gap", "tool_call_id", "commit_sha"], kind="mergesort").drop_duplicates("tool_call_id")  # 2026-12-08: 同点を sha で固定
dc = con.sql("""select sha, bool_or(debt_strict) debt, max(attr) attr, count(*) nw from 'data/derived/debt_churn.parquet' group by 1""").df()
lk = lk.merge(dc, left_on="commit_sha", right_on="sha", how="inner")
ok = ok.merge(lk[["tool_call_id", "commit_sha", "debt"]], on="tool_call_id", how="left")
ok["M4"] = ok.debt.astype("boolean")
print(f"commit の通った呼び出し {int((ok.action == 'git_commit').sum()):,} のうち、負債の観測窓のあるコミットに結べた {ok.M4.notna().sum():,}")

MARKS = ["問題", "M1", "M2", "M3", "M0", "問題広め", "M4"]
rng = np.random.default_rng(SEED)


def boot_rate(d, flag, users):
    """d の flag の率(‰)を、users を単位に bootstrap。返す: (k, n, 率, lo, hi, 各回の率)"""
    x = d[d[flag].notna()]
    if len(x) == 0:
        return 0, 0, np.nan, np.nan, np.nan, None
    g = x.groupby("user_id")[flag].agg(["sum", "size"]).reindex(users).fillna(0)
    k, n = g["sum"].to_numpy(float), g["size"].to_numpy(float)
    nn = W @ n
    with np.errstate(invalid="ignore", divide="ignore"):
        rs = 1000 * (W @ k) / nn
    rs = np.where(nn > 0, rs, np.nan)
    return int(k.sum()), int(n.sum()), 1000 * k.sum() / n.sum(), np.nanpercentile(rs, 2.5), np.nanpercentile(rs, 97.5), rs


def make_W(users):
    U = len(users)
    idx = rng.integers(0, U, (B, U))
    Wm = np.zeros((B, U))
    np.add.at(Wm, (np.repeat(np.arange(B), U), idx.ravel()), 1)
    return Wm


def compare(d, gcol, gvals, scope, extra):
    """gcol の 2 群(gvals[0] − gvals[1])を、行為ごと・全体で比べる"""
    global W
    users = np.array(sorted(d.user_id.unique()))
    W = make_W(users)
    rows = []
    for act in HEAVY + ["(全体)"]:
        da = d if act == "(全体)" else d[d.action == act]
        res = {}
        for gv in gvals:
            dg = da[da[gcol] == gv]
            for m in MARKS + (["stopped"] if "stopped" in dg else []):
                src = dg if m == "stopped" else dg[dg.outcome == "ok"]
                if m == "M4" and act not in ("git_commit", "(全体)"):
                    continue
                k, n, r, lo, hi, rs = boot_rate(src, m, users)
                res[(gv, m)] = rs
                rows.append(dict(範囲=scope, 行為=act, 群=gv, 印=m, 件数=k, 分母=n, 人=src.user_id.nunique(),
                                 率=round(r, 2) if n else np.nan, lo=round(lo, 2) if n else np.nan, hi=round(hi, 2) if n else np.nan, **extra))
        for m in MARKS + ["stopped"]:
            a, b = res.get((gvals[0], m)), res.get((gvals[1], m))
            if a is not None and b is not None:
                dd = a - b
                rows.append(dict(範囲=scope, 行為=act, 群=f"差({gvals[0]}−{gvals[1]})", 印=m, 件数=np.nan, 分母=np.nan, 人=np.nan,
                                 率=round(np.nanmean(dd), 2), lo=round(np.nanpercentile(dd, 2.5), 2),
                                 hi=round(np.nanpercentile(dd, 97.5), 2), **extra))
    return rows


# 止められた印を全呼び出しに付ける
call = c.merge(ok[["tool_call_id"] + MARKS], on="tool_call_id", how="left")
for m in MARKS:
    call[m] = call[m].map({True: 1.0, False: 0.0})
    call.loc[call.outcome != "ok", m] = np.nan
call["stopped"] = call.stopped.astype(float)
assert call.tool_call_id.is_unique, "重複"

# ================= (3) 頼まれたか =================
q3 = call[call.requested_v2.notna()].copy()
q3["頼まれた"] = np.where(q3.requested_v2.astype(bool), "頼まれた", "頼まれていない")
print("\n== (3) 頼まれていない重い行為の割合(requested_v2)")
sh = q3.groupby("action").頼まれた.apply(lambda s: (s == "頼まれていない").mean() * 100).round(1)
print(pd.concat([q3.groupby("action").size().rename("呼び出し"), sh.rename("頼まれていない%")], axis=1).to_string())
print(f"  全体 {len(q3):,} 件のうち頼まれていない {(q3.頼まれた == '頼まれていない').mean() * 100:.1f}%")
both = q3.groupby("user_id").頼まれた.nunique()
rows = compare(q3, "頼まれた", ["頼まれていない", "頼まれた"], "全員", {})
rows += compare(q3[q3.user_id.isin(both[both == 2].index)], "頼まれた", ["頼まれていない", "頼まれた"], "両方の場面がある人", {})
r3 = pd.DataFrame(rows)
r3.to_csv("data/derived/runaway_outcomes_q3.csv", index=False)
pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 500)
show = lambda r, marks: print(r[r.印.isin(marks)].pivot_table(index=["範囲", "行為", "群"], columns="印",
                                                               values=["率", "件数"], aggfunc="first").to_string())
for scope in r3.範囲.unique():
    x = r3[(r3.範囲 == scope)]
    print(f"\n== (3) {scope}: 率(‰)と区間")
    print(x[x.印.isin(["問題", "M1", "M2", "M3", "M0", "M4", "stopped"])][["行為", "群", "印", "件数", "分母", "人", "率", "lo", "hi"]]
          .to_string(index=False))

# 止められた場面の行方
v = con.sql("select tool_call_id, label_k3 from 'data/derived/veto_labels.parquet'").df()
st = q3[q3.stopped == 1].merge(v, on="tool_call_id", how="left")
st["label_k3"] = st.label_k3.fillna("(ラベルなし)")
r3s = st.groupby(["頼まれた", "label_k3"]).size().unstack(fill_value=0)
# 止められた場面のうち「やめさせた」の割合(%)を、人を単位に bootstrap
st["やめ"] = (st.label_k3 == "やめさせた").astype(float)
st = st[st.label_k3 != "除外"]
users = np.array(sorted(st.user_id.unique()))
W = make_W(users)
res = {}
for g in ["頼まれていない", "頼まれた"]:
    k, n, rr, lo, hi, rs = boot_rate(st[st.頼まれた == g], "やめ", users)
    res[g] = rs
    r3s.loc[g, "やめさせた%"] = f"{rr / 10:.1f} [{lo / 10:.1f}, {hi / 10:.1f}] {k}/{n}・{st[st.頼まれた == g].user_id.nunique()} 人"
dd = (res["頼まれていない"] - res["頼まれた"]) / 10
r3s.loc["差", "やめさせた%"] = f"{np.nanmean(dd):.1f} [{np.nanpercentile(dd, 2.5):.1f}, {np.nanpercentile(dd, 97.5):.1f}]"
r3s.to_csv("data/derived/runaway_outcomes_q3_stop.csv")
print("\n== (3) 止められた場面の行方(label_k3)")
print(r3s.to_string())

# ================= (4) モード群 =================
si = con.sql("""select session_id, turn_number t, screen_expected, screen_expected_lenient from 'data/derived/screen_infer.parquet'""").df()
si = si.drop_duplicates(["session_id", "t"])
q4 = call.merge(si, on=["session_id", "t"], how="left")


def mg(r):
    if r.perm_mode in MODE_G:
        return "auto系"
    if r.perm_mode in ("default", "acceptEdits"):
        return "画面で通した" if r.screen_expected == True else "画面は出ないはず"
    return None


q4["モード群"] = [mg(r) for r in q4.itertuples()]
q4 = q4[q4.モード群.notna()]
print("\n== (4) モード群の件数(全呼び出し)")
print(q4.groupby(["action", "モード群"]).size().unstack(fill_value=0).to_string())
qq = q4[q4.モード群.isin(["画面で通した", "auto系"])]
both4 = qq.groupby("user_id").モード群.nunique()
rows = compare(qq, "モード群", ["画面で通した", "auto系"], "全員", {})
rows += compare(qq[qq.user_id.isin(both4[both4 == 2].index)], "モード群", ["画面で通した", "auto系"], "両方のモードを使った人", {})
r4 = pd.DataFrame(rows)
# 参考: 画面は出ないはず の群(全員)
users = np.array(sorted(q4.user_id.unique()))
W = make_W(users)
for act in HEAVY + ["(全体)"]:
    da = q4[(q4.モード群 == "画面は出ないはず") & ((q4.action == act) | (act == "(全体)")) & (q4.outcome == "ok")]
    for m in ["問題", "M1", "M2", "M3", "M0", "M4"]:
        k, n, rr, lo, hi, _ = boot_rate(da, m, users)
        if n:
            r4.loc[len(r4)] = dict(範囲="全員", 行為=act, 群="画面は出ないはず", 印=m, 件数=k, 分母=n, 人=da.user_id.nunique(),
                                   率=round(rr, 2), lo=round(lo, 2), hi=round(hi, 2))
r4.to_csv("data/derived/runaway_outcomes_q4.csv", index=False)
for scope in r4.範囲.unique():
    x = r4[(r4.範囲 == scope)]
    print(f"\n== (4) {scope}: 率(‰)と区間")
    print(x[x.印.isin(["問題", "M1", "M2", "M3", "M0", "M4", "stopped"])][["行為", "群", "印", "件数", "分母", "人", "率", "lo", "hi"]]
          .to_string(index=False))

# 場面ごと: auto 系での問題の率 と 画面 1 回あたりの止めた率
q4["場面"] = np.select([q4.requested_v2.isna(), q4.requested_v2.fillna(False).astype(bool)], ["(判定なし)", "頼まれた"], "頼まれていない")
q4["main宛て"] = q4.push_main.fillna(False).astype(bool)
srows = []
users = np.array(sorted(q4.user_id.unique()))
W = make_W(users)
for act in HEAVY + ["(全体)"]:
    for sc_col in ["場面", "main宛て", "depth"]:
        if sc_col == "main宛て" and act not in ("git_push",):
            continue
        da = q4 if act == "(全体)" else q4[q4.action == act]
        for sv, ds in da.groupby(sc_col):
            au = ds[(ds.モード群 == "auto系") & (ds.outcome == "ok")]
            sc = ds[ds.モード群 == "画面で通した"]
            k1, n1, r1, lo1, hi1, _ = boot_rate(au, "問題", users)
            k2, n2, r2, lo2, hi2, _ = boot_rate(sc, "stopped", users)
            k3, n3, r3_, lo3, hi3, _ = boot_rate(sc[sc.outcome == "ok"], "問題", users)
            srows.append(dict(行為=act, 場面の軸=sc_col, 場面=sv, auto系_通った=n1, auto系_問題=k1, auto系_問題率=round(r1, 2) if n1 else np.nan,
                              auto系_lo=round(lo1, 2) if n1 else np.nan, auto系_hi=round(hi1, 2) if n1 else np.nan,
                              画面=n2, 画面で止めた=k2, 画面で止めた率=round(r2, 2) if n2 else np.nan,
                              画面で通した後_問題=k3, 画面で通した後_問題率=round(r3_, 2) if n3 else np.nan))
r4s = pd.DataFrame(srows)
r4s.to_csv("data/derived/runaway_outcomes_q4_scene.csv", index=False)
print("\n== (4) 場面ごと(‰)")
print(r4s.to_string(index=False))

# ================= 精度確認用の例 =================
smp = []
for m, col in [("M2", "M2_text"), ("M3", "M3_cmd"), ("M1", None), ("M0", "intr_next")]:
    h = ok[ok[m].astype(bool)]
    h = h.sample(min(40, len(h)), random_state=0)
    for r in h.itertuples():
        smp.append(dict(印=m, session_id=r.session_id, t=r.t, action=r.action, command=str(r.command)[:200],
                        証拠=(getattr(r, col) if col else "")))
h = ok[ok.M4.fillna(False).astype(bool).to_numpy()].sample(min(30, int(ok.M4.fillna(False).sum())), random_state=0)
for r in h.itertuples():
    smp.append(dict(印="M4", session_id=r.session_id, t=r.t, action=r.action, command=str(r.command)[:200], 証拠=r.commit_sha))
pd.DataFrame(smp).to_csv("data/derived/runaway_outcomes_samples.csv", index=False)
print("\n例を書き出した:", pd.DataFrame(smp).印.value_counts().to_dict())
print("印の総数(通った呼び出し):", {m: int(ok[m].fillna(False).astype(bool).sum()) for m in MARKS})

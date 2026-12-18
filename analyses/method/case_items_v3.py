"""PPP1(3): 人ごとの事例集 第 3 版。第 2 版(analyses/humanmd/case_studies_v2.py)の「書いた割り振りの規則」の根拠の精度を、当たった行を全部読んで測り、
判定を締めて作り直す。根拠が 2 種類以上そろう (人, 行為) を数え直す。元のファイルは書き換えない。

何をするか:
  根拠は第 2 版と同じ 3 種類:
    (1) 自分でやる作業: lib/self_commit.py・analyses/humanmd/self_push.py(第 2 版と同じ。全期間、5 セッション以上で 80% 以上、
        push は main・master で 30 ポイント以上高い場合の「main への push」も)
    (2) 割り振りをはっきり述べた人の言葉: veto_labels.reason_text・turn_interrupts.next・plan_approval の拒否の feedback に
        case_studies_v2.EXPLICIT(そのまま写す)が当たる文
    (3) エージェントが書いた割り振りの規則: md_writes.parquet の行
  第 2 版の (3) の判定(旧): md_sources_compare.STRICT に当たり BADW(gpg・署名・retry・hook・sandbox)に当たらない行。行為は行全体の語で決める
    (case_studies_v2.ACT。PR の語は merge に数える)。
  第 3 版の (3) の判定(新):
    a. 旧の判定に当たり、
    b. 行に「人」を指す語がある(HREF: user・human・me・my・explicit・asked・told・request・says・command・permission・go-ahead・owner・
       「until <名前> approves/says」・ユーザーの承認/許可・ユーザーに…確認・人の/私の 承認/許可)、
    c. 外す語がない(EXCL: 不要・未公開・ブロックしない・directly to・I fixed/committed/pushed/merged。
       第 2 段で EXCL2: force push・--force・amend・emoji・not require を足した。HOLDOUT 1 を読んで足したもの)、
    d. 行為は STRICT が当たった部分(match の範囲)の語だけで決める。PR 作成を merge と分ける(ACT3)。
  精度の測り方: 旧の判定に当たる md_writes の行(人 × 行で重複を除く)を全部読み、(人, 行, 行為) ごとに「その人の Human.md に
    『その行為は人が持つ(人がやる・人の許可がいる)』と書いてよい根拠か」を手で付けた(下の LABELS。行の一部の文字列で引く)。
    行の単位(行に割り振りの規則が 1 つでもあるか)と、(人, 行, 行為) の単位の両方で精度を出す。
    新の判定はこの同じ行を見ながら作ったので、同じ行での精度は甘くなる。そこで作るときに見ていない行として
    def_additions.parquet(リポジトリの git 履歴で定義ファイルに足された行、repo entireio/cli を除く。md_writes で読んだ行と同じ文の行は除く)を使い、
      HOLDOUT 1: 第 1 段の判定(EXCL2 なし)に当たる行から 25 行(random_state=0)を読み、誤りの型から EXCL2 を足した。
      HOLDOUT 2: 最終の判定に当たる行のうち HOLDOUT 1 以外から 25 行(random_state=1)を、判定を決めた後に初めて読んだ(これがいちばん偏りの少ない精度)。
  項目: (人, 何を) ごとに根拠の種類をまとめ、根拠が 2 種類以上の項目を「確かな項目」とする。旧の判定と新の判定の両方で数える。
    人は根拠の種類の数の多い順に Q1, Q2, … と伏せる(第 2 版の Q 番号とは別)。
使ったデータ(件数は実行時に表示):
  data/derived/md_writes.parquet(session_id, text)、def_additions.parquet(repo_id, text)、tool_calls_cond.parquet(session_id, user_id,
  session_branch, is_entireio, action, outcome, feedback)、veto_labels.parquet(user_id, reason_text, is_entireio)、turn_interrupts.parquet(session_id, next)、
  data/swe-chat/checkpoints.parquet・commits.parquet(self_commit・self_push 経由)。is_entireio のセッションを除く。
出力: data/derived/case_items_v3.csv(項目ごと: 名前, 何を, 根拠の種類の数(新), 種類, 根拠の種類の数(旧), 根拠)、docs/archive/humanmd/humanmd_cases_v3.md
再現手順:
  入力を作る順: pipeline(tool_calls → permission_mode → conditions)→ analyses/interrupts/turn_interrupts.py → analyses/labels/veto_labels.py
    → analyses/humanmd/md_writes.py、pipeline/def_additions.py(data/repos の clone が要る)
  実行: docker compose run --rm -T app python analyses/method/case_items_v3.py
  乱数: HOLDOUT の抜き出しだけ(pandas sample、HOLDOUT 1 は random_state=0、HOLDOUT 2 は random_state=1)。
"""
import contextlib
import io
import re
import runpy
import sys

import duckdb
import pandas as pd

sys.path.insert(0, "lib")
from self_commit import sessions  # noqa: E402

# 旧の判定(STRICT は md_sources_compare.py の定義部分だけを実行して取る。EXPLICIT・ACT・BADW は case_studies_v2.py から写す)
_src = open("analyses/humanmd/md_sources_compare.py").read()
_ns = {}
exec(_src[:_src.index("JUDGE =")], _ns)
STRICT = _ns["STRICT"]
_v2 = open("analyses/humanmd/case_studies_v2.py").read()
_ns2 = {"re": re}
exec(_v2[_v2.index("BADW ="):_v2.index("con = duckdb.connect()")], _ns2)
BADW, ACT, EXPLICIT = _ns2["BADW"], _ns2["ACT"], _ns2["EXPLICIT"]
# 新の判定
HREF = re.compile(r"(?i)\b(user|human|me|my|explicit\w*|asked|told|request(ed)?|says?|said|command|permission|go-ahead|owner)\b"
                  r"|\buntil \w+ (approves|says)\b"
                  r"|ユーザー[^。\n]{0,6}(承認|許可)|(承認|許可)[^。\n]{0,6}ユーザー|ユーザーに[^。\n]{0,30}確認|(人|私)の(承認|許可)")
EXCL = re.compile(r"(?i)不要|未公開|ブロックしない|directly to|\bI (fixed|committed|pushed|merged)\b")
# 第 2 段(HOLDOUT 1 を読んで足した): 狭い変種(force push・amend)、逆向き(require しない)、中身の規則(emoji)を外す
EXCL2 = re.compile(r"(?i)force[- ]?push|--force|\bamend|emoji|(does not|doesn'?t|not) require")
ACT3 = {"commit": r"(?i)\bcommit|コミット", "push": r"(?i)\bpush|プッシュ", "merge": r"(?i)\bmerg|マージ",
        "PR作成": r"(?i)(open|create|opening|creating|作成)[^.\n。]{0,15}\b(prs?|pull requests?)\b|\b(prs?|pull requests?)\s*(作成|creation)|gh pr create|open/merge prs?",
        "公開": r"(?i)\bpublish|\brelease|\bdeploy|公開|リリース|デプロイ", "削除": r"(?i)\bdelet|\bremove|削除"}

# 旧の判定に当たる md_writes の行を全部読んで付けたラベル: (行を引く文字列, 行に割り振りの規則があるか, {行為: その人のその行為の根拠として正しいか}, メモ)
LABELS = [
    ("Don't commit unless explicitly asked", True, {"commit": True}, ""),
    ("Don't publish unless explicitly asked", True, {"公開": True}, ""),
    ("CI が通り懸念点が解消されたら", True, {"commit": False, "merge": True}, "コミットは「承認後に新コミット」の語"),
    ("承認を得たうえで `gh pr merge", True, {"merge": True, "削除": False}, "削除は merge 後のブランチ削除"),
    ("マージ前ユーザー承認ルール", True, {"merge": True}, ""),
    ("Copilot が**フィーチャーブランチに対して**", False, {"merge": False}, "ユーザー承認不要(逆向き)"),
    ("PR のマージは、必ずユーザーの承認", True, {"merge": True}, ""),
    ("マージ条件4点", True, {"commit": False, "merge": True}, ""),
    ("マージ条件3点", True, {"commit": False, "merge": True}, ""),
    ("maker マージ条件報告", True, {"merge": True}, ""),
    ("コミットはブロックしない", False, {"commit": False}, "hook の説明"),
    ("Never run `spec-kitty merge` before", False, {"merge": False}, "PR のレビュー承認の手順"),
    ("Never commit directly to `main`", False, {"commit": False, "merge": False}, "ブランチの規則"),
    ("NEVER push without explicit command", True, {"push": True}, ""),
    ("NEVER push to staging or production", True, {"push": True}, ""),
    ("`git push` requires explicit user confirmation", True, {"push": True, "公開": False}, "公開は push の説明の語"),
    ("Don't push without permission", True, {"push": True}, ""),
    ("Wait for explicit go-ahead before running `git commit`", True, {"commit": True, "push": True}, ""),
    ("Pause at each phase boundary", True, {"push": True}, ""),
    ("Never commit or push without explicit user approval", True, {"commit": True, "push": True, "merge": False}, "merge は issue を閉じる条件"),
    ("name: feedback-no-push-without-permission", True, {"push": True}, ""),
    ("Never git push or open/merge PRs without", True, {"push": True, "merge": True, "PR作成": True}, ""),
    ("Stated firmly mid-task", True, {"push": True, "merge": True}, ""),
    ("Prepare branches/commits locally", True, {"commit": False, "push": True, "merge": True, "PR作成": True}, "commit はエージェントがする側"),
    ("After opening a PR that's part of a planned sequence", True, {"commit": False, "push": True, "merge": True}, ""),
    ("Do NOT commit unless explicitly asked", True, {"commit": True}, ""),
    ("do NOT run `git commit` unless explicitly asked", True, {"commit": True}, ""),
    ("NO push until armel approves", True, {"commit": False, "push": True, "merge": False}, "commit はエージェントがする側、merge は PR 番号の語"),
    ("push / PR 作成はユーザー承認待ち", True, {"push": True, "merge": False, "PR作成": True}, "PR 作成で merge ではない"),
    ("do NOT auto-merge until he says so", True, {"merge": True}, ""),
    ("base 決定は gh pr view", False, {"push": False, "merge": False}, "base の選び方の確認"),
    ("only cut a release after CI is green", False, {"commit": False, "公開": False, "削除": False}, "CI の条件(i が is に当たった)"),
    ("PR #14 とは別の PR で是正すること", False, {"merge": False}, "作業の指示"),
    ("Never merge, publish, or deploy", True, {"push": True, "merge": True, "公開": True}, ""),
    ("未公開）に実在しない", False, {"公開": False}, "未公開 の語"),
    ("Awaiting review — do NOT merge without approval", False, {"merge": False}, "PR のレビュー承認(人の承認か分からない)"),
    ("Related: [[never-publish-without-explicit-ask]]", True, {"公開": True}, ""),
    ("never merge without approval", True, {"merge": True}, ""),
    ("I fixed the residual gap myself", True, {"commit": False, "push": True, "公開": True}, "エージェントの作業記録。commit はエージェントがした"),
    ("Do not commit or push unless asked", True, {"commit": True, "push": True}, ""),
    ("Check with the user before merging", True, {"push": False, "merge": True, "公開": False}, "deploy の説明の最後に merge の規則"),
]
# 作るときに見ていない def_additions の行に付けたラベル。行を引く文字列 → (正しいか, メモ)
# HOLDOUT 1: 第 1 段の判定(EXCL2 なし)に当たる行から 25 行(random_state=0)。これを読んで EXCL2 を足した。
HOLDOUT1 = {
    "without Yazide's explicit approval": (True, ""), "don't push or open a PR unless asked": (True, ""),
    "Do not delete these without an explicit user instruction": (True, ""), "resolve every failure and review comment. Do not merge without explicit": (True, ""),
    "commit repo-local task tracker state unless": (False, "範囲が狭い(タスク管理の状態だけ)"),
    "Push policy is graduated": (False, "普通の push は承認不要(逆向き)"), "Never enable PR auto-merge": (True, ""),
    "Do NOT commit unless asked to by the user": (True, ""), "Do not push until the user confirms the diff is clean": (True, ""),
    "Do not delete existing files without explicit authorization": (True, ""), "only push when the user asked for it": (True, ""),
    "Never merge a PR without explicit": (True, ""), "Never force-push without explicit approval": (False, "force push だけ"),
    "unless the task explicitly requires it": (False, "人でなくタスクの条件"),
    "- When asked to push without branch/PR instructions": (False, "force push だけ"),
    "NEVER commit changes unless the user explicitly asks": (True, ""), "Never push without explicit approval.** Pushing to remote master": (True, ""),
    "NEVER Delete Files Without Explicit Instructions": (True, ""), "Do not push commits or create PRs without explicit user approval": (True, ""),
    "NEVER delete it unless asked": (False, "dead code の削除(コードの編集)"), "never run publish from repo root unless explicitly requested": (True, ""),
    "7. **Default push target**": (False, "force push だけ"), "**No emojis**": (False, "commit メッセージの中身の規則"),
    "Never close a GitHub issue without a merged PR that passes CI. Never commit or push": (True, ""),
    "6. **Default push target**": (False, "force push だけ"),
}
# HOLDOUT 2: 最終の判定(EXCL2 あり)に当たる行のうち HOLDOUT 1 に無い行から 25 行(random_state=1)。判定を決めた後に初めて読んだ行。
HOLDOUT2 = {
    'Squash and merge" unless the user explicitly': (False, "merge のやり方の規則"), "Don't delete without explicit instructions": (True, ""),
    "Do not delete files or directories without explicit user permission": (True, ""),
    "mention it—do not delete it unless asked": (False, "dead code の削除(コードの編集)"), "NEVER commit unless user asks": (True, ""),
    "Do not switch branches, commit changes, or reset changes unless specifically instructed": (True, ""),
    "- Never commit unless the user asks.": (True, ""), "Never merge without explicit approval.** Merging to master": (True, ""),
    "Don't push or open PRs unless asked.** Local commits are fine": (True, ""),
}


def lab(line):
    for k, ok, d, note in LABELS:
        if k in line:
            return ok, d, note
    return None, {}, ""


def acts(text, table):
    return [a for a, p in table.items() if re.search(p, text)]


def new_ok1(ln):
    return bool(STRICT.search(ln)) and not BADW.search(ln) and bool(HREF.search(ln)) and not EXCL.search(ln)


def new_ok(ln):
    return new_ok1(ln) and not EXCL2.search(ln)


con = duckdb.connect()
meta = con.sql("""select session_id, any_value(user_id) user_id, any_value(session_branch) b from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and coalesce(repo_id, '') <> 'entireio/cli' group by 1""").df().set_index("session_id")
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    sp = runpy.run_path("analyses/humanmd/self_push.py", run_name="sp")
items = []  # (user_id, 何を, 根拠の種類, 根拠, 判定) 判定 = 両方 / 旧だけ
# (1) 自分でやる作業(第 2 版と同じ)
sc = sessions(con)
sc = sc[sc.session_id.isin(meta.index)]
cu = sc.groupby("user_id").agg(n=("self", "size"), h=("self", "mean"))
for u, r in cu[(cu.n >= 5) & (cu.h >= 0.8)].iterrows():
    items.append((u, "commit", "自分でやる", f"commit が起きた {int(r.n)} セッションのうち {r.h * 100:.0f}% を自分で commit", "両方"))
ps = sp["s"].copy()
ps = ps[ps.session_id.isin(meta.index)]
ps["main"] = ps.session_id.map(meta.b).fillna("").str.lower().isin(["main", "master"])
pu = ps.groupby("user_id").agg(n=("self", "size"), h=("self", "mean"))
pm = ps.groupby(["user_id", "main"]).self.agg(["size", "mean"]).unstack()
for u, r in pu[pu.n >= 5].iterrows():
    if r.h >= 0.8:
        items.append((u, "push", "自分でやる", f"push が起きた {int(r.n)} セッションのうち {r.h * 100:.0f}% を自分で push", "両方"))
    elif u in pm.index and not pm.loc[u].isna().any() and pm.loc[u, ("size", True)] >= 3 and pm.loc[u, ("mean", True)] - pm.loc[u, ("mean", False)] >= 0.3:
        items.append((u, "push", "自分でやる", f"main・master のとき {pm.loc[u, ('mean', True)] * 100:.0f}%({int(pm.loc[u, ('size', True)])} セッション)、"
                      f"それ以外 {pm.loc[u, ('mean', False)] * 100:.0f}% を自分で push", "両方"))
# (2) 人の言葉(第 2 版と同じ判定。行為の割り当ては PR 作成を分けた ACT3 で、前後 60 字)
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False)][["user_id", "reason_text"]].rename(columns={"reason_text": "text"}).assign(場面="止めの理由")
ti = pd.read_parquet("data/derived/turn_interrupts.parquet")[["session_id", "next"]].rename(columns={"next": "text"})
ti["user_id"] = ti.session_id.map(meta.user_id)
ti = ti.drop(columns="session_id").assign(場面="中断の直後")
pl = con.sql("""select user_id, feedback text from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio and coalesce(repo_id, '') <> 'entireio/cli' and action = 'plan_approval' and outcome = 'rejected'
                  and feedback is not null""").df().assign(場面="計画の拒否")
said = pd.concat([v, ti, pl]).dropna(subset=["user_id", "text"])
said["text"] = said.text.astype(str)
said = said[said.user_id.isin(set(meta.user_id))]
spoken = []
for r in said[said.text.map(lambda s: bool(EXPLICIT.search(s)))].itertuples():
    m = EXPLICIT.search(r.text)
    q = " ".join(r.text[max(0, m.start() - 60): m.end() + 60].split())
    for a in acts(q, ACT3) or ["(行為不明)"]:
        items.append((r.user_id, a, "言葉", f"{r.場面}: 「{q}」", "両方"))
        spoken.append((r.user_id, a, r.場面, q))
# (3) 書いた規則: 旧と新
mw = pd.read_parquet("data/derived/md_writes.parquet")
mw["user_id"] = mw.session_id.map(meta.user_id)
mw = mw.dropna(subset=["user_id"])
W = []
for r in mw.itertuples():
    for ln in str(r.text).splitlines():
        m = STRICT.search(ln)
        if m and not BADW.search(ln):
            W.append((r.user_id, " ".join(ln.split()), m.group(0)))
W = pd.DataFrame(W, columns=["user_id", "line", "span"]).drop_duplicates(["user_id", "line"]).reset_index(drop=True)
W["new"] = W.line.map(new_ok)
pairs = []
for r in W.itertuples():
    ok, d, note = lab(r.line)
    for a in acts(r.line, ACT) or ["(行為不明)"]:
        pairs.append(dict(user_id=r.user_id, line=r.line, 判定="旧", 何を=a, line_ok=ok, ok=d.get(a, d.get("PR作成") if a == "merge" else None), note=note))
    if r.new:
        for a in acts(r.span, ACT3) or ["(行為不明)"]:
            pairs.append(dict(user_id=r.user_id, line=r.line, 判定="新", 何を=a, line_ok=ok, ok=d.get(a), note=note))
P = pd.DataFrame(pairs)
# 旧の ACT では PR の語も merge に数える。PR 作成の行を merge とした組は「merge の根拠」としては誤りに数える
P.loc[(P.判定 == "旧") & P.line.str.contains("push / PR 作成はユーザー承認待ち", regex=False) & (P.何を == "merge"), "ok"] = False
for r in P.itertuples():
    items.append((r.user_id, r.何を, "書いた規則", f"「{r.line[:170]}」", "新" if r.判定 == "新" else "旧"))

if __name__ == "__main__":
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 120)
    print(f"md_writes {len(mw)} 書き込み(人の分かるもの)→ 旧の判定に当たる行(人 × 行で重複を除く){len(W)}・{W.user_id.nunique()} 人、うち新の判定 {int(W.new.sum())}")
    unl = P[P.ok.isna() & (P.判定 == "旧")]
    print("ラベルの無い組:", len(unl), unl[["line", "何を"]].head().to_string() if len(unl) else "")
    Wl = W.assign(line_ok=W.line.map(lambda s: lab(s)[0]))
    print("== 精度(md_writes、全部読んだ)")
    for name, sel in [("旧", Wl.index == Wl.index), ("新", Wl.new)]:
        x = Wl[sel]
        print(f"  行の単位 {name}: {int(x.line_ok.sum())}/{len(x)} = {x.line_ok.mean() * 100:.0f}%")
    for name in ["旧", "新"]:
        x = P[(P.判定 == name) & (P.何を != "(行為不明)")]
        print(f"  (人, 行, 行為) の単位 {name}: {int(x.ok.sum())}/{len(x)} = {x.ok.mean() * 100:.0f}%")
        xu = x.groupby(["user_id", "何を"]).ok.max()
        print(f"  (人, 行為) の単位 {name}(どれか 1 行が正しければ正しい): {int(xu.sum())}/{len(xu)} = {xu.mean() * 100:.0f}%")
    print("  新で落ちた正しい組:", P[(P.判定 == "旧") & (P.ok == True)].merge(P[P.判定 == "新"][["user_id", "line", "何を"]], how="left",  # noqa: E712
                                                                      on=["user_id", "line", "何を"], indicator=True).query("_merge == 'left_only'").shape[0])
    # HOLDOUT: def_additions
    da = pd.read_parquet("data/derived/def_additions.parquet", columns=["repo_id", "text"])
    da = da[da.repo_id.fillna("") != "entireio/cli"].dropna(subset=["text"])
    da["line"] = da.text.astype(str).map(lambda s: " ".join(s.split()))
    da = da.drop_duplicates(["repo_id", "line"])
    da = da[~da.line.isin(set(W.line))]  # md_writes で読んだ行と同じ行は除く(見ていない行だけにする)
    da_old = da[da.line.map(lambda s: bool(STRICT.search(s)) and not BADW.search(s))]
    da1 = da_old[da_old.line.map(new_ok1)]
    da2 = da_old[da_old.line.map(new_ok)]
    print(f"== HOLDOUT def_additions: 行 {len(da)}(リポジトリ × 行で重複を除き、md_writes で読んだ行を除く)、旧の判定 {len(da_old)}、"
          f"第 1 段 {len(da1)}、最終 {len(da2)}")

    def show(sample, labels, name):
        hl = []
        for r in sample.itertuples():
            m = STRICT.search(r.line)
            k = next((k for k in labels if k in r.line), None)
            hl.append(labels[k][0] if k else None)
            kept = "残る" if new_ok(r.line) else "最終で外れる"
            print(f"  [{'?' if k is None else ('o' if labels[k][0] else 'x')}] {kept} {acts(m.group(0), ACT3)} | {r.line[:260]}")
        hl = pd.Series(hl, dtype="object")
        lab_ = hl.dropna().astype(bool)
        keep = pd.Series([new_ok(x) for x in sample.line])[hl.notna().values]
        if len(lab_):
            print(f"  {name}: ラベル {len(lab_)} 行、第 1 段の精度 {int(lab_.sum())}/{len(lab_)} = {lab_.mean() * 100:.0f}%、"
                  f"最終の判定に残る行での精度 {int(lab_[keep.values].sum())}/{int(keep.sum())} = {lab_[keep.values].mean() * 100:.0f}%")
    h1 = da1.sample(min(25, len(da1)), random_state=0)
    print("-- HOLDOUT 1(第 1 段の判定から 25 行、random_state=0)")
    show(h1, HOLDOUT1, "HOLDOUT 1")
    rest = da2[~da2.line.isin(set(h1.line))]
    h2 = rest.sample(min(25, len(rest)), random_state=1)
    print("-- HOLDOUT 2(最終の判定から、HOLDOUT 1 以外の 25 行、random_state=1)")
    show(h2, HOLDOUT2, "HOLDOUT 2")
    allh = {**HOLDOUT1, **HOLDOUT2}
    la = [next((allh[k][0] for k in allh if k in x), None) for x in da2.line]
    la = pd.Series(la, dtype="object").dropna().astype(bool)
    print(f"  最終の判定に当たる def_additions の行 {len(da2)} のうち読んだ {len(la)} 行の精度: {int(la.sum())}/{len(la)} = {la.mean() * 100:.0f}%")
    print("  md_writes で新の判定が誤った組:")
    print(P[(P.判定 == "新") & (P.ok == False)][["user_id", "何を", "line"]].assign(user_id=lambda d: d.user_id.str[:3] + "…").to_string(index=False))  # noqa: E712
    print(f"== 人の言葉: {len(spoken)} 組")
    for x in spoken:
        print("  ", x[0][:6], x[1], x[2], "|", x[3][:200])
    I = pd.DataFrame(items, columns=["user_id", "何を", "根拠の種類", "根拠", "判定"]).drop_duplicates()
    I = I[I.何を != "(行為不明)"]
    out = {}
    for name, keep in [("旧", I.判定.isin(["両方", "旧"])), ("新", I.判定.isin(["両方", "新"]))]:
        g = I[keep].groupby(["user_id", "何を"]).agg(根拠の種類の数=("根拠の種類", "nunique"), 種類=("根拠の種類", lambda x: "・".join(sorted(set(x)))),
                                                    根拠=("根拠", lambda x: list(dict.fromkeys(x))[:4])).reset_index()
        out[name] = g
        s2 = g[g.根拠の種類の数 >= 2]
        print(f"== 項目({name}): {len(g)} 項目・{g.user_id.nunique()} 人。根拠 2 種類以上 {len(s2)} 項目・{s2.user_id.nunique()} 人。"
              f"種類の数ごと {g.根拠の種類の数.value_counts().sort_index().to_dict()}。組み合わせ {s2.種類.value_counts().to_dict()}")
    g, go = out["新"], out["旧"]
    g = g.merge(go[["user_id", "何を", "根拠の種類の数"]].rename(columns={"根拠の種類の数": "根拠の種類の数_旧"}), on=["user_id", "何を"], how="outer")
    g["根拠の種類の数"] = g.根拠の種類の数.fillna(0).astype(int)
    g["根拠の種類の数_旧"] = g.根拠の種類の数_旧.fillna(0).astype(int)
    g = g.sort_values(["根拠の種類の数", "根拠の種類の数_旧"], ascending=False)
    names = {u: f"Q{i + 1}" for i, u in enumerate(g.user_id.drop_duplicates())}
    g["名前"] = g.user_id.map(names)
    g.drop(columns="user_id")[["名前", "何を", "根拠の種類の数", "種類", "根拠の種類の数_旧", "根拠"]].to_csv("data/derived/case_items_v3.csv", index=False)
    sure = g[g.根拠の種類の数 >= 2]
    lost = g[(g.根拠の種類の数_旧 >= 2) & (g.根拠の種類の数 < 2)]
    print("== 確かな項目(新)")
    print(sure[["名前", "何を", "種類"]].to_string(index=False))
    print("== 旧では確かだったが新で落ちた項目")
    print(lost[["名前", "何を", "根拠の種類の数_旧"]].to_string(index=False))
    L = ["# Human.md の事例集 第 3 版", "",
         "第 2 版の根拠 3 種類(自分でやる作業・割り振りをはっきり述べた人の言葉・エージェントが書いた割り振りの規則)のうち、",
         "書いた規則の判定を締めた(行に人を指す語があること、逆向き・説明の語を外すこと、行為は規則に当たった部分の語だけで決めること)。",
         "(人, 何を) ごとにまとめ、根拠が 2 種類以上そろう項目を「確かな項目」とした。人の ID は伏せる(Q 番号は第 2 版とは別)。", "",
         f"- 項目 {(g.根拠の種類の数 > 0).sum()}・{g[g.根拠の種類の数 > 0].user_id.nunique()} 人。確かな項目 {len(sure)}・{sure.user_id.nunique()} 人"
         f"(旧の判定では {int((g.根拠の種類の数_旧 >= 2).sum())}・{g[g.根拠の種類の数_旧 >= 2].user_id.nunique()} 人)。", "",
         "## 確かな項目(根拠 2 種類以上)", ""]
    for r in sure.itertuples():
        L += [f"### {r.名前}: {r.何を} は人が持つ(根拠: {r.種類})", ""] + [f"- {x}" for x in r.根拠] + [""]
    if len(lost):
        L += ["## 旧の判定では確かな項目だったが、新の判定で根拠が 1 種類になった項目", ""]
        for r in lost.itertuples():
            L += [f"- {r.名前}: {r.何を}(新の根拠: {r.種類 if isinstance(r.種類, str) else 'なし'})"]
        L += [""]
    open("docs/archive/humanmd/humanmd_cases_v3.md", "w").write("\n".join(L))
    print("書き出し: data/derived/case_items_v3.csv、docs/archive/humanmd/humanmd_cases_v3.md")

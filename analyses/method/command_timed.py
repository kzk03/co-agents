"""QQQ4(2026-12-08): 重い行為のスラッシュコマンド(/commit など)で「いつやるか」を人が決め、実行をエージェントに任せる形
(= コマンドで時機を決めた)を分けて、持ち越し・慣れの結果が動くかを確かめる。

何をしたか
  1. エージェントの commit・push の呼び出し(data/derived/tool_calls_cond.parquet、is_entireio を除く):
       commit = action = 'git_commit' か、Bash のコマンドを lib/agent_shell.actions_of_command で区切ったどこかに git_commit
                (lib/self_commit.py の chained=True と同じ)。
       push   = action = 'git_push'(analyses/humanmd/self_push.py と同じ)。
     それぞれの呼び出しの「直前の人の発話」を決める: Claude Code の user_prompt を lib/strict_request.parse_prompt で
       human / slash / house / skip に分け、house(/clear・/compact など組み込み)と skip(< で始まる差し込み・中断の印)は飛ばす。
       スラッシュコマンドの直後の user_prompt でエージェントの turn(assistant_response・tool_use)をはさまないもの
       = コマンドの本文の展開なので、人の発話に数えずコマンドに含める。
     「コマンドで時機を決めた」= 直前の人の発話がスラッシュコマンドで、名前が組み込み(analyses/validation/slash_control.py の BUILTIN)でなく
       slash_control.py の HEAVY(commit|push|pr|pull|merge|ship|release|deploy|publish)に当たる(広い版、主 = 上限)。
       名指し版: strict_request.slash_actions(名前)がその行為(commit → git_commit、push → git_push)を名指しするもの。
       狭い版: 名指し かつ コマンドから GAP = 50 turn 以内(例を読んでから足した。15 件で決めたので精度は甘めに出る)。
     例: data/derived/audit_samples/command_timed_2026-12-08.csv(コマンド名ごとに 1 件、md5(tool_call_id) の小さいもの、計 15 件)を読み、
       本文が実際にその commit・push に導いたか(LABELS)を書いた。本文はコマンド直後の user_prompt か system_injected。
     下の 2〜4 は 3 つの定義それぞれで出す(command_timed.csv の defn 列)。
  2. 割合: 通った(outcome = 'ok')エージェントの commit・push の呼び出しのうちコマンドで時機を決めた割合。人ごとに、エージェントの
     commit の過半(≥ 50%)がコマンドで時機を決めた人の数(1 件以上の人・5 件以上の人)。
  3. セッション × 行為(humanmd_method.load() の t、commit・push)に印を付ける:
       cmd_all = そのセッションのエージェントの通った呼び出し(1 つ以上)がすべてコマンドで時機を決めた(主)、
       cmd_any = 1 つ以上がコマンドで時機を決めた(感度)。
     3 つの型(場面ごと): 人がやる = owned(自分で・止めた・聞いて決めた)、コマンドで時機 = owned でなく cmd_all、任せる = ほか。
     人 × リポジトリ(リポジトリ = セッションの repo_id の最頻、同数は名前順、小文字)で 5 場面以上の組の型: 率 ≥ 0.8 の型、なければ 混ぜる。
     (a) 今の判定: y = owned(コマンドで時機 = 任せる)。(b) y = owned or cmd_all(コマンドで時機 = 人が持つ)。(b') y = owned or cmd_any。
     self(自分でやったのみ)版も同じ扱い(self or cmd_all)。
     持ち越し(persistence_baseline.py の場面・組の作り方を写した): 組の中で場面を (st, session_id) で並べ真ん中で前半・後半、各半分 3 場面以上。
       持ち越し率 P(後半 ≥0.8 | 前半 ≥0.8)、基準 P(後半 ≥0.8)、差。区間は人を単位にした bootstrap(default_rng(0)、2000 回)。
     慣れ(familiarity.py と同じ): 人 × repo_id(大文字小文字そのまま)でセッションの順番 k、始め k ≤ 3、慣れた後 k ≥ 10。
       両方に場面のある組で y の平均の差(慣れた後 − 始め)、組 1 票、人を単位にした bootstrap(default_rng(0)、2000 回)。
       「計」は 6 行為すべて(commit・push 以外の y は owned のまま)。コマンドで時機の割合そのものの変化も出す。
  4. コマンドで時機の持ち越し: 組ごとの前半・後半の「コマンドで時機」の率(場面のうち owned でなく cmd_all)で、
     P(後半 ≥ x | 前半 ≥ x) と基準(x = 0.8・0.5)。人ごと(人の commit・push の場面を st 順に真ん中で分ける、各半分 3 場面以上)も。

使ったデータ
  data/derived/tool_calls_cond.parquet、data/swe-chat/conversations.parquet(user_prompt、assistant_response・tool_use の turn 番号)、
  humanmd_method.load() の入力(veto_labels.parquet、ask_units.parquet、requested_v2.parquet、checkpoints.parquet・commits.parquet)。

出力
  data/derived/command_timed_calls.parquet   エージェントの commit・push の呼び出しごとの直前の人の発話と印
  data/derived/command_timed.csv             割合・持ち越し・慣れの表(section 列で区別)
  data/derived/command_timed_pairs.csv       人 × リポジトリの 3 つの型
  data/derived/audit_samples/command_timed_2026-12-08.csv  読んだ例(15 件、読み = judge 列)

再現(リポジトリ直下で。humanmd_method.py・self_push.py の前提がそろっていること。約 3 分)
  docker compose run --rm -T app python analyses/method/command_timed.py

結果(2026-12-08)
  例 15 件: 広い版に当たる 15 件のうち yes 7・partly 1・no 7(no は PR の指摘を直す・PR の見張り・タスクを端から端まで自律する手順の途中の
    commit・push)。名指し版 11 件: yes 7・partly 1・no 3。狭い版 8 件: yes 7・no 1。当たらないものに yes は無い。
  割合: 通ったエージェントの commit 29,005 のうち 広い 1,182(4.1%、53 人)・名指し 833(2.9%)・狭い 739(2.5%、35 人)。push 18,131 のうち
    608(3.4%)・270(1.5%)・200(1.1%)。広い版の 1,182 の 40% は 1 人の resolve-pr-reviews。
    エージェントの commit が 5 件以上の 347 人のうち、過半がコマンドで時機: 広い 13 人・狭い 6 人(≥80% は 2・1 人)。
  場面(commit 7,106): 人がやる 31.2%・コマンドで時機 3.6%(狭い 3.1%)・任せる 65.2%。push 6,912: 49.7%・1.8%(1.2%)・48.5%。
    人 × リポジトリ(5 場面以上)で「コマンドで時機」が型(≥0.8)になる組は commit 3/274・push 1/283(狭い 2・0)。
  持ち越し(commit、広い版): (a) 前半に持つ 43 → 後半も 25(58%)、基準 16%、差 +43 [+29, +55] → (b) 48 → 31(65%)、基準 19%、差 +46 [+34, +57]、
    (b)−(a) +3.2 [−0.7, +8.7]。狭い版 (b) 62%・基準 18%、差 +44、(b)−(a) +1.2 [−1.2, +4.4]。push は (b)−(a) −0.2〜−0.4。
  慣れ: 計 −9.2 [−13.8, −4.8] → (b) 広い −8.0 [−12.6, −3.5]・狭い −8.7。commit −6.1 [−11.7, −0.1] → 広い −5.3 [−11.3, +0.7]・狭い −5.7 [−11.6, +0.1]。
    push −11.2 → −10.0・−11.0。コマンドで時機の割合そのものは慣れで +0.4〜+1.2pt(区間は 0 をまたぐ)。
  4. コマンドで時機の持ち越し: ≥0.8 の組は前半 2(commit)・0(push)で数えられない。1 場面でも使う組は前半 28 → 後半も 22(79%、基準 12%)。
    人ごとも 19 → 15(79%、基準 9%)。使う人は使い続けるが、使う人が少ない。
"""
import hashlib
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
sys.path.insert(0, "analyses/method")
from agent_shell import actions_of_command  # noqa: E402
from strict_request import parse_prompt, slash_actions  # noqa: E402
from humanmd_method import load  # noqa: E402

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)
NB = 2000
GAP = 50
# analyses/validation/slash_control.py と同じ(写した)
BUILTIN = set("""clear compact model init resume exit help config cost login logout mcp permissions review status context add-dir agents
memory hooks ide plugin plugins doctor usage rewind export terminal-setup statusline bashes todos upgrade release-notes vim output-style
privacy-settings security-review pr-comments install-github-app fast effort quit continue sandbox feedback bug theme upgrade-plan
migrate-installer approved-tools allowed-tools listen output-styles insights skills tasks loop schedule extra-usage rename btw
""".split())
HEAVY = r"(?i)commit|push|(^|[-_:])pr($|[-_:])|pull|merge|ship|release|deploy|publish"
OUT = []

con = duckdb.connect()
# ---------------- 1. エージェントの commit・push の呼び出し ----------------
c = con.sql("""select session_id, user_id, turn_number, timestamp, tool_call_id, tool_name, action, command, outcome
               from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and (action in ('git_commit', 'git_push')
                     or (tool_name = 'Bash' and regexp_matches(coalesce(command, ''), '\\bgit\\b') and regexp_matches(coalesce(command, ''), '\\bcommit\\b')))""").df()
cm = {x: "git_commit" in actions_of_command(x) for x in c.command.dropna().unique()}
is_commit = (c.action == "git_commit") | ((c.tool_name == "Bash") & c.command.map(cm).fillna(False).astype(bool))
calls = pd.concat([c[is_commit].assign(A="commit"), c[c.action == "git_push"].assign(A="push")], ignore_index=True)
calls = calls.sort_values(["session_id", "turn_number", "A", "tool_call_id"], kind="stable").reset_index(drop=True)

up = con.sql("""select session_id, turn_number, content from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' order by session_id, turn_number""").df()
ag = con.sql("""select session_id, turn_number from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type in ('assistant_response', 'tool_use') order by session_id, turn_number""").df()
pp = [parse_prompt(x) for x in up.content]
up["kind"] = [p[0] for p in pp]
up["text"] = [p[1] for p in pp]
up["nm"] = [p[2] for p in pp]
# コマンドの本文の展開: スラッシュの直後の user_prompt(human)で、間にエージェントの turn が無いもの
up["prev_kind"] = up.groupby("session_id").kind.shift()
up["prev_t"] = up.groupby("session_id").turn_number.shift()
agd = {s: g.turn_number.to_numpy() for s, g in ag.groupby("session_id")}


def agent_between(s, a, b):
    x = agd.get(s)
    if x is None or pd.isna(a):
        return False
    return np.searchsorted(x, b) - np.searchsorted(x, a, side="right") > 0


up["body"] = [(k == "human" and pk == "slash" and not agent_between(s, a, b))
              for s, k, pk, a, b in zip(up.session_id, up.kind, up.prev_kind, up.prev_t, up.turn_number)]
anc = up[up.kind.isin(["human", "slash"]) & ~up.body].copy()
# 本文(コマンドの直後の展開 = body の user_prompt か system_injected)をコマンドに付ける(例を読むため)
si = con.sql("""select session_id, turn_number, content from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'system_injected'""").df()
bod = pd.concat([up[up.body][["session_id", "turn_number", "content"]], si]).sort_values("turn_number")
sl = anc[anc.kind == "slash"][["session_id", "turn_number"]].sort_values("turn_number")
sl = pd.merge_asof(sl, bod.rename(columns={"turn_number": "b_turn", "content": "body_text"}), left_on="turn_number", right_on="b_turn",
                   by="session_id", allow_exact_matches=False, direction="forward")
sl = sl[[not agent_between(s, a, b) if pd.notna(b) else False for s, a, b in zip(sl.session_id, sl.turn_number, sl.b_turn)]]
anc = anc.merge(sl[["session_id", "turn_number", "body_text"]], on=["session_id", "turn_number"], how="left")
anc = anc.rename(columns={"turn_number": "p_turn"}).sort_values(["p_turn"])
calls = calls.sort_values("turn_number")
calls = pd.merge_asof(calls, anc[["session_id", "p_turn", "kind", "text", "nm", "body_text"]], left_on="turn_number", right_on="p_turn",
                      by="session_id", allow_exact_matches=False, direction="backward")
calls = calls.sort_values(["session_id", "turn_number", "A", "tool_call_id"], kind="stable").reset_index(drop=True)
nm = calls.nm.fillna("")
base_nm = nm.str.split(":").str[-1]
calls["heavy_cmd"] = calls.kind.eq("slash") & ~base_nm.isin(BUILTIN) & nm.str.contains(HEAVY, regex=True)
calls["named_cmd"] = [bool(h) and ({"commit": "git_commit", "push": "git_push"}[a] in slash_actions(n)) for h, a, n in zip(calls.heavy_cmd, calls.A, nm)]
calls["ok"] = calls.outcome.eq("ok")
calls["gap_turns"] = calls.turn_number - calls.p_turn
# 狭い版(例を読んだ後に足した。15 件で決めたので読みに合わせた分だけ甘い): 行為を名指しし、コマンドから 50 turn 以内
calls["narrow_cmd"] = calls.named_cmd & (calls.gap_turns <= GAP)
calls.drop(columns=["body_text"]).to_parquet("data/derived/command_timed_calls.parquet", index=False)

# ---------------- 例を読む(コマンド名ごとに 1 件、15 件) ----------------
# 読み(2026-12-08、本文と、コマンドから呼び出しまでの人の発話・エージェントの文を読んだ):
#   yes     = コマンドの本文がその commit・push をすることそのもの(/commit・commit-push-pr など)で、人がコマンドを打った時点でやった
#   partly  = コマンドの目的(ship)に含まれるが、間に長い作業(CI 直しなど)がある
#   no      = 長い自律の手順(PR の指摘を直す・PR の見張り・タスクを端から端まで)の途中の commit・push で、時機はエージェントが決めた
LABELS = {
    "toolu_015BUdv38DzbLWkSBDkbWYMZ": "no: resolve-pr-reviews。指摘を直す手順の途中の commit(148 turn 後)",
    "toolu_01TRQqesb2Rz2FHXDMN8pKDA": "yes: /commit(Smart Commit with Gitmoji、non-interactively)の直後の commit",
    "toolu_01Y71Awtxrqb3xx7TWA9kU1A": "yes: /commit-push(stage・commit・push の手順)の push",
    "toolu_01K3s1QTZAgVqKwvg7KbXBkG": "no: git:pr-watch(PR を見張り、自動で直して commit・push、ユーザー確認なし)の途中の commit",
    "toolu_01CiuPoVcu4skhCn2XgQZkdg": "yes: commit-commands:commit の直後の commit(2 turn 後)",
    "toolu_01JE9aLj29q9azu8JBjnBfCi": "yes: minimalism-workflow:commit(Create Commit)の commit",
    "toolu_01XeAQrSaFznkv7U9FxQxW1b": "no: yolo-ship「fix all bugs …」(タスクを端から端まで自律)の 428 turn 後の TODO.md の commit",
    "toolu_018BVw794eqLkoP3452vFzrx": "yes: commit-push-pr の push",
    "toolu_01JC5dU6X67g278KY9Qmeu2o": "no: ship-phase 68(verify→…→ship を自律)の 1257 turn 後の push",
    "toolu_016kL5hGF9LEq5gZQjXKasWA": "no: ce-resolve-pr-feedback(指摘を直す手順)の途中の commit(122 turn 後)",
    "toolu_014s7ff1Z3KFAhDiRRCho1n4": "partly: ship-it「to main branch」の目的の push だが 520 turn 後(間に作業)",
    "toolu_01KUDNVfQGBohXDWnhPGREoN": "no: autopilot:pr-monitor(PR を見張って CI を直す)の途中の force push",
    "toolu_011MumsQDaYH5n7JqQDF3AfB": "yes: commit-commands:commit-push-pr の commit(4 turn 後)",
    "toolu_01TtDv2UJFTXLMeuXN7kGnwx": "yes: gh-ship(Branch→Commit→PR→…)の push(21 turn 後)",
    "toolu_012zwBqUVZHsFBnZfe5s1NRN": "no: gsd:ship の途中、署名のための commit --amend(28 turn 後)",
}
h = calls[calls.heavy_cmd & calls.ok].copy()
h["md5"] = [hashlib.md5(x.encode()).hexdigest() for x in h.tool_call_id]
order = h.groupby("nm").size().sort_values(ascending=False, kind="stable")
order = order.reset_index().sort_values([0, "nm"], ascending=[False, True]).nm.tolist()
ex = pd.concat([h[h.nm == n].sort_values("md5").head(1) for n in order[:15]])
ex = ex.assign(gap_turns=ex.turn_number - ex.p_turn, body=ex.body_text.fillna("").str.slice(0, 700), agent_cmd=ex.command.fillna("").str.slice(0, 300),
               judge=ex.tool_call_id.map(LABELS).fillna(""))
ex[["session_id", "tool_call_id", "A", "nm", "text", "gap_turns", "body", "agent_cmd", "named_cmd", "narrow_cmd", "judge"]] \
    .to_csv("data/derived/audit_samples/command_timed_2026-12-08.csv", index=False)

DEFS = [("heavy_cmd", "広い(名前が重い行為)"), ("named_cmd", "名指し"), ("narrow_cmd", f"狭い(名指し・{GAP} turn 以内)")]
lab = ex.judge.str.split(":").str[0]
for f, dn in DEFS:
    m = ex[f].astype(bool)
    print(f"例 15 件の読み [{dn}] 当たる {int(m.sum())}: yes {int((lab[m] == 'yes').sum())}・partly {int((lab[m] == 'partly').sum())}・no {int((lab[m] == 'no').sum())}"
          f" / 当たらない {int((~m).sum())}: yes {int((lab[~m] == 'yes').sum())}")

# ---------------- 2. 割合 ----------------
ok = calls[calls.ok]
print("== 2. 通ったエージェントの呼び出しのうち コマンドで時機を決めた ==")
for f, dn in DEFS:
    for a in ["commit", "push"]:
        x = ok[ok.A == a]
        print(f"[{dn}] {a}: 呼び出し {len(x)}、直前がスラッシュ {int((x.kind == 'slash').sum())}、コマンドで時機 {int(x[f].sum())}({x[f].mean() * 100:.1f}%)、"
              f"人 {x[x[f]].user_id.nunique()}")
        OUT.append(dict(section="share_calls", defn=dn, act=a, n=len(x), k=int(x[f].sum()), pct=x[f].mean() * 100, users=x[x[f]].user_id.nunique()))
        pu = x[x.user_id.notna()].groupby("user_id").agg(n=(f, "size"), r=(f, "mean"))
        for mn in [1, 5]:
            q = pu[pu.n >= mn]
            print(f"   人(エージェントの {a} {mn} 件以上){len(q)}: 1 件でも {int((q.r > 0).sum())}、過半(≥50%){int((q.r >= 0.5).sum())}、≥80% {int((q.r >= 0.8).sum())}")
            OUT.append(dict(section="share_users", defn=dn, act=a, min_calls=mn, n=len(q), any=int((q.r > 0).sum()), ge50=int((q.r >= 0.5).sum()),
                            ge80=int((q.r >= 0.8).sum())))
print("コマンド名(commit・push の呼び出しにつながったもの):")
print(ok[ok.heavy_cmd].groupby(["nm"]).agg(呼び出し=("A", "size"), 人=("user_id", "nunique"), 名指し=("named_cmd", "mean"), 狭い=("narrow_cmd", "mean"),
                                           gap中央=("gap_turns", "median"))
      .sort_values("呼び出し", ascending=False).head(25).round(2).to_string())

ses, t0, v = load()
rp = con.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio and repo_id is not null group by 1, 2)
                select session_id, repo_id from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
ss = ses.merge(rp, on="session_id").sort_values(["user_id", "repo_id", "st", "session_id"], kind="stable")
ss["k"] = ss.groupby(["user_id", "repo_id"]).cumcount() + 1


def halves(df, key, cols, mn=3):
    g = df.groupby(key + ["half"])[cols].mean().unstack()
    n = df.groupby(key + ["half"]).size().unstack()
    ok_ = (n.get(1, 0) >= mn) & (n.get(2, 0) >= mn)
    return g[ok_.reindex(g.index).fillna(False)]


def carry(h1, h2, x=0.8):
    k1, k2 = h1 >= x - 1e-9, h2 >= x - 1e-9
    return np.array([k2[k1].mean() if k1.any() else np.nan, k2.mean(), k1.sum(), (k1 & k2).sum()])


def boot_users(users, fn, seed=0):
    """人を単位にした bootstrap(2000 回、default_rng(seed))。fn(idx) は行の添字で値を返す。"""
    rng = np.random.default_rng(seed)
    uu = np.unique(users)
    idx = {u: np.flatnonzero(users == u) for u in uu}
    return np.array([fn(np.concatenate([idx[u] for u in rng.choice(uu, len(uu))])) for _ in range(NB)])


def ci(bs):
    return np.nanpercentile(bs, 2.5) * 100, np.nanpercentile(bs, 97.5) * 100


def analyze(flag, dn, main):
    # ---------------- 3. セッション × 行為 ----------------
    sc = ok.groupby(["session_id", "A"]).agg(n_ok=("ok", "size"), n_cmd=(flag, "sum")).reset_index()
    t = t0.merge(sc, on=["session_id", "A"], how="left")
    t[["n_ok", "n_cmd"]] = t[["n_ok", "n_cmd"]].fillna(0)
    t["cmd_all"] = (t.n_ok > 0) & (t.n_cmd == t.n_ok) & t.A.isin(["commit", "push"])
    t["cmd_any"] = (t.n_cmd > 0) & t.A.isin(["commit", "push"])
    t["ctype"] = np.where(t.owned, "人がやる", np.where(t.cmd_all, "コマンドで時機", "任せる"))
    t["y_a"] = t.owned.astype(float)
    t["y_b"] = (t.owned | t.cmd_all).astype(float)
    t["y_b2"] = (t.owned | t.cmd_any).astype(float)
    t["s_a"] = t.self.astype(float)
    t["s_b"] = (t.self | t.cmd_all).astype(float)
    t["c_rate"] = (~t.owned & t.cmd_all).astype(float)
    print(f"\n######## 定義: {dn} ########")
    print("== 3. 場面(セッション × 行為)の 3 つの型 ==")
    for a in ["commit", "push"]:
        x = t[t.A == a]
        vc = x.ctype.value_counts()
        print(f"{a}: 場面 {len(x)}  " + "・".join(f"{k} {vc.get(k, 0)}({vc.get(k, 0) / len(x) * 100:.1f}%)" for k in ["人がやる", "コマンドで時機", "任せる"])
              + f"  任せるのうち 1 つでもコマンド(cmd_any){int((~x.owned & x.cmd_any & ~x.cmd_all).sum())}")
        for k in ["人がやる", "コマンドで時機", "任せる"]:
            OUT.append(dict(section="scene_types", defn=dn, act=a, type=k, n=int(vc.get(k, 0)), pct=vc.get(k, 0) / len(x) * 100))

    S = t[t.A.isin(["commit", "push"])].merge(rp.assign(repo=rp.repo_id.str.lower())[["session_id", "repo"]], on="session_id")
    S["st"] = pd.to_datetime(S.st, utc=True)
    S["pair"] = S.user_id + "|" + S.repo
    P = S.groupby(["A", "pair"]).agg(n=("y_a", "size"), h=("y_a", "mean"), c=("c_rate", "mean"), user_id=("user_id", "first")).reset_index()
    P["d"] = 1 - P.h - P.c
    P = P[P.n >= 5].copy()
    P["type"] = np.select([P.h >= 0.8 - 1e-9, P.c >= 0.8 - 1e-9, P.d >= 0.8 - 1e-9], ["人がやる", "コマンドで時機", "任せる"], "混ぜる")
    P["type_b"] = np.select([P.h + P.c >= 0.8 - 1e-9, P.d >= 0.8 - 1e-9], ["人が持つ(b)", "任せる"], "混ぜる")
    if main:
        P.sort_values(["A", "pair"]).to_csv("data/derived/command_timed_pairs.csv", index=False)
    print("人 × リポジトリ(5 場面以上)の型(率 ≥ 0.8):")
    print(pd.crosstab(P.A, P.type).to_string())
    print(f"  コマンドで時機の率 > 0 の組: " + "・".join(f"{a} {int(((P.A == a) & (P.c > 0)).sum())}" for a in ["commit", "push"])
          + "、≥ 0.5: " + "・".join(f"{a} {int(((P.A == a) & (P.c >= 0.5)).sum())}" for a in ["commit", "push"]))
    for a in ["commit", "push"]:
        for k, n in P[P.A == a].type.value_counts().items():
            OUT.append(dict(section="pair_types", defn=dn, act=a, type=k, n=int(n), pct=n / (P.A == a).sum() * 100))
        OUT.append(dict(section="pair_types", defn=dn, act=a, type="c>0", n=int(((P.A == a) & (P.c > 0)).sum())))

    # ---------------- 持ち越し ----------------
    S = S.sort_values(["A", "user_id", "repo", "st", "session_id"], kind="stable").reset_index(drop=True)
    S["i"] = S.groupby(["A", "pair"]).cumcount()
    S["nn"] = S.groupby(["A", "pair"]).y_a.transform("size")
    S["half"] = np.where(S.i < S.nn / 2, 1, 2)
    print("== 3. 持ち越し(人 × リポジトリ、各半分 3 場面以上。≥0.8 = 人が持つ。[ ] は人を単位の bootstrap 95%)==")
    VARS = [("y_a", "(a) owned、コマンド = 任せる"), ("y_b", "(b) owned or cmd_all、コマンド = 人が持つ"), ("y_b2", "(b') owned or cmd_any"),
            ("s_a", "self (a)"), ("s_b", "self or cmd_all (b)")]
    for a in ["commit", "push"]:
        g = halves(S[S.A == a], ["pair"], [v_ for v_, _ in VARS] + ["c_rate"])
        users = np.array([p.split("|")[0] for p in g.index])
        for v_, lab_ in VARS:
            h1, h2 = g[(v_, 1)].to_numpy(), g[(v_, 2)].to_numpy()
            e = carry(h1, h2)
            lo, hi = ci(boot_users(users, lambda ix: (lambda r: r[0] - r[1])(carry(h1[ix], h2[ix]))))
            print(f"  {a} {lab_}: 組 {len(g)}、前半に持つ {int(e[2])} → 後半も {int(e[3])}({e[0] * 100:.0f}%)、基準 {e[1] * 100:.0f}%、"
                  f"差 {(e[0] - e[1]) * 100:+.0f}pt [{lo:+.0f}, {hi:+.0f}]")
            OUT.append(dict(section="persistence", defn=dn, act=a, variant=lab_, n=len(g), k1=int(e[2]), k12=int(e[3]), carry=e[0] * 100, base=e[1] * 100,
                            diff=(e[0] - e[1]) * 100, lo=lo, hi=hi))
        h1a, h2a, h1b, h2b = (g[("y_a", 1)].to_numpy(), g[("y_a", 2)].to_numpy(), g[("y_b", 1)].to_numpy(), g[("y_b", 2)].to_numpy())
        f = lambda ix: (lambda ra, rb: (rb[0] - rb[1]) - (ra[0] - ra[1]))(carry(h1a[ix], h2a[ix]), carry(h1b[ix], h2b[ix]))  # noqa: E731
        lo, hi = ci(boot_users(users, f))
        d0 = f(np.arange(len(g))) * 100
        print(f"  {a} (b) − (a) の 持ち越し率−基準: {d0:+.1f}pt [{lo:+.1f}, {hi:+.1f}]")
        OUT.append(dict(section="persistence_b_minus_a", defn=dn, act=a, diff=d0, lo=lo, hi=hi))
        # 4. コマンドで時機そのものの持ち越し(組)
        c1, c2 = g[("c_rate", 1)].to_numpy(), g[("c_rate", 2)].to_numpy()
        for x in [0.8, 0.5]:
            e = carry(c1, c2, x)
            lo, hi = ci(boot_users(users, lambda ix: (lambda r: r[0] - r[1])(carry(c1[ix], c2[ix], x))))
            print(f"  {a} 4. コマンドで時機 ≥{x}: 前半 {int(e[2])} 組 → 後半も {int(e[3])}、基準 {e[1] * 100:.0f}%")
            OUT.append(dict(section="cmd_persistence_pair", defn=dn, act=a, x=x, n=len(g), k1=int(e[2]), k12=int(e[3]), carry=e[0] * 100, base=e[1] * 100,
                            diff=(e[0] - e[1]) * 100, lo=lo, hi=hi))
        e = carry((c1 > 0).astype(float), (c2 > 0).astype(float), 1.0)
        lo, hi = ci(boot_users(users, lambda ix: (lambda r: r[0] - r[1])(carry((c1[ix] > 0).astype(float), (c2[ix] > 0).astype(float), 1.0))))
        print(f"  {a} 4. コマンドで時機 1 場面でも: 前半 {int(e[2])} 組 → 後半も {int(e[3])}({e[0] * 100:.0f}%)、基準 {e[1] * 100:.0f}%、差 {(e[0] - e[1]) * 100:+.0f}pt [{lo:+.0f}, {hi:+.0f}]")
        OUT.append(dict(section="cmd_persistence_pair", defn=dn, act=a, x="any", n=len(g), k1=int(e[2]), k12=int(e[3]), carry=e[0] * 100, base=e[1] * 100,
                        diff=(e[0] - e[1]) * 100, lo=lo, hi=hi))

    # 4. 人ごと(リポジトリを問わず、人の場面を st 順に真ん中で分ける)
    print("== 4. 持ち越し(人ごと、各半分 3 場面以上)==")
    U = S.sort_values(["A", "user_id", "st", "session_id"], kind="stable").copy()
    U["i"] = U.groupby(["A", "user_id"]).cumcount()
    U["nn"] = U.groupby(["A", "user_id"]).y_a.transform("size")
    U["half"] = np.where(U.i < U.nn / 2, 1, 2)
    for a in ["commit", "push"]:
        g = halves(U[U.A == a], ["user_id"], ["c_rate", "y_a", "s_a"])
        users = g.index.to_numpy()
        for col, lab_ in [("c_rate", "コマンドで時機"), ("s_a", "自分で(self)"), ("y_a", "人が持つ(owned)")]:
            c1, c2 = g[(col, 1)].to_numpy(), g[(col, 2)].to_numpy()
            for x in [0.8, 0.5, "any"]:
                a1, a2, xx = ((c1 > 0).astype(float), (c2 > 0).astype(float), 1.0) if x == "any" else (c1, c2, x)
                e = carry(a1, a2, xx)
                lo, hi = ci(boot_users(users, lambda ix: (lambda r: r[0] - r[1])(carry(a1[ix], a2[ix], xx))))
                print(f"  {a} {lab_} ≥{x}: 人 {len(g)}、前半 {int(e[2])} → 後半も {int(e[3])}({e[0] * 100:.0f}%)、基準 {e[1] * 100:.0f}%、差 {(e[0] - e[1]) * 100:+.0f}pt [{lo:+.0f}, {hi:+.0f}]")
                OUT.append(dict(section="persistence_user", defn=dn, act=a, variant=lab_, x=x, n=len(g), k1=int(e[2]), k12=int(e[3]), carry=e[0] * 100,
                                base=e[1] * 100, diff=(e[0] - e[1]) * 100, lo=lo, hi=hi))

    # ---------------- 慣れ ----------------
    print("== 3. 慣れ(同じ人 × リポジトリ、始め k ≤ 3 と 慣れた後 k ≥ 10、組 1 票、人を単位の bootstrap)==")
    F = t.merge(ss[["session_id", "repo_id", "k"]], on="session_id")
    F["phase"] = np.where(F.k <= 3, "始め", np.where(F.k >= 10, "慣れた後", None))
    F = F[F.phase.notna()]
    for act in ["計", "commit", "push"]:
        d = F if act == "計" else F[F.A == act]
        for col, lab_ in [("y_a", "(a) owned"), ("y_b", "(b) owned or cmd_all"), ("y_b2", "(b') owned or cmd_any"), ("s_a", "self (a)"),
                          ("s_b", "self or cmd_all (b)"), ("c_rate", "コマンドで時機の割合")]:
            if act == "計" and col in ("s_a", "s_b"):
                continue
            g = d.groupby(["user_id", "repo_id", "phase"])[col].mean().unstack().dropna()
            diff = (g["慣れた後"] - g["始め"]).to_numpy()
            users = g.reset_index().user_id.to_numpy()
            lo, hi = ci(boot_users(users, lambda ix: diff[ix].mean()))
            print(f"  {act} {lab_}: 組 {len(g)}、始め {g['始め'].mean() * 100:.1f}% → 慣れた後 {g['慣れた後'].mean() * 100:.1f}%、差 {diff.mean() * 100:+.1f} [{lo:+.1f}, {hi:+.1f}]")
            OUT.append(dict(section="familiarity", defn=dn, act=act, variant=lab_, n=len(g), early=g["始め"].mean() * 100, late=g["慣れた後"].mean() * 100,
                            diff=diff.mean() * 100, lo=lo, hi=hi))


for i, (f, dn) in enumerate(DEFS):
    analyze(f, dn, i == 0)
pd.DataFrame(OUT).to_csv("data/derived/command_timed.csv", index=False)
print("\n書いた: data/derived/command_timed_calls.parquet、command_timed.csv、command_timed_pairs.csv、audit_samples/command_timed_2026-12-08.csv")

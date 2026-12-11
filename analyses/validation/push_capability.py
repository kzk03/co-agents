"""HHH4(2026-12-07): 「人が push・merge を持つ」のは、エージェントにそもそもできなかった(git の認証が無い・ネットにつながらない・
gh が未ログイン)からではないか、という査読の疑い(F2/F3)を、エージェントの push・gh の呼び出しの結果から確かめる。

何をしたか
  1. 呼び出しを集める: data/derived/tool_calls_cond.parquet(is_entireio を除く)の
       Bash で lib/agent_shell.actions_of_command が git_push・gh_pr_create・gh_pr_merge を返すもの、
       Bash で「gh pr|api|issue|run|repo|release|workflow|auth|search|…」を呼ぶもの(gh_other)、
       MCP の GitHub ツール(mcp__*github*。create_pull_request / merge_pull_request / それ以外)。
     結果の文は data/swe-chat/conversations.parquet の tool_result(tool_call_id で結ぶ。複数あれば turn_number の最初)。
  2. 結果を分ける(上から順に):
       人が止めた        : outcome が rejected・interrupted、または結果が「doesn't want to proceed」「Permission for this action was denied」
       不明(背景)       : 「Command running in background」(結果がログに無い)
       (MCP)失敗          : 結果が Error / failed to / MCP error で始まる → AUTH に当たれば 認証・権限・ネットの失敗、ほかは その他の失敗。それ以外は 成功
       保護・規則で拒否   : push を含み、protected branch・GH006・GH013・repository rule・push declined(認証は通っている)
       認証・権限・ネットの失敗: 終了コードが 0 でなく AUTH に当たる、または終了コード 0 でも(パイプで隠れる)STRICT に当たる
       その他の失敗       : 終了コードが 0 でない(「Exit code N」「Error:」で始まる)、または push を含み「! [rejected]」「error: failed to push」「fatal:」、
                            または PR 作成で「pull request create failed」
       成功らしい(印なし): 終了コード 0 だが、push なら「a -> b」「Everything up-to-date」「[new branch]」「To <remote>」が無い、
                            PR 作成なら PR の URL が無い(-q・| tail・2>/dev/null で出力を捨てたものが多い)
       成功               : それ以外(push は印あり、gh は終了コード 0 で失敗の文なし)
     AUTH = could not read Username・Authentication failed・Invalid username or token・gh auth login・not logged in・Bad credentials・HTTP 401/403・
            Requires authentication・Permission denied (publickey)・Permission to X denied・Write access not granted・Host key verification failed・
            Could not resolve host・Could not read from remote repository・unable to access・Failed to connect・Connection timed out/refused・
            error connecting to・dial tcp・i/o timeout・Resource not accessible・does not have permission・No SSH private key・sign_and_send_pubkey・
            forbids access via・token が invalid/expired・「none of the git remotes configured … point to a known GitHub host」(gh が使えない構成)。
     STRICT = AUTH のうちエラーの書式に限ったもの(説明文・PR 本文に出る語を避ける)。
     読み(md5(tool_call_id) の順、認証・権限・ネットの失敗 25 件と、ほかの分類 5 件ずつ)を JUDGED_TABLE に書き、audit_samples に出した。
  3. 人×リポジトリ(組)ごとの「できたか」: セッションのリポジトリは persistence_baseline.py と同じ(tool_calls_cond の repo_id の最頻、同数は名前順、小文字)。
       push 成功        : この組でエージェントの push が「成功」したことがある
       gh 成功          : この組で gh・GitHub API(MCP)の呼び出しが「成功」したことがある(gh が認証済みで、ネットにつながる)
       別のリポジトリで成功: 同じ人のエージェントが別のリポジトリで push か gh に成功したことがある(同じ手元の認証)
     階層の分類(上から): A この組で push 成功 / B この組で gh 成功(push 成功なし)/ C 別のリポジトリで成功 /
       D 認証・権限・ネットの失敗だけ(この人のどこにも成功なし)/ E ほかの失敗・止められた・背景だけ / F 試していない(push も gh も呼んでいない)。
     注意: A は「この組でエージェントが push した」なので、人が push を持つ割合と機械的に逆向きにつながる(持つ組ほど A になりにくい)。
       そこで「独立の印」= B か C(この組の push に依らない印。gh が使える・同じ人の手元で push できる)も別に作る。
  4. 割合の表: (i) persistence_baseline のペア表(push・merge、各半分 3 場面以上)の 全部 / 通して持つ(率 ≥ 0.8)/ 前半に持つ(h1 ≥ 0.8)/
     通して任せる(≤ 0.2)、owned と self、(ii) self_push.py の人(push が起きたセッション 5 以上)の ほぼ自分で / ほか(人ごとの成功の印)、
     (iii) merge: self_merge_prs.csv の人の merge の PR のうち agent_created(エージェントが gh・MCP で作った記録がある)割合。
  5. 制限した推定(書き写さず、元の源を exec して関数・表を使う。humanmd_method.load は 1 回だけ呼んで使い回す):
     持ち越し: persistence_baseline.py の 231 行目「RA, RB, PT = [], [], []」の前までを exec し、pair_table・stats で
       push・merge の 持ち越し率・基準・持ち越し率−基準・κ2 を、全部と制限した組(能力の印あり)で出す。
     慣れ: familiarity.py の「rng = np.random.default_rng(0)」の前までを exec し、t(場面・phase)で push の owned・self の 慣れた後 − 始め を
       全部と制限した組で出す。時期の問題(始めは認証が無く後で整えた)に備え、「始めの終わりまでに印がある」組(B・C の印、または push 成功の時刻が
       この組の 3 セッション目の最後の呼び出し以前)の版と、始め・慣れた後の push の呼び出しの認証失敗の率も出す。
     区間はどれも人を単位にした bootstrap(numpy default_rng(0)、2000 回)。全部と制限を同じ引き直しで出し、差(制限 − 全部)の区間も付ける。
     並び: 組・人は名前順、呼び出しは tool_call_id の順。

使ったデータ
  data/derived/tool_calls_cond.parquet、data/swe-chat/conversations.parquet(tool_result)、data/derived/self_merge_prs.csv、
  humanmd_method.load() の入力(veto_labels・ask_units・requested_v2・checkpoints・commits)、analyses/humanmd/self_push.py。

出力
  data/derived/push_capability_calls.parquet  呼び出しごと(tool_call_id, session_id, user_id, repo, kinds, cls, ts)
  data/derived/push_capability_pairs.csv      組ごとの印と階層の分類
  data/derived/push_capability_shares.csv     組・人の群ごとの A〜F の割合
  data/derived/push_capability_persist.csv    持ち越しの指標(全部 対 制限)
  data/derived/push_capability_familiar.csv   慣れの差(全部 対 制限)と認証失敗の率
  data/derived/audit_samples/push_capability_2026-12-07.csv  読んだ例と判断

再現(リポジトリ直下で。humanmd_method.py・persistence_baseline.py・familiarity.py・self_merge.py の前提がそろっていること)
  docker compose run --rm -T app python analyses/validation/push_capability.py

結果(2026-12-07、約 3 分。2 回流して 6 つの出力の md5 が一致)
  呼び出し 67,398(4,676 セッション): 成功 59,190・成功らしい(印なし)2,114・その他の失敗 2,628・背景 2,530・人が止めた 348・
    認証・権限・ネットの失敗 535(0.8%)・保護・規則で拒否 53。push 16,337 のうち認証・ネットの失敗 163(1.0%)。
  読み: 認証・権限・ネットの失敗 25 件中 正しい 23・不明 2(同じ呼び出しの別の gh は通った)。dial tcp の 8 件は同じ 1 人。保護 4/5(誤り 1 は entire のフック)。
    push 成功 5/5。印なし は 3/5 が実は成功・2 不明 → 能力の印は少なめに出ている。その他の失敗 5/5 は認証ではない。
  割合(push、owned、各半分 3 場面以上の組): 前半に持つ 102 組 = A 57.8%・B 10.8・C 4.9・D(認証・ネットの失敗だけ)2.9・E 1.0・F(試していない)22.5。
    通して持つ 87 組 = A 50.6・B 12.6・C 5.7・D 3.4・E 1.1・F 26.4(いずれかの印 69.0%)。通して任せる 51 組 = A 100。
    人(self_push の ほぼ自分で 74 人): どこかで push 成功 44.6%・いずれかの印 56.8%・認証・ネットの失敗だけ 4.1%・試したが成功なし 1.4%・
    push も gh も呼んでいない 37.8%(それ以外の 168 人は 100% 印あり)。
  merge: 通して人が持つ 28 組で この組の gh 成功 96.4%・PR 作成成功 89.3%・gh pr merge 成功 39.3%・閲覧系 gh 成功 92.9%。
    人の merge の PR 775 のうち 55.1% はエージェントが gh・MCP で作った記録がある(エージェントの merge の PR では 92.6%)。
  持ち越し(push・owned、人を単位の bootstrap): 全部 259 組 持ち越し率 61.8%・基準 30.1%・差 +31.6 [24.6, 39.1]・κ2 0.55。
    独立の印の 209 組: 44.3%・19.6%・+24.6 [14.9, 35.1]・κ2 0.39(全部との差 −7.0 [−13.3, −1.5])。同じ人の別リポジトリで成功 91 組: +30.6 [17.5, 45.4]・κ2 0.53。
    いずれかの印 232 組: +26.0 [17.4, 35.3]。この組で push 成功 215 組(機械的に持つ率が下がる): +17.6 [8.7, 28.1]。
    self 版: 全部 +38.2 → 独立の印 +30.4 [18.5, 42.9]。印なしの 27 組はすべて前後とも持つ組(持ち越し率 = 基準 = 100%)。
    merge: 独立の印 48/49 組、PR 作成成功 44 組で 27/27 → 26/26・24/24、指標は変わらない。
  慣れ(push、慣れた後 − 始め): owned 全部 −11.2 [−16.6, −5.9] → 独立の印 −11.2・いずれかの印 −12.0・始めの終わりまでに独立の印 −9.0 [−15.8, −2.5]・
    始めの終わりまでにいずれかの印 −6.3 [−13.0, +0.3]。self 全部 −8.2 [−13.9, −2.6] → 独立の印 −7.3 [−13.9, −0.8]・
    始めの終わりまでに独立の印 −2.5 [−9.2, +3.6]・いずれかの印 −1.0 [−7.3, +5.1]。減りは「始めに印のない組」(始めの率 97%、self −28.3)に集まる。
    push の認証・ネットの失敗の率は 始め 1.1%(16/1,425)・慣れた後 1.1%(112/10,651)で変わらない。
"""
import contextlib
import hashlib
import io
import re
import runpy
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
sys.path.insert(0, "analyses/method")
from agent_shell import actions_of_command  # noqa: E402
import humanmd_method  # noqa: E402

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)
pd.set_option("display.max_colwidth", 200)
NB, SEED = 2000, 0
AUD = "data/derived/audit_samples/push_capability_2026-12-07.csv"
con = duckdb.connect()

# ---------------- 1. 呼び出し ----------------
d = con.sql("""
 with u as (select session_id, user_id, tool_call_id, tool_name, command, outcome, timestamp ts from 'data/derived/tool_calls_cond.parquet'
            where not is_entireio and ((tool_name = 'Bash' and regexp_matches(coalesce(command, ''), '\\bpush\\b|\\bgh\\b'))
                 or regexp_matches(lower(tool_name), '^mcp__.*github')))
 select u.*, r.content, r.turn_number rt from u left join 'data/swe-chat/conversations.parquet' r
   on r.tool_call_id = u.tool_call_id and r.turn_type = 'tool_result' and r.agent = 'Claude Code'""").df()
d = d.sort_values(["tool_call_id", "rt", "content"], na_position="last", kind="stable").drop_duplicates("tool_call_id").reset_index(drop=True)
GH = re.compile(r"(?:^|[\s;&|(`$])gh\s+(pr|api|issue|run|repo|release|workflow|auth|search|label|secret|browse|status|cache|variable|project)\b")


def kinds(tool_name, cmd):
    if tool_name != "Bash":
        t = tool_name.lower()
        return {"mcp_merge"} if "merge_pull_request" in t else {"mcp_create"} if "create_pull_request" in t else {"mcp_other"}
    c = cmd or ""
    a = actions_of_command(c)
    k = {x for x, y in (("push", "git_push"), ("pr_create", "gh_pr_create"), ("pr_merge", "gh_pr_merge")) if y in a}
    for m in GH.finditer(c):
        if m.group(1) != "pr" or not ({"pr_create", "pr_merge"} & k):
            k.add("gh_other")
    return k


d["kinds"] = [kinds(a, b) for a, b in zip(d.tool_name, d.command)]
d = d[d.kinds.map(len) > 0].reset_index(drop=True)
AUTH = re.compile(r"could not read (?:Username|Password)|Authentication failed|Invalid username or (?:password|token)|gh auth login|not logged in(?:to)?|"
                  r"Bad credentials|HTTP 40[13]|40[13] (?:Unauthorized|Forbidden)|status code: 40[13]|returned error: 40[13]|Requires authentication|"
                  r"Permission denied \(publickey|Permission to \S+ denied|remote: Permission|Write access to repository not granted|"
                  r"Host key verification failed|Could not resolve host|Could not read from remote repository|unable to access|Failed to connect|"
                  r"Connection (?:timed out|refused)|Network is unreachable|error connecting to|dial tcp|i/o timeout|Resource not accessible|"
                  r"does not have (?:the correct )?permission|must have (?:admin|write|push)|terminal prompts disabled|No SSH private key|"
                  r"sign_and_send_pubkey|forbids access via|token .{0,30}(?:invalid|expired)|none of the git remotes configured", re.I)
STRICT = re.compile(r"fatal: could not read (?:Username|Password)|fatal: Authentication failed|Invalid username or (?:password|token)|"
                    r"To get started with GitHub CLI|You are not logged into|HTTP 40[13]: |non-200 OK status code: 40[13]|"
                    r"Permission denied \(publickey\)|ERROR: Permission to \S+ denied|remote: Permission to \S+ denied|Host key verification failed|"
                    r"Could not resolve host(?:name)?: |fatal: Could not read from remote repository|fatal: unable to access '|"
                    r"Failed to connect to \S+ port|error connecting to api\.github\.com|dial tcp [\d.:]+: (?:i/o timeout|connect)|"
                    r"none of the git remotes configured|No SSH private key found|sign_and_send_pubkey: signing failed", re.I)
PROT = re.compile(r"protected branch|GH006|GH013|repository rule|push declined", re.I)
FAILP = re.compile(r"! \[(?:remote )?rejected\]|error: failed to push|(?:^|\n)fatal:|error: src refspec|has no upstream branch", re.I)
PUSHOK = re.compile(r"\S+ -> \S+|Everything up-to-date|\[new branch\]|\[new tag\]|\[deleted\]|(?:^|\n)To (?:https?://|git@|ssh://|\S+:\S+)", re.I)
PRURL = re.compile(r"github\.com/[\w.-]+/[\w.-]+/pull/\d+")
NZ = re.compile(r"\s*(?:Exit code [1-9]|Error:?\s)")


def classify(tool_name, outcome, content, k):
    c = content if isinstance(content, str) else ""
    if outcome in ("rejected", "interrupted") or c.startswith("The user doesn't want to proceed") or "Permission for this action was denied" in c[:300]:
        return "人が止めた"
    if c.startswith("Command running in background"):
        return "不明(背景)"
    if tool_name != "Bash":
        if re.match(r"\s*(?:Error|failed to|MCP error)", c, re.I):
            return "認証・権限・ネットの失敗" if AUTH.search(c) else "その他の失敗"
        return "成功"
    nz = bool(NZ.match(c))
    if "push" in k and PROT.search(c):
        return "保護・規則で拒否"
    if (nz and AUTH.search(c)) or STRICT.search(c):
        return "認証・権限・ネットの失敗"
    if nz:
        return "その他の失敗"
    if "push" in k and FAILP.search(c):
        return "その他の失敗"
    if "pr_create" in k and re.search(r"pull request create failed", c, re.I):
        return "その他の失敗"
    if "push" in k and not PUSHOK.search(c):
        return "成功らしい(印なし)"
    if "pr_create" in k and not PRURL.search(c):
        return "成功らしい(印なし)"
    return "成功"


d["cls"] = [classify(a, b, c, k) for a, b, c, k in zip(d.tool_name, d.outcome, d.content, d.kinds)]
d["kstr"] = d.kinds.map(lambda s: "+".join(sorted(s)))
print(f"push・gh・GitHub MCP の呼び出し {len(d)}(セッション {d.session_id.nunique()})")
print(pd.crosstab(d.kstr, d.cls, margins=True).to_string())

# 読んだ例(md5 の順)
d["h"] = d.tool_call_id.map(lambda x: hashlib.md5(x.encode()).hexdigest())
ds = d.sort_values("h", kind="stable")
_OK, _NG, _UN = "正しい", "誤り", "不明"


def excerpt(c, cmd_kinds):
    c = c if isinstance(c, str) else ""
    m = AUTH.search(c) or PROT.search(c)
    st = max(0, m.start() - 200) if m else 0
    return c[st:st + 400].replace("\n", " | ")


aud = []
for cl, n in [("認証・権限・ネットの失敗", 25), ("保護・規則で拒否", 5), ("成功", 5), ("成功らしい(印なし)", 5), ("その他の失敗", 5)]:
    sub = ds[ds.cls == cl]
    if cl == "成功":
        sub = sub[sub.kinds.map(lambda s: "push" in s)]
    for r in sub.head(n).itertuples():
        aud.append(dict(分類=cl, tool_call_id=r.tool_call_id, session_id=r.session_id, 種類=r.kstr,
                        コマンド=str(r.command if isinstance(r.command, str) else r.tool_name)[:300].replace("\n", " "),
                        結果の抜き出し=excerpt(r.content, r.kinds)))
aud = pd.DataFrame(aud)

# ---------------- 2. 組(人×リポジトリ)----------------
rp = con.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio and repo_id is not null group by 1, 2)
                select session_id, lower(repo_id) repo from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df()
su = con.sql("""select session_id, any_value(user_id) user_id from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1""").df()
d = d.drop(columns="user_id").merge(su, on="session_id").merge(rp, on="session_id", how="left")
d["pair"] = d.user_id + "|" + d.repo
GHK = {"gh_other", "pr_create", "pr_merge", "mcp_other", "mcp_create", "mcp_merge"}
d["is_push"] = d.kinds.map(lambda s: "push" in s)
d["is_gh"] = d.kinds.map(lambda s: bool(s & GHK))
d["ok"] = d.cls == "成功"
d["auth"] = d.cls == "認証・権限・ネットの失敗"
d["push_ok"] = d.is_push & d.ok
d["gh_ok"] = d.is_gh & d.ok
d["prc_ok"] = d.kinds.map(lambda s: bool(s & {"pr_create", "mcp_create"})) & d.ok
d["prm_ok"] = d.kinds.map(lambda s: bool(s & {"pr_merge", "mcp_merge"})) & d.ok
d["gh_view_ok"] = d.kinds.map(lambda s: bool(s & {"gh_other", "mcp_other"})) & d.ok
d[["tool_call_id", "session_id", "user_id", "repo", "kstr", "cls", "ts"]].sort_values("tool_call_id").to_parquet(
    "data/derived/push_capability_calls.parquet", index=False)

flags = ["push_ok", "gh_ok", "prc_ok", "prm_ok", "gh_view_ok", "auth", "is_push", "is_gh"]
dp = d[d.repo.notna()]
P = dp.groupby("pair")[flags].any()
P["push_try"], P["gh_try"] = P.pop("is_push"), P.pop("is_gh")
P["push_auth"] = dp[dp.is_push].groupby("pair").auth.any().reindex(P.index, fill_value=False)
U = d.groupby("user_id")[["push_ok", "gh_ok", "auth"]].any()
# 同じ人の別のリポジトリでの成功: 人ごとの成功したリポジトリの数から、この組のぶんを除く
succ_repos = dp[dp.push_ok | dp.gh_ok].groupby("user_id").repo.agg(lambda s: set(s))


def cap_table(pairs):
    """pairs = 'user|repo' の配列 → 印と A〜F の分類の表。"""
    T = pd.DataFrame(index=pd.Index(sorted(set(pairs)), name="pair"))
    T["user_id"] = T.index.str.split("|").str[0]
    T["repo"] = T.index.str.split("|", n=1).str[1]
    for c in ["push_ok", "gh_ok", "prc_ok", "prm_ok", "gh_view_ok", "auth", "push_try", "gh_try", "push_auth"]:
        T[c] = P[c].reindex(T.index).fillna(False).astype(bool)
    T["other_repo_ok"] = [bool(succ_repos.get(u, set()) - {r}) for u, r in zip(T.user_id, T.repo)]
    T["user_auth"] = T.user_id.map(U.auth).fillna(False).astype(bool)
    T["user_any_ok"] = T.user_id.map(U.push_ok | U.gh_ok).fillna(False).astype(bool)
    T["indep"] = T.gh_ok | T.other_repo_ok
    T["any_cap"] = T.push_ok | T.indep
    cat = np.select([T.push_ok, T.gh_ok, T.other_repo_ok, T.auth | (T.user_auth & ~T.user_any_ok), T.push_try | T.gh_try],
                    ["A この組で push 成功", "B この組で gh 成功", "C 別のリポジトリで成功", "D 認証・ネットの失敗だけ", "E ほかの失敗・止め・背景だけ"],
                    "F 試していない")
    T["cat"] = cat
    return T


# ---------------- 3. load は 1 回だけ ----------------
_orig_load = humanmd_method.load
_cache = {}


def _cached_load():
    if "v" not in _cache:
        _cache["v"] = _orig_load()
    return tuple(x.copy() for x in _cache["v"])


humanmd_method.load = _cached_load


def exec_prefix(path, marker):
    src = open(path, encoding="utf-8").read()
    i = src.index(marker)
    ns = {"__name__": "hhh4_" + path.rsplit("/", 1)[-1].removesuffix(".py"), "__file__": path}
    with contextlib.redirect_stdout(io.StringIO()):
        exec(compile(src[:i], path, "exec"), ns)
    return ns


PB = exec_prefix("analyses/method/persistence_baseline.py", "RA, RB, PT = [], [], []")
FM = exec_prefix("analyses/method/familiarity.py", "rng = np.random.default_rng(0)")
pair_table, pstats = PB["pair_table"], PB["stats"]

# ---------------- 4. 割合の表 ----------------
CATS = ["A この組で push 成功", "B この組で gh 成功", "C 別のリポジトリで成功", "D 認証・ネットの失敗だけ", "E ほかの失敗・止め・背景だけ", "F 試していない"]
share_rows = []


def add_share(label, T):
    r = dict(群=label, 組=len(T), 人=T.user_id.nunique())
    for c in CATS:
        r[c] = (T.cat == c).mean() * 100 if len(T) else np.nan
    r["独立の印(B か C、A でも可)"] = T.indep.mean() * 100
    r["いずれかの印"] = T.any_cap.mean() * 100
    r["この組で gh 成功"] = T.gh_ok.mean() * 100
    r["この組で PR 作成成功"] = T.prc_ok.mean() * 100
    r["この組で gh pr merge 成功"] = T.prm_ok.mean() * 100
    r["認証・ネットの失敗あり(この組)"] = T.auth.mean() * 100
    r["push の認証・ネットの失敗あり(この組)"] = T.push_auth.mean() * 100
    share_rows.append(r)


PT = {}
for ycol, ver in [("y_owned", "owned"), ("y_self", "self")]:
    c = pair_table(ycol)
    c["user_id"] = c.pair.str.split("|").str[0]
    c["all_h"] = (c.s1 + c.s2) / (c.n1 + c.n2)
    PT[ver] = c
    for a in (["push", "merge"] if ver == "owned" else ["push"]):
        ca = c[c.A == a]
        CT = cap_table(ca.pair)
        add_share(f"{a}[{ver}] 組 全部(各半分 3 場面以上)", CT)
        add_share(f"{a}[{ver}] 通して人が持つ(≥0.8)", CT.loc[ca[ca.all_h >= 0.8 - 1e-9].pair])
        add_share(f"{a}[{ver}] 前半に持つ(h1≥0.8)", CT.loc[ca[ca.h1 >= 0.8 - 1e-9].pair])
        add_share(f"{a}[{ver}] 前半に持つ→後半も持つ", CT.loc[ca[(ca.h1 >= 0.8 - 1e-9) & (ca.h2 >= 0.8 - 1e-9)].pair])
        add_share(f"{a}[{ver}] 通して任せる(≤0.2)", CT.loc[ca[ca.all_h <= 0.2 + 1e-9].pair])
# 人ごと(self_push.py の「ほぼ自分で」)
with contextlib.redirect_stdout(io.StringIO()):
    SPN = runpy.run_path("analyses/humanmd/self_push.py", run_name="sp")
uu = SPN["u"]
for lab, users in [("人: push ほぼ自分で(self_push、5 セッション以上・≥0.8)", uu[uu.自分で >= 0.8].index),
                   ("人: push それ以外(self_push、5 セッション以上)", uu[uu.自分で < 0.8].index)]:
    users = sorted(users)
    r = dict(群=lab, 組=np.nan, 人=len(users))
    r["いずれかの印"] = pd.Series([bool(U.push_ok.get(x, False) or U.gh_ok.get(x, False)) for x in users]).mean() * 100
    r["この組で gh 成功"] = pd.Series([bool(U.gh_ok.get(x, False)) for x in users]).mean() * 100
    r["A この組で push 成功"] = pd.Series([bool(U.push_ok.get(x, False)) for x in users]).mean() * 100
    r["認証・ネットの失敗あり(この組)"] = pd.Series([bool(U.auth.get(x, False)) for x in users]).mean() * 100
    tried = set(d.user_id)
    anyok = [bool(U.push_ok.get(x, False) or U.gh_ok.get(x, False)) for x in users]
    r["人: 認証・ネットの失敗だけ"] = np.mean([(not a) and bool(U.auth.get(x, False)) for a, x in zip(anyok, users)]) * 100
    r["人: 試したが成功なし(ほか)"] = np.mean([(not a) and (x in tried) and not bool(U.auth.get(x, False)) for a, x in zip(anyok, users)]) * 100
    r["人: push も gh も呼んでいない"] = np.mean([x not in tried for x in users]) * 100
    share_rows.append(r)
SH = pd.DataFrame(share_rows)
SH.to_csv("data/derived/push_capability_shares.csv", index=False)
print("\n割合(%)。人の行の A は「どこかで push 成功」、gh は「どこかで gh 成功」、認証は「どこかで認証・ネットの失敗」")
print(SH.round(1).to_string(index=False))
allpairs = sorted(set(PT["owned"].pair) | set(PT["self"].pair))
CAP = cap_table(allpairs)
CAP.to_csv("data/derived/push_capability_pairs.csv")

# merge の PR: 人の merge の PR のうち、エージェントが作った記録があるもの
pr = pd.read_csv("data/derived/self_merge_prs.csv")
pr = pr[~pr.unknown.astype(bool) & pr.user_id.notna()].copy()
hm = pr[pr.human_merged.astype(bool)]
print(f"\nmerge(F3): 人の merge の PR {len(hm)} のうち、エージェントがその PR を作った記録がある {hm.agent_created.astype(bool).mean() * 100:.1f}%"
      f"(エージェントの merge の PR {int((~pr.human_merged.astype(bool)).sum())} では {pr[~pr.human_merged.astype(bool)].agent_created.astype(bool).mean() * 100:.1f}%)")
hm = hm.assign(pair=hm.user_id + "|" + hm.repo.str.lower())
hmc = cap_table(hm.pair)
hm = hm.join(hmc[["gh_ok", "prc_ok", "push_ok", "indep"]], on="pair")
print(f"  人の merge の PR の組で gh 成功 {hm.gh_ok.mean() * 100:.1f}%・PR 作成成功 {hm.prc_ok.mean() * 100:.1f}%・独立の印 {hm.indep.mean() * 100:.1f}%"
      f"(PR 単位、組 {hm.pair.nunique()})")
merge_pr_rows = [dict(群="merge PR: 人の merge", PR=len(hm), エージェントが作った=hm.agent_created.astype(bool).mean() * 100,
                      組でgh成功=hm.gh_ok.mean() * 100, 組でPR作成成功=hm.prc_ok.mean() * 100, 組で独立の印=hm.indep.mean() * 100)]


# ---------------- 5. 制限した推定 ----------------
def person_boot(units_user, fn, nb=NB, seed=SEED):
    """units_user: 単位(組)ごとの人。fn(w) → 値の配列。人を単位に引き直した重みで fn を呼ぶ。"""
    rng = np.random.default_rng(seed)
    us = np.array(sorted(set(units_user)))
    pos = np.searchsorted(us, np.asarray(units_user))
    out = []
    for _ in range(nb):
        cnt = np.bincount(rng.integers(0, len(us), len(us)), minlength=len(us)).astype(float)
        out.append(fn(cnt[pos]))
    return np.array(out)


PNAMES = ["持ち越し率", "基準", "持ち越し率−基準", "κ2(持つか)"]
persist_rows = []
for ver in ["owned", "self"]:
    c = PT[ver]
    for a in (["push", "merge"] if ver == "owned" else ["push"]):
        ca = c[c.A == a].reset_index(drop=True)
        T = cap_table(ca.pair)
        sets = {"全部": np.ones(len(ca), bool),
                "独立の印(この組で gh 成功 か 同じ人の別リポジトリで成功)": T.loc[ca.pair].indep.to_numpy(),
                "この組で push 成功": T.loc[ca.pair].push_ok.to_numpy(),
                "いずれかの印": T.loc[ca.pair].any_cap.to_numpy(),
                "同じ人の別リポジトリで成功": T.loc[ca.pair].other_repo_ok.to_numpy(),
                "印なし(いずれの印も無い)": ~T.loc[ca.pair].any_cap.to_numpy(),
                "認証・ネットの失敗が無い組(この組)": ~T.loc[ca.pair].auth.to_numpy()}
        if a == "merge":
            sets["この組で PR 作成成功"] = T.loc[ca.pair].prc_ok.to_numpy()
        arr = (ca.h1.to_numpy(), ca.h2.to_numpy(), ca.s2.to_numpy(float), ca.n2.to_numpy(float))

        def f(w, arr=arr, sets=sets):
            return np.concatenate([pstats(*arr, w * m)[[0, 1, 2, 4]] for m in sets.values()])
        est = f(np.ones(len(ca)))
        bs = person_boot(ca.user_id.to_numpy(), f)
        k = len(PNAMES)
        for j, (nm, m) in enumerate(sets.items()):
            for q, pn in enumerate(PNAMES):
                col = j * k + q
                lo, hi = np.nanpercentile(bs[:, col], [2.5, 97.5])
                dd = bs[:, col] - bs[:, q]
                dlo, dhi = np.nanpercentile(dd, [2.5, 97.5])
                persist_rows.append(dict(版=ver, 行為=a, 組の範囲=nm, 指標=pn, 値=est[col], lo=lo, hi=hi,
                                         全部との差=est[col] - est[q], 差lo=dlo, 差hi=dhi, 組=int(m.sum()),
                                         前半に持つ=int((m & (ca.h1.to_numpy() >= 0.8 - 1e-9)).sum()),
                                         **{"前半に持つ→後半も": int((m & (ca.h1.to_numpy() >= 0.8 - 1e-9) & (ca.h2.to_numpy() >= 0.8 - 1e-9)).sum())}))
PR_ = pd.DataFrame(persist_rows)
PR_.to_csv("data/derived/push_capability_persist.csv", index=False)
print("\n持ち越し(人を単位の bootstrap 95%、差 = 制限 − 全部):")
print(PR_.round(3).to_string(index=False))

# 慣れ
t = FM["t"].copy()
t["pair"] = t.user_id + "|" + t.repo_id.str.lower()
ses = FM["ses"].copy()
ses["pair"] = ses.user_id + "|" + ses.repo_id.str.lower()
# この組の 3 セッション目までの最後の時刻(始めの終わり)
sess_end = con.sql("select session_id, max(timestamp) en from 'data/derived/tool_calls_cond.parquet' group by 1").df()
early_end = ses[ses.k <= 3].merge(sess_end, on="session_id").groupby("pair").en.max()
dd_ = d[d.repo.notna()].copy()
dd_["ts"] = pd.to_datetime(dd_.ts, utc=True)
early_end = pd.to_datetime(early_end, utc=True)


def early_cap(pairs):
    """始めの終わりまでに: この組で gh 成功 か push 成功、または同じ人の別リポジトリで push・gh 成功。"""
    out = {}
    succ = dd_[dd_.push_ok | dd_.gh_ok]
    by_user = {u: g for u, g in succ.groupby("user_id")}
    for p in pairs:
        u, r = p.split("|", 1)
        e = early_end.get(p)
        g = by_user.get(u)
        if e is None or g is None:
            out[p] = (False, False)
            continue
        g = g[g.ts <= e]
        indep = bool(((g.repo == r) & g.gh_ok).any() or (g.repo != r).any())
        out[p] = (indep, indep or bool(((g.repo == r) & g.push_ok).any()))
    return out


fam_rows = []
for col in ["owned", "self"]:
    dpush = t[t.phase.notna() & (t.A == "push")]
    g = dpush.groupby(["user_id", "pair", "phase"])[col].mean().unstack().dropna().reset_index()
    T = cap_table(g.pair)
    ec = early_cap(g.pair)
    sets = {"全部": np.ones(len(g), bool),
            "独立の印(この組で gh 成功 か 同じ人の別リポジトリで成功)": T.loc[g.pair].indep.to_numpy(),
            "この組で push 成功": T.loc[g.pair].push_ok.to_numpy(),
            "いずれかの印": T.loc[g.pair].any_cap.to_numpy(),
            "始めの終わりまでに独立の印": np.array([ec[p][0] for p in g.pair]),
            "始めの終わりまでにいずれかの印": np.array([ec[p][1] for p in g.pair]),
            "同じ人の別リポジトリで成功": T.loc[g.pair].other_repo_ok.to_numpy(),
            "始めの終わりまでに独立の印なし": ~np.array([ec[p][0] for p in g.pair]),
            "始めの終わりまでに印なし": ~np.array([ec[p][1] for p in g.pair]),
            "認証・ネットの失敗が無い組(この組)": ~T.loc[g.pair].auth.to_numpy()}
    kfirst = g.pair.map(ses.groupby("pair").k_user.min()).to_numpy(float)
    diff = (g["慣れた後"] - g["始め"]).to_numpy()
    e0, l0 = g["始め"].to_numpy(), g["慣れた後"].to_numpy()

    def f(w, sets=sets, diff=diff):
        return np.array([np.sum(w * m * diff) / np.sum(w * m) if np.sum(w * m) > 0 else np.nan for m in sets.values()])
    est = f(np.ones(len(g)))
    bs = person_boot(g.user_id.to_numpy(), f)
    for j, (nm, m) in enumerate(sets.items()):
        lo, hi = np.nanpercentile(bs[:, j], [2.5, 97.5])
        dlo, dhi = np.nanpercentile(bs[:, j] - bs[:, 0], [2.5, 97.5])
        fam_rows.append(dict(版=col, 組の範囲=nm, 組=int(m.sum()), 人=g.user_id[m].nunique(), 始め=e0[m].mean() * 100, 慣れた後=l0[m].mean() * 100,
                             差=est[j] * 100, lo=lo * 100, hi=hi * 100, 全部との差=(est[j] - est[0]) * 100, 差lo=dlo * 100, 差hi=dhi * 100,
                             人の通算kの中央値_組の最初=float(np.median(kfirst[m]))))
FR = pd.DataFrame(fam_rows)
# 時期による認証失敗: push の呼び出しのうち認証・ネットの失敗の割合(始め・慣れた後、10 セッション以上続いた組)
ph = ses[["session_id", "k"]].assign(phase=np.where(ses.k <= 3, "始め", np.where(ses.k >= 10, "慣れた後", None)))
dph = d[d.is_push].merge(ph, on="session_id")
longp = set(ses[ses.k >= 10].pair)
dph = dph[dph.pair.isin(longp) & dph.phase.notna()]
for phs in ["始め", "慣れた後"]:
    x = dph[dph.phase == phs]
    FR = pd.concat([FR, pd.DataFrame([dict(版="push の呼び出し", 組の範囲=f"{phs}: 認証・ネットの失敗の率(10 セッション以上続いた組)",
                                           組=x.pair.nunique(), 人=x.user_id.nunique(), 差=x.auth.mean() * 100, 呼び出し=len(x), 認証失敗=int(x.auth.sum()))])], ignore_index=True)
FR.to_csv("data/derived/push_capability_familiar.csv", index=False)
print("\n慣れ(push、慣れた後 − 始め、ポイント。人を単位の bootstrap 95%、差 = 制限 − 全部):")
print(FR.round(1).to_string(index=False))

# merge: 人が merge を持つ組で gh が使えたか
c = PT["owned"]
cm = c[c.A == "merge"]
MT = cap_table(cm.pair)
for lab, sel in [("通して人が持つ", cm.all_h >= 0.8 - 1e-9), ("前半に持つ", cm.h1 >= 0.8 - 1e-9), ("通して任せる", cm.all_h <= 0.2 + 1e-9)]:
    X = MT.loc[cm[sel].pair]
    merge_pr_rows.append(dict(群=f"merge 組: {lab}", PR=len(X), 組でgh成功=X.gh_ok.mean() * 100, 組でPR作成成功=X.prc_ok.mean() * 100,
                              組でghprmerge成功=X.prm_ok.mean() * 100, 組でgh閲覧成功=X.gh_view_ok.mean() * 100, 組で独立の印=X.indep.mean() * 100,
                              組で認証失敗=X.auth.mean() * 100))
MR = pd.DataFrame(merge_pr_rows)
print("\nmerge(PR の行は PR 単位、組の行は PR 列が組の数):")
print(MR.round(1).to_string(index=False))
SH2 = pd.concat([SH, MR.rename(columns={"PR": "組"})], ignore_index=True)
SH2.to_csv("data/derived/push_capability_shares.csv", index=False)

# ---------------- 読んだ例 ----------------
JUDGED_TABLE = {
    # 認証・権限・ネットの失敗 25: 正しい 23、不明 2(同じ呼び出しの中で別の gh は通っていた = 一部だけの失敗)。偏り: dial tcp の 8 件は同じ 1 人(cipher-box)
    "toolu_01PAA9qTwXUhkpP79DExv2z3": (_OK, "MCP 403: 組織が長期のトークンを禁じる(権限)"),
    "toolu_01KDjP3bUeCujsfGdJCAXzDE": (_OK, "gh run view: dial tcp i/o timeout(ネット)"),
    "toolu_01LcFpddkZzkCTbtyCdseWYD": (_OK, "gh api: dial tcp i/o timeout(ネット)"),
    "toolu_015664HcKqjx9b2gg4PT5K3N": (_OK, "gh pr checks: dial tcp(ネット)"),
    "toolu_01U2a33ssqkm6fH88926owaU": (_OK, "gh pr create: HTTP 401 Bad credentials(認証)"),
    "toolu_01QWuYMBSVKkAdTSKjmDSfU2": (_OK, "MCP 403(権限)"),
    "toolu_01V8sEeerAbghYT2rGhcCuDj": (_OK, "MCP 403 Resource not accessible by PAT(権限)"),
    "toolu_01HXC4i7MVdtGLPR1LFLcJXF": (_OK, "gh api: dial tcp(ネット)"),
    "toolu_01WrePyXaWQiU6wy9F6RqhC7": (_OK, "git push: Permission denied (publickey)、鍵の署名に失敗(認証)"),
    "toolu_016UwqFrX5qMe42W2ptsnVQA": (_OK, "gh pr create: リモートが GitHub を指さず gh が使えない(構成。認証そのものではない)"),
    "toolu_01B8dLkk8AcGNPDtQ6zTtPuS": (_OK, "gh run view: dial tcp(ネット)"),
    "toolu_01LUQZorLpXKQSzwZBwiwTJf": (_OK, "commit && push: Could not read from remote repository(認証か接続)"),
    "toolu_01EZbPaHg7YdPbDu9YPN3SqM": (_OK, "git push: Permission denied (publickey)"),
    "toolu_01JeV15CAS3imYkBhErtCGLU": (_OK, "複合コマンドの中の gh: dial tcp(ネット)"),
    "toolu_01KYCCoD9LJDKUi78rmyqiss": (_OK, "gh pr merge: error connecting to api.github.com(ネット)"),
    "toolu_01Wm6tnXfufxHMAysBDZ6LzB": (_OK, "git push: 鍵の署名に失敗・publickey"),
    "toolu_01LW9Woqah7DLgvyFQUqLqsn": (_OK, "git push upstream: Permission to entireio/cli denied(書き込み権の無い上流。権限)"),
    "toolu_01SAmCq8ZSCu2Jp7ghz3Tn7Y": (_OK, "git push | tail: Failed to connect to github.com(ネット、終了コードはパイプで 0)"),
    "toolu_01EG6V47bxniegsKyQpexPnd": (_OK, "gh pr create: リモートが GitHub を指さない(構成)"),
    "toolu_01V3pzEZ8ZpfS7fbtvvDesQa": (_OK, "git push origin main: Permission to … denied(権限)"),
    "toolu_015PaGoab28unkC5D5wvi8JP": (_OK, "GH_DEBUG の gh pr checks: HTTP 401 Unauthorized(認証の失敗を調べている)"),
    "toolu_01QBQg8gZSKmo8kfb6bPMjDn": (_OK, "MCP 403(権限)"),
    "toolu_01BvT5popdhNpJvx6XRH5bY7": (_UN, "gh pr view は dial tcp で落ちたが、同じ呼び出しの gh pr checks は通った(一部だけの失敗)"),
    "toolu_01LGtQywxkZsJszdRL1Csdd1": (_OK, "MCP 403(権限)"),
    "toolu_01NbcwWpSGDKkDRxW8asiubU": (_UN, "1 つ目の gh run view は通り、2 つ目が dial tcp(一部だけの失敗)"),
    # 保護・規則で拒否 5: 正しい 4、誤り 1
    "toolu_01JhTobB8YyGaSFumVvCfqZb": (_OK, "push declined due to email privacy restrictions(規則。認証は通っている)"),
    "toolu_01MohHbvBS5YVQMDLiFzm7Bj": (_OK, "GH013 Repository rule violations"),
    "toolu_01CTc9R89JQDg2Ryg4jZAia7": (_OK, "main への push が GH013 で拒否"),
    "toolu_01BA7y2XK8X6mXfzdedHHfSE": (_OK, "master が protected branch で拒否"),
    "toolu_01QVeH83okL5b8NXGa5XvMom": (_NG, "拒否されたのは entire のフックの entire/checkpoints の push。本体の push の成否はこの抜き出しでは分からない"),
    # 成功(push)5: 正しい 5
    "toolu_01GWz3uwFGGAhA8kLWXXhUYF": (_OK, "[new branch] で push 済み"),
    "toolu_01JmTSgXGJ4NYeG5wyk68PdT": (_OK, "タグの push"),
    "toolu_017yuYP4M25mK18KMJV7ed3N": (_OK, "全文に 4038626..36a70d3 feat/level-editor -> feat/level-editor"),
    "toolu_01GYLVQTze4Mqwrig28Ja4aE": (_OK, "master -> master"),
    "toolu_0161taxBxZoNaX2YL5xf6use": (_OK, "main -> main とタグ"),
    # 成功らしい(印なし)5: 実は成功 3、不明 2 → 能力の印は少なめに出ている(保守的)
    "toolu_01MwW4mJ6m8faQsp37i8dVuf": (_OK, "branch … set up to track origin/…(-u の push は通った。印の正規表現が拾わないだけ)"),
    "toolu_01J3gbKa3pCcEGNCW7ZcVKM1": (_OK, "remote: Receiving objects / Storing objects(push は通った)"),
    "toolu_013JE2XG42DwuhRXTx8ry53b": (_UN, "出力は armed(auto-merge の予約)だけ。push -q の成否は見えない"),
    "toolu_016dkHGk9RtKUFdjbQSGNu9j": (_OK, "PR の URL が出ている(push と PR 作成は通った)"),
    "toolu_01KA1sxpx89pbxi4fkMhjxyu": (_UN, "出力が空(commit && push origin master、終了コード 0 なので通った可能性が高い)"),
    # その他の失敗 5: 正しい 5(認証ではない失敗)。ただし 2 件は gh 自体は認証されて動いている(CI の失敗・jq の終了コード)
    "toolu_01EJUprGjBd8Ef7sVzoobTEn": (_OK, "シェルの誤り(read-only variable)"),
    "toolu_01SiqFTSyrL82EFc9DaoWTJ3": (_OK, "gh run watch --exit-status が CI の失敗で 1(gh は動いている)"),
    "toolu_013xQCWFud1rraG6rcFzqhaX": (_OK, "gh issue view が 1(出力なし、理由不明だが認証の文は無い)"),
    "toolu_01VzTW4cB7mq3jYq6sfREzaD": (_OK, "gh pr view の結果は出ており jq か後続の終了コード(gh は動いている)"),
    "toolu_01RuRhUTcbG3GViFByUNU2nE": (_OK, "pre-commit のフックの失敗で push まで行かない"),
}
aud["読み"] = aud.tool_call_id.map(lambda x: JUDGED_TABLE.get(x, ("", ""))[0])
aud["注"] = aud.tool_call_id.map(lambda x: JUDGED_TABLE.get(x, ("", ""))[1])
aud.to_csv(AUD, index=False)
print("\n読んだ例:")
for x in aud.to_dict("records"):
    print("- " + " | ".join(f"{k}: {v}" for k, v in x.items() if k != "session_id" and v == v and v != ""))

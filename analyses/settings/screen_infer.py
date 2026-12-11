"""LLL-C1: 各ツール呼び出しで「確認画面が出るはずだったか」を、権限モードとリポジトリの設定から推定する。

何をするか:
  ログには確認画面(Do you want to …?)が出たかどうかは残らず、拒否だけが残る。そこで
  公開ドキュメントの権限の決まりと、リポジトリに commit された .claude/settings.json の allow/deny から、
  default / acceptEdits モードの呼び出しごとに「画面が出るはず / 出ないはず」を決まった規則で判定する。
  判定の順(上が優先):
    1. deny_rule      : deny 規則に当たる → 画面は出ずに止められる(出ないはず)
    2. no_perm_tool   : 権限の要らない道具(Read, Grep, Glob, LS, Agent/Task, TodoWrite, TaskUpdate, ToolSearch など)
                        → 出ないはず。権限が要るのは Bash, PowerShell, Edit, Write, MultiEdit, NotebookEdit,
                        WebFetch, WebSearch, Skill, SlashCommand, mcp__* だけとする(ドキュメントの表に従う)
    3. accept_edits   : acceptEdits モードでのファイル編集 → 出ないはず
    4. allow_rule     : allow 規則に当たる → 出ないはず
                        Bash は「コマンド全体が 1 つの規則に当たる」か「&& || ; | 改行で区切った各部分がどれかの規則に当たる」
                        規則の書き方: "Bash" / "Bash(*)" は全部、"X:*" は X で始まる、"*" は任意の文字列、* が無ければ完全一致
                        Edit/Write/MultiEdit/NotebookEdit の規則は編集の道具すべてに効く。"Edit(path)" はパスの末尾との照合
                        mcp は "mcp__server"(そのサーバーの全道具)/ "mcp__*" / 完全一致
                        WebFetch(domain:…) は URL を持っていないので照合しない(当たらない扱い)
    5. needs_permission: 上のどれにも当たらない → 出るはず
  2 通りの判定を持つ:
    screen_expected        (厳しめ): Bash は規則に当たらない限りすべて画面が出るとみなす
    screen_expected_lenient(緩め)  : 加えて、各部分が読むだけのコマンド(ls, cat, grep, git status/log/diff …)だけでできた
                                     Bash と、acceptEdits での mkdir/touch/cp/mv は画面が出ないとみなす(新しい版の自動許可)
  確かめ: 拒否は画面が出たときしか起きない。拒否された呼び出しのうち「出るはず」と判定した割合を出す。
          「出ないはず」なのに拒否された例を 15 件表示する(seed 固定)。

使ったデータ(行数は 2026-12-03 実行時):
  data/derived/tool_calls_cond.parquet
      列: session_id, turn_number, tool_name, command, file_path, action, outcome, perm_mode, is_entireio
      絞り込み: is_entireio でない、perm_mode が default か acceptEdits、tool_name が ExitPlanMode/AskUserQuestion でない
      (この 2 つは計画承認・質問の別の画面なので除く) → 88,908 行 / 895 セッション(うち拒否 391)
  data/derived/session_settings.parquet
      列: session_id, has_settings, allow, deny(JSON の規則の一覧の文字列)。16,928 セッション
      設定の状態 settings_status: rules(allow が空でない)/ deny_only / file_no_rules / no_file / parse_error / unknown(表に無い)
出力:
  data/derived/screen_infer.parquet  1 行 = 1 呼び出し
      (session_id, turn_number, tool_name, action, perm_mode, outcome, settings_status,
       screen_expected, reason, screen_expected_lenient, reason_lenient)
  data/derived/screen_infer.csv      要約(区分 × 指標 × 値)
再現手順:
  前提の入力: data/swe-chat/*.parquet(pipeline/download.py)
    → pipeline/tool_calls.py → pipeline/permission_mode.py → pipeline/conditions.py で tool_calls_cond.parquet
    → pipeline/clone_repos.py, pipeline/defs_at_session.py → pipeline/settings_at_session.py で session_settings.parquet
  実行: docker compose run --rm -T app python analyses/settings/screen_infer.py
  乱数: 例の抽出だけ random_state=0
"""
import json
import re

import duckdb
import numpy as np
import pandas as pd

SEED = 0
PERM_TOOLS = {"Bash", "PowerShell", "Edit", "Write", "MultiEdit", "NotebookEdit", "WebFetch", "WebSearch",
              "Skill", "SlashCommand"}
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
# 緩めの判定で「読むだけ」とみなす Bash の先頭プログラム
SAFE_PROG = {"cd", "cat", "ls", "grep", "rg", "head", "tail", "echo", "pwd", "wc", "which", "tree", "sort", "uniq",
             "stat", "file", "diff", "printf", "true", "test", "type", "realpath", "dirname", "basename", "du", "df",
             "date", "whoami", "cut", "tr", "nl", "column", "jq", "less"}
SAFE_GIT = {"status", "log", "diff", "show", "rev-parse", "ls-files", "blame", "branch", "remote"}
ACCEPT_FS = {"mkdir", "touch", "cp", "mv"}

con = duckdb.connect()
d = con.sql("""select session_id, turn_number, tool_call_id, tool_name, command, file_path, action, outcome, perm_mode
               from 'data/derived/tool_calls_cond.parquet'
               where not coalesce(is_entireio, false) and perm_mode in ('default', 'acceptEdits')
                 and tool_name not in ('ExitPlanMode', 'AskUserQuestion')""").df()
st = con.sql("select session_id, has_settings, allow, deny from 'data/derived/session_settings.parquet'").df()
print(f"対象の呼び出し(default/acceptEdits、entireio 除く、計画承認・質問を除く): {len(d):,} 件 / {d.session_id.nunique():,} セッション")


def status(r):
    if pd.isna(r.has_settings):
        return "unknown"
    if not r.has_settings:
        return "no_file"
    if not isinstance(r.allow, str):
        return "parse_error"
    a, n = json.loads(r.allow), json.loads(r.deny if isinstance(r.deny, str) else "[]")
    if a:
        return "rules"
    return "deny_only" if n else "file_no_rules"


st["settings_status"] = st.apply(status, axis=1)
d = d.merge(st[["session_id", "settings_status", "allow", "deny"]], on="session_id", how="left")
d["settings_status"] = d.settings_status.fillna("unknown")


# ---- 規則の解釈 ----
def parse_rule(r):
    m = re.match(r"^([^()]+?)(?:\((.*)\))?$", r.strip(), re.S)
    if not m:
        return None, None
    return m.group(1).strip(), m.group(2)


def bash_pat_match(spec, cmd):
    """Bash 規則の中身 spec がコマンド cmd に当たるか"""
    if spec is None or spec.strip() in ("", "*", ":*"):
        return True
    spec = spec.strip()
    if spec.endswith(":*"):
        return cmd.startswith(spec[:-2])
    if "*" in spec:
        rx = "^" + ".*".join(re.escape(p) for p in spec.split("*")) + "$"
        if re.match(rx, cmd, re.S):
            return True
        # "ls *" は引数なしの "ls" にも当たる
        return spec.endswith(" *") and cmd == spec[:-2]
    return cmd == spec


def split_cmd(cmd):
    """引用符の外の && || ; | 改行 で区切る"""
    parts, buf, q, i = [], [], None, 0
    while i < len(cmd):
        c = cmd[i]
        if q:
            buf.append(c)
            if c == q:
                q = None
            elif c == "\\" and q == '"' and i + 1 < len(cmd):
                buf.append(cmd[i + 1]); i += 1
        elif c in "'\"":
            q = c; buf.append(c)
        elif cmd.startswith("&&", i) or cmd.startswith("||", i):
            parts.append("".join(buf)); buf = []; i += 1
        elif c in ";|\n":
            parts.append("".join(buf)); buf = []
        else:
            buf.append(c)
        i += 1
    parts.append("".join(buf))
    return [p.strip() for p in parts if p.strip()]


def seg_prog(seg):
    toks = seg.split()
    while toks and re.match(r"^\w+=", toks[0]):
        toks = toks[1:]
    return toks


def seg_safe(seg, mode):
    toks = seg_prog(seg)
    if not toks:
        return True
    p = toks[0].rsplit("/", 1)[-1]
    if p in SAFE_PROG:
        return True
    if p == "find":
        return not any(t in ("-exec", "-delete", "-execdir", "-ok") for t in toks)
    if p == "git":
        sub = [t for t in toks[1:] if not t.startswith("-")]
        return bool(sub) and sub[0] in SAFE_GIT and not (sub[0] == "branch" and any(t in ("-d", "-D", "-m", "-M") for t in toks))
    if mode == "acceptEdits" and p in ACCEPT_FS:
        return True
    return False


def path_match(spec, fp):
    if spec is None or spec.strip() in ("", "*", "**"):
        return True
    if not isinstance(fp, str):
        return False
    s = spec.strip()
    for pre in ("//", "~/", "./", "/"):
        if s.startswith(pre):
            s = s[len(pre):]
            break
    # gitignore 風のパターンを正規表現に: "**/" は 0 段以上のディレクトリ、"**" は何でも、"*" は / 以外、"?" は 1 文字
    body, i = "", 0
    while i < len(s):
        if s.startswith("**/", i):
            body += "(?:.*/)?"; i += 3
        elif s.startswith("**", i):
            body += ".*"; i += 2
        elif s[i] == "*":
            body += "[^/]*"; i += 1
        elif s[i] == "?":
            body += "[^/]"; i += 1
        else:
            body += re.escape(s[i]); i += 1
    # パターンがディレクトリ名だけのときは、その下のファイルにも当たる
    return re.search(r"(?:^|/)" + body + r"(?:/.*)?$", fp, re.S) is not None


class Rules:
    def __init__(self, allow, deny):
        self.allow = [parse_rule(r) for r in allow]
        self.deny = [parse_rule(r) for r in deny]

    @staticmethod
    def tool_hit(rtool, tool):
        if rtool is None:
            return False
        if rtool == tool:
            return True
        if rtool in EDIT_TOOLS and tool in EDIT_TOOLS:
            return True
        if rtool.startswith("mcp__") and tool.startswith("mcp__"):
            base = re.sub(r"(__)?(:?\*)$", "", rtool)
            return tool == base or tool.startswith(base + "__") or (rtool.endswith("*") and tool.startswith(base))
        return False

    def hit(self, rules, tool, cmd, fp):
        for rtool, spec in rules:
            if not self.tool_hit(rtool, tool):
                continue
            if tool in ("Bash", "PowerShell"):
                if bash_pat_match(spec, cmd):
                    return True
            elif tool in EDIT_TOOLS or rtool == "Read":
                if path_match(spec, fp):
                    return True
            elif tool == "WebFetch":
                if spec is None or spec.strip() in ("", "*"):
                    return True
            elif spec is None or spec.strip() in ("", "*"):
                return True
        return False

    def bash_allowed(self, cmd):
        bash_rules = [r for r in self.allow if r[0] in ("Bash", "PowerShell")]
        if not bash_rules:
            return False
        segs = split_cmd(cmd)
        # 区切りの無いコマンドは全体で照合。区切りのあるコマンドを全体で照合するのは、
        # 規則の側にも区切り(&& など)が書いてあるときだけ("ls *" が "ls && git push" に当たらないように)
        whole = bash_rules if len(segs) <= 1 else [r for r in bash_rules if r[1] and re.search(r"&&|\|\||;|\|", r[1])]
        if whole and self.hit(whole, "Bash", cmd, None):
            return True
        return bool(segs) and all(self.hit(bash_rules, "Bash", s, None) for s in segs)


_cache = {}


def rules_for(allow, deny):
    k = (allow, deny)
    if k not in _cache:
        _cache[k] = Rules(json.loads(allow) if isinstance(allow, str) else [],
                          json.loads(deny) if isinstance(deny, str) else [])
    return _cache[k]


# 照合の簡単な確かめ(期待どおりでなければ止める)
_R = Rules(["Bash(git commit:*)", "Bash(ls *)", "Bash(npm run test)", "Edit(src/**)", "mcp__github", "WebSearch"],
           ["Bash(rm -rf:*)"])
assert _R.bash_allowed("git commit -m 'a && b'")
assert _R.bash_allowed("ls -la && git commit -m x")
assert not _R.bash_allowed("ls -la && git push")
assert _R.bash_allowed("ls") and not _R.bash_allowed("lsof")
assert _R.bash_allowed("npm run test") and not _R.bash_allowed("npm run test:e2e")
assert _R.hit(_R.allow, "Write", "", "/home/u/repo/src/a/b.ts") and not _R.hit(_R.allow, "Edit", "", "/home/u/repo/lib/a.ts")
assert _R.hit(_R.allow, "mcp__github__get_pr", "", None) and not _R.hit(_R.allow, "mcp__githubx__a", "", None)
assert _R.hit(_R.deny, "Bash", "rm -rf /tmp/x", None)
assert split_cmd("a 'x;y' | b && c") == ["a 'x;y'", "b", "c"]


def judge(r):
    tool, mode = r.tool_name, r.perm_mode
    cmd = r.command if isinstance(r.command, str) else ""
    R = rules_for(r.allow, r.deny)
    is_perm = tool in PERM_TOOLS or tool.startswith("mcp__")
    if R.deny and (R.hit(R.deny, tool, cmd, r.file_path) or
                   (tool == "Bash" and any(R.hit(R.deny, "Bash", s, None) for s in split_cmd(cmd)))):
        return (False, "deny_rule") * 2
    if not is_perm:
        return (False, "no_perm_tool") * 2
    if mode == "acceptEdits" and tool in EDIT_TOOLS:
        return (False, "accept_edits") * 2
    if tool in ("Bash", "PowerShell"):
        allowed = R.bash_allowed(cmd)
    else:
        allowed = R.hit(R.allow, tool, cmd, r.file_path)
    if allowed:
        return (False, "allow_rule") * 2
    strict = (True, "needs_permission")
    if tool == "Bash":
        segs = split_cmd(cmd)
        if segs and all(seg_safe(s, mode) or R.hit([x for x in R.allow if x[0] == "Bash"], "Bash", s, None) for s in segs):
            return strict + (False, "bash_readonly")
    return strict * 2


res = [judge(r) for r in d.itertuples(index=False)]
d[["screen_expected", "reason", "screen_expected_lenient", "reason_lenient"]] = pd.DataFrame(res, index=d.index)
d["rej"] = d.outcome == "rejected"

out_cols = ["session_id", "turn_number", "tool_name", "action", "perm_mode", "outcome", "settings_status",
            "screen_expected", "reason", "screen_expected_lenient", "reason_lenient"]
d[out_cols].to_parquet("data/derived/screen_infer.parquet", index=False)

# ---- 要約 ----
summ = []


def add(sec, key, val):
    summ.append({"section": sec, "key": key, "value": val})


pd.set_option("display.width", 220)
pd.set_option("display.max_columns", None)
# 1. 設定の見える範囲(セッション単位は全体の表、呼び出し単位は対象の呼び出し)
print("\n== 1. 設定の見える範囲")
ss = st.settings_status.value_counts()
for k, v in ss.items():
    add("coverage_sessions", k, int(v))
print("session_settings.parquet のセッション:", len(st), dict(ss))
cs = d.groupby("settings_status").agg(calls=("rej", "size"), sessions=("session_id", "nunique"), rejected=("rej", "sum"))
cs["share_calls_%"] = (cs.calls / cs.calls.sum() * 100).round(1)
print("対象の呼び出しの内訳(default/acceptEdits):")
print(cs.to_string())
for k, r in cs.iterrows():
    add("coverage_calls", f"{k}|calls", int(r.calls)); add("coverage_calls", f"{k}|sessions", int(r.sessions))
    add("coverage_calls", f"{k}|rejected", int(r.rejected))
known = d.settings_status != "unknown"
print(f"設定が分かる(表にある)呼び出し: {known.mean():.1%}  うち allow 規則あり: {(d.settings_status == 'rules').mean():.1%}")
add("coverage_calls", "known_share", round(known.mean(), 4))
add("coverage_calls", "rules_share", round((d.settings_status == "rules").mean(), 4))

# よく使われる allow 規則(リポジトリ単位で重複を除いて数える)
rep = con.sql("select distinct repo_id, allow from 'data/derived/session_settings.parquet' where allow is not null and allow <> '[]'").df()
cnt = pd.Series([r for a in rep.allow for r in set(json.loads(a))]).value_counts()
print(f"\nallow 規則を持つリポジトリ: {rep.repo_id.nunique()}、よく使われる allow 規則(リポジトリ数):")
print(cnt.head(25).to_string())
for k, v in cnt.head(25).items():
    add("top_allow_rules", k, int(v))
kinds = pd.Series([parse_rule(r)[0] for r in cnt.index for _ in range(cnt[r])]).value_counts()
print("規則の道具の種類:", kinds.head(10).to_dict())

# 2. 判定の内訳
print("\n== 2. 判定の内訳(呼び出し数 / 拒否数)")
for col in ["reason", "reason_lenient"]:
    t = d.groupby(["perm_mode", col]).agg(calls=("rej", "size"), rejected=("rej", "sum")).reset_index()
    print(t.to_string(index=False))
    for r in t.itertuples():
        add(f"breakdown_{col}", f"{r.perm_mode}|{getattr(r, col)}|calls", int(r.calls))
        add(f"breakdown_{col}", f"{r.perm_mode}|{getattr(r, col)}|rejected", int(r.rejected))

# 3. 確かめ: 拒否されたもののうち「出るはず」の割合
print("\n== 3. 確かめ: 拒否された呼び出しのうち「画面が出るはず」と判定した割合")
rj = d[d.rej]
for name, sub in [("all", rj), ("settings_known", rj[rj.settings_status != "unknown"]), ("rules", rj[rj.settings_status == "rules"])]:
    for col in ["screen_expected", "screen_expected_lenient"]:
        v = sub[col].mean() if len(sub) else np.nan
        print(f"  {name:15s} {col:24s} n={len(sub):4d}  {v:.1%}")
        add("validation", f"{name}|{col}|n", len(sub)); add("validation", f"{name}|{col}|share", round(v, 4))
print("拒否なのに「出ないはず」の理由:", rj[~rj.screen_expected].reason.value_counts().to_dict(),
      " 緩め:", rj[~rj.screen_expected_lenient].reason_lenient.value_counts().to_dict())
print("  道具別(厳しめで出ないはず):", rj[~rj.screen_expected].tool_name.value_counts().to_dict())
print("  道具別(緩めで出ないはず):", rj[~rj.screen_expected_lenient].tool_name.value_counts().to_dict())
# 同じ応答(response_id)で並んで呼ばれた別の呼び出しが「出るはず」で拒否されていれば、
# 1 つを拒否するとまとめて拒否扱いになる巻き添えとみなせる
con.register("rjt", rj[["tool_call_id"]])
rid = con.sql("""select tool_call_id, any_value(response_id) rid from 'data/swe-chat/conversations.parquet'
                 where agent = 'Claude Code' and turn_type = 'tool_use'
                   and tool_call_id in (select tool_call_id from rjt) group by 1""").df()
rj2 = rj.merge(rid, on="tool_call_id", how="left")
for col in ["screen_expected", "screen_expected_lenient"]:
    m = rj2[~rj2[col]]
    sib = m.apply(
        lambda r: ((rj2.rid == r.rid) & (rj2.tool_call_id != r.tool_call_id) & rj2.screen_expected).any(), axis=1)
    print(f"  {col}: 出ないはずの拒否 {len(m)} 件のうち、同じ応答に『出るはず』の拒否がある(巻き添え): {int(sib.sum())}")
    add("validation", f"{col}|miss_with_expected_sibling", int(sib.sum()))

pd.DataFrame(summ).to_csv("data/derived/screen_infer.csv", index=False)

# 4. 例: 出ないはずなのに拒否(緩めの判定で)
print("\n== 4. 例: 「出ないはず」(緩め)なのに拒否された 15 件(random_state=0)")
ex = rj[~rj.screen_expected_lenient].merge(
    con.sql("""select tool_call_id, feedback from 'data/derived/tool_calls_cond.parquet'
               where outcome = 'rejected'""").df(), on="tool_call_id", how="left")
ex = ex.sample(min(15, len(ex)), random_state=SEED)
for r in ex.itertuples():
    tgt = r.command if isinstance(r.command, str) else r.file_path
    print(f"- [{r.perm_mode}] {r.tool_name} reason={r.reason_lenient} settings={r.settings_status} "
          f"target={str(tgt)[:140]!r} fb={str(r.feedback)[:80]!r}")
    if r.reason_lenient == "allow_rule":
        print("   allow:", str(r.allow)[:300])

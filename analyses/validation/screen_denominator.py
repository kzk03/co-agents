"""査読 2 回目の指摘(中): 「確認画面は出ればほぼ通る(重い行為で拒否 1.2%)」の分母を、画面が出たことが確からしい場面に絞って拒否率を出し直す。

何をしたか:
  基準 = analyses/ask/prompt_estimate.py と同じ 5,044 件: tool_calls_cond の重い 8 行為(git_commit, git_push, gh_pr_create, gh_pr_merge,
    deploy, publish, delete, pkg_install)、is_entireio でない、perm_mode が default・acceptEdits、リポジトリの .claude/settings.json の
    allow の Bash 規則(prompt_estimate.py と同じ fnmatch の照合)に当たらない呼び出し。止め = outcome が rejected・interrupted(61 件)。
    あわせて rejected だけの率も出す(画面での拒否そのもの)。
  分母を絞る版(どれも基準の部分集合。画面が出たことが確からしい度合いを上げる):
    a  権限モードの記録: 基準はもともと permission_mode の記録(2026-04 以降)がある呼び出しだけ(= 基準と同じ)。
       a_default : default モードだけ(acceptEdits を除く)
       a_fresh   : 直前の permission_mode 行が、その呼び出しを生んだ人の発話(prompt_t)より後にある(同じ人の番の中でモードが記録された)
    b  その人の環境でその行為に画面が出ることが確か(同じ行為の rejected がある):
       b_after   : 同じセッションで同じ行為が一度 rejected された後の呼び出し(最初の rejected 自身は除く。並べ順 = timestamp, turn_number, tool_call_id)
       b_later   : 同じ人が同じ行為を以前の別のセッションで rejected したことがあり、そのセッションより後に始まったセッションの呼び出し
       b_session : 同じセッションで同じ行為が一度でも rejected されたセッションの全呼び出し(rejected 自身を含むので上に偏る。参考)
    c  リポジトリの設定が見えていて allow に入っていないことが分かっている:
       c_known   : session_settings に行がある(設定の状態が分かる)セッション
       c_rules   : そのうち allow が空でない(規則を書いているのに、その命令は入っていない)セッション
       c_nofile  : そのうち .claude/settings.json が無いセッション
    d  フックで自動で通ったと分かる呼び出しを除く: attachment の hook_permission_decision(decision = allow)、または PreToolUse の
       hook_success の stdout に permissionDecision "allow" / decision "approve" がある toolUseID を除く。
    組み合わせ: a_fresh+c_known+d、b_after+c_known。
  率は % と Wilson の 95% 区間、人を単位にした bootstrap(2000 回、seed 0、人の一覧は名前順に並べてから引く)の区間も出す。
  行為別(commit・push)にも同じ表を出す。
使ったデータ: data/derived/tool_calls_cond.parquet(session_id, user_id, turn_number, timestamp, tool_call_id, command, action, outcome,
  is_entireio, perm_mode, prompt_t)、data/derived/session_settings.parquet(has_settings, allow)、
  data/swe-chat/conversations.parquet(turn_type = permission_mode の turn_number、turn_type = attachment の content のフックの判定)。
出力: data/derived/screen_denominator.csv(版 × 行為: n, 止め k, rate, Wilson 区間, bootstrap 区間, rejected だけの k と率, 人数, セッション数)
再現: 前提は prompt_estimate.py と同じ(pipeline/tool_calls.py → permission_mode.py → conditions.py、settings_at_session.py)。リポジトリ直下で
  docker compose run --rm -T app python analyses/validation/screen_denominator.py
結果(2026-12-04、重い 8 行為、止めの率 % [Wilson 95%]。基準の止め 61 件はすべて rejected で interrupted は 0):
  基準 5,044 件 1.21 [0.94, 1.55](人を単位の bootstrap [0.60, 2.08])。基準はもともと権限モードの記録がある 2026-04-02〜09-03 の呼び出しだけ。
  a_default 1,439 件 1.18、a_fresh 2,921 件 1.34、c_known 4,782 件 1.25、c_nofile 1,612 件 1.67、c_rules 118 件 0.85(1 件)、
  d(フックの自動許可 205 件を除く)4,839 件 1.26、a_fresh+c_known+d 2,713 件 1.44 [1.05, 1.96]。
  b_later(同じ人が同じ行為を前のセッションで拒否した後)1,345 件 1.56 [1.02, 2.38]。
  b_after(同じセッションで同じ行為が拒否された後)335 件 4.18 [2.51, 6.89](拒否の後は止めが繰り返されやすい(主張 8)ので上に偏る)。
  b_session(拒否のあるセッション全体、拒否自身を含む)537 件 11.4(参考。条件づけで上に偏る)。
  commit は 1.29(基準)〜 2.27(b_later)、push は 0.68(a_default)〜 2.10(a_fresh+c_known+d)、b_after の push は 11.9(84 件)。
  → 画面が出たことが確からしい分母では、拒否率は 1.2〜1.6%(拒否の直後に限ると 4.2%)。「出れば 95% 以上は通る」は変わらない。
"""
import fnmatch
import json

import duckdb
import numpy as np
import pandas as pd

HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "deploy", "publish", "delete", "pkg_install")
NB = 2000
con = duckdb.connect()
c = con.sql(f"""select session_id, user_id, turn_number, timestamp, tool_call_id, action, outcome, perm_mode, command, prompt_t
                from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio and action in {HEAVY} and perm_mode in ('default', 'acceptEdits')""").df()
s = pd.read_parquet("data/derived/session_settings.parquet")
allow, status = {}, {}
for r in s.itertuples():
    try:
        allow[r.session_id] = [a for a in json.loads(r.allow or "[]") if isinstance(a, str)]
        ok = True
    except Exception:
        allow[r.session_id] = []
        ok = False
    if pd.isna(r.has_settings):
        status[r.session_id] = "unknown"
    elif not r.has_settings:
        status[r.session_id] = "no_file"
    elif not ok or not isinstance(r.allow, str):
        status[r.session_id] = "parse_error"
    else:
        status[r.session_id] = "rules" if allow[r.session_id] else "file_no_rules"


def allowed(sid, cmd):  # prompt_estimate.py と同じ
    for rule in allow.get(sid, []):
        if not rule.startswith("Bash"):
            continue
        if rule in ("Bash", "Bash(*)"):
            return True
        inner = rule[5:-1] if rule.startswith("Bash(") and rule.endswith(")") else ""
        pat = inner.replace(":*", "*")
        if pat and fnmatch.fnmatch(str(cmd or "").strip(), pat):
            return True
    return False


c["allowed"] = [allowed(sid, cmd) for sid, cmd in zip(c.session_id, c.command)]
c = c[~c.allowed].copy()
c["veto"] = c.outcome.isin(["rejected", "interrupted"])
c["rej"] = c.outcome == "rejected"
c["status"] = c.session_id.map(status).fillna("unknown")
print(f"基準: {len(c):,} 件、止め {int(c.veto.sum())}({100 * c.veto.mean():.2f}%)、rejected {int(c.rej.sum())}。"
      f"呼び出しの時期 {c.timestamp.min():%Y-%m-%d} 〜 {c.timestamp.max():%Y-%m-%d}")

# ---- a: モードの記録の新しさ ----
pm = con.sql("""select session_id, turn_number t from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'permission_mode'""").df().sort_values(["session_id", "t"])
c = c.sort_values(["turn_number"], kind="stable")
pm = pm.sort_values("t", kind="stable")
c["tt"] = c.turn_number - 1  # c.turn_number > pm.t(permission_mode.py と同じ厳しい不等号)
x = pd.merge_asof(c.sort_values("tt"), pm.rename(columns={"t": "pm_t"}).assign(pm_t2=lambda d: d.pm_t).sort_values("pm_t"),
                  left_on="tt", right_on="pm_t", by="session_id", direction="backward")
c = x.drop(columns=["tt", "pm_t"]).rename(columns={"pm_t2": "pm_t"})
c["fresh"] = c.pm_t.notna() & c.prompt_t.notna() & (c.pm_t > c.prompt_t)

# ---- b: 同じ行為の rejected の後 ----
c = c.sort_values(["session_id", "timestamp", "turn_number", "tool_call_id"], kind="stable").reset_index(drop=True)
c["cum_rej"] = c.groupby(["session_id", "action"]).rej.cumsum()
c["b_after"] = (c.cum_rej - c.rej.astype(int)) >= 1  # この呼び出しより前に同じセッション・同じ行為の rejected がある
c["b_session"] = c.groupby(["session_id", "action"]).rej.transform("any")
# 同じ人が同じ行為を以前の別のセッションで rejected した → その後に始まったセッション
# rejected は基準の外(allow に当たる・auto モードなど)も含めて全部の呼び出しから探す
allrej = con.sql(f"""select user_id, action, session_id, min(timestamp) ts from 'data/derived/tool_calls_cond.parquet'
                     where not is_entireio and action in {HEAVY} and outcome = 'rejected' and user_id is not null group by 1, 2, 3""").df()
sst = con.sql("""select session_id, min(timestamp) st from 'data/derived/tool_calls_cond.parquet' where not is_entireio group by 1""").df()
allrej = allrej.merge(sst, on="session_id")
first_rej_end = allrej.sort_values(["user_id", "action", "st", "session_id"]).groupby(["user_id", "action"]).first().reset_index()
c = c.merge(sst, on="session_id", how="left")
c = c.merge(first_rej_end[["user_id", "action", "st", "session_id"]].rename(columns={"st": "rej_st", "session_id": "rej_sid"}),
            on=["user_id", "action"], how="left")
c["b_later"] = c.rej_st.notna() & (c.st > c.rej_st) & (c.session_id != c.rej_sid)

# ---- d: フックで自動で通った呼び出し ----
hk = con.sql("""select json_extract_string(content, '$.attachment.toolUseID') tid,
                       json_extract_string(content, '$.attachment.type') atype,
                       json_extract_string(content, '$.attachment.hookEvent') ev,
                       json_extract_string(content, '$.attachment.decision') dec,
                       json_extract_string(content, '$.attachment.stdout') so
                from 'data/swe-chat/conversations.parquet'
                where turn_type = 'attachment' and (content like '%hook_permission_decision%' or
                      (content like '%PreToolUse%' and (content like '%permissionDecision%' or content like '%decision%')))""").df()
auto = hk[((hk.atype == "hook_permission_decision") & (hk.dec == "allow")) |
          ((hk.ev == "PreToolUse") & hk.so.fillna("").str.contains(r'"permissionDecision\\?"\s*:\s*\\?"allow|"decision\\?"\s*:\s*\\?"approve', regex=True))]
auto_ids = set(auto.tid.dropna())
c["hook_auto"] = c.tool_call_id.isin(auto_ids)
print(f"フックで自動で通った呼び出し(全体の toolUseID {len(auto_ids):,} 件)のうち基準に入るもの: {int(c.hook_auto.sum())}")

V = {
    "基準(5,044 件 = a: モードの記録あり)": np.ones(len(c), bool),
    "a_default(default モードだけ)": (c.perm_mode == "default").to_numpy(),
    "a_fresh(同じ人の番の中でモードの記録あり)": c.fresh.to_numpy(),
    "b_after(同じセッションで同じ行為が拒否された後)": c.b_after.to_numpy(),
    "b_later(同じ人が同じ行為を前のセッションで拒否した後)": c.b_later.to_numpy(),
    "b_session(同じ行為の拒否があるセッション全体・参考)": c.b_session.to_numpy(),
    "c_known(リポジトリの設定が見えている)": (c.status != "unknown").to_numpy(),
    "c_rules(allow を書いているのに入っていない)": (c.status == "rules").to_numpy(),
    "c_nofile(設定ファイルなし)": (c.status == "no_file").to_numpy(),
    "d(フックの自動許可を除く)": (~c.hook_auto).to_numpy(),
    "a_fresh+c_known+d": (c.fresh & (c.status != "unknown") & ~c.hook_auto).to_numpy(),
    "b_after+c_known": (c.b_after & (c.status != "unknown")).to_numpy(),
    "b_later+c_known": (c.b_later & (c.status != "unknown")).to_numpy(),
}


def wilson(k, n, z=1.96):
    if n == 0:
        return np.nan, np.nan
    p = k / n
    m = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return 100 * (m - h), 100 * (m + h)


def boot(d, col):
    g = d.groupby("user_id")[col].agg(["sum", "size"]).sort_index()
    k, n = g["sum"].to_numpy(float), g["size"].to_numpy(float)
    rng = np.random.default_rng(0)
    r = []
    for _ in range(NB):
        w = np.bincount(rng.integers(0, len(g), len(g)), minlength=len(g))
        r.append(100 * (w @ k) / (w @ n))
    return np.percentile(r, 2.5), np.percentile(r, 97.5)


rows = []
for act in ["重い 8 行為", "git_commit", "git_push"]:
    base = c if act == "重い 8 行為" else c[c.action == act]
    for name, m in V.items():
        d = c[m]
        d = d if act == "重い 8 行為" else d[d.action == act]
        n, k, kr = len(d), int(d.veto.sum()), int(d.rej.sum())
        lo, hi = wilson(k, n)
        blo, bhi = boot(d, "veto") if n else (np.nan, np.nan)
        rows.append(dict(version=name, act=act, n=n, share_of_base=n / len(base), veto=k, rate=100 * k / n if n else np.nan,
                         lo=lo, hi=hi, boot_lo=blo, boot_hi=bhi, rejected=kr, rate_rej=100 * kr / n if n else np.nan,
                         users=d.user_id.nunique(), sessions=d.session_id.nunique()))
R = pd.DataFrame(rows)
R.to_csv("data/derived/screen_denominator.csv", index=False)
pd.set_option("display.width", 250)
pd.set_option("display.max_columns", None)
for act, g in R.groupby("act", sort=False):
    print(f"\n== {act}: 止め(rejected + interrupted)の率 %。rate_rej = rejected だけ")
    print(g.drop(columns="act").round(2).to_string(index=False))

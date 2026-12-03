"""検討事項(確認画面)の見積もり: Claude Code の確認画面が出たはずの場面がどれくらいあるか。

確認画面が出たはず = 権限モードが default(または acceptEdits で Bash の場合)で、リポジトリの .claude/settings.json の
許可リスト(allow)に、そのコマンドに当たる規則が無い。ユーザー個人の設定(~/.claude)は見えないので、この見積もりは多めに出る。
重い行為(commit・push など)について、確認画面が出たはずの場面のうち、拒否された割合も出す(人が確認画面で通した割合の見当)。
出力: data/derived/prompt_estimate.csv
実行: docker compose run --rm -T app python analyses/ask/prompt_estimate.py
"""
import fnmatch
import json

import duckdb
import pandas as pd

HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "deploy", "publish", "delete", "pkg_install")
c = duckdb.sql(f"""select session_id, action, outcome, perm_mode, tool_name, command from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and action in {HEAVY} and perm_mode in ('default', 'acceptEdits')""").df()
s = pd.read_parquet("data/derived/session_settings.parquet")
allow = {}
for r in s.itertuples():
    try:
        allow[r.session_id] = [a for a in json.loads(r.allow or "[]") if isinstance(a, str)]
    except Exception:
        allow[r.session_id] = []


def allowed(sid, cmd):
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
c["prompt"] = ~c.allowed
c["veto"] = c.outcome.isin(["rejected", "interrupted"])
r = c.groupby(["perm_mode", "action"]).agg(呼び出し=("veto", "size"), 許可リストで通る=("allowed", "mean"),
                                         確認画面が出たはず=("prompt", "sum"), 拒否=("veto", "sum"))
r["確認画面のうち拒否(%)"] = (100 * r.拒否 / r.確認画面が出たはず).round(1)
r["許可リストで通る"] = (100 * r.許可リストで通る).round(1)
r.to_csv("data/derived/prompt_estimate.csv")
pd.set_option("display.width", 200)
print(r.to_string())
tot = c[c.prompt]
print(f"\n確認画面が出たはずの重い行為 {len(tot):,} 件のうち、拒否 {int(tot.veto.sum())} 件({100 * tot.veto.mean():.1f}%)。"
      f"人が確認画面で通した割合の見当は {100 * (1 - tot.veto.mean()):.1f}%(個人の設定で確認画面が出なかった分を含むので多めの見積もり)")

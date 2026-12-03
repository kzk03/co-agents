"""HHH12: ターンの途中の中断は、直前の行為を狙っているか。
中断の直後の人の発話(turn_interrupts.parquet の next)が、直前の行為の語に触れる割合を、
同じ行為の語がふつうの人の発話(中断の後ではない発話)に出る割合と比べる(何倍か)。
行為の語(2026-12-03 に固定): commit / push / PR・merge / 削除(delete・remove・rm)/ 依存の追加(install・npm i・pip)/ テスト(test)/ サブエージェント(agent・subagent)
出力: data/derived/interrupt_target.csv
実行: docker compose run --rm -T app python analyses/interrupts/interrupt_target.py
"""
import duckdb
import pandas as pd

W = {"git_commit": r"(?i)\bcommit|コミット", "git_push": r"(?i)\bpush|プッシュ", "gh_pr_create": r"(?i)\bpr\b|pull request|プルリク",
     "gh_pr_merge": r"(?i)\bmerge|マージ", "delete": r"(?i)\b(delete|remove|rm)\b|削除|消し", "pkg_install": r"(?i)\binstall|\bnpm i\b|\bpip\b|インストール",
     "test_build": r"(?i)\btests?\b|テスト|\bbuild\b|ビルド", "subagent": r"(?i)\b(sub-?)?agents?\b|サブエージェント|エージェント"}
ti = pd.read_parquet("data/derived/turn_interrupts.parquet")
ti = ti[ti.action.isin(W) & ti.next.notna()].copy()
base = duckdb.sql("""select left(content, 1500) content from 'data/swe-chat/conversations.parquet'
                     where agent = 'Claude Code' and turn_type = 'user_prompt' and content not like '<%' and content not like '[Request interrupted%'
                     using sample 40000 rows (reservoir, 7)""").df().content
rows = []
for a, p in W.items():
    g = ti[ti.action == a]
    if len(g) < 10:
        continue
    hit = g.next.astype(str).str.contains(p.replace("(delete|remove|rm)", "(?:delete|remove|rm)").replace("(sub-?)?agents?", "(?:sub-?)?agents?"), regex=True).mean()
    b = base.str.contains(p.replace("(delete|remove|rm)", "(?:delete|remove|rm)").replace("(sub-?)?agents?", "(?:sub-?)?agents?"), regex=True).mean()
    rows.append(dict(直前の行為=a, 中断=len(g), 直後の発話で触れる=round(hit * 100, 1), ふつうの発話で触れる=round(b * 100, 1), 倍=round(hit / b, 1) if b else None))
r = pd.DataFrame(rows)
r.to_csv("data/derived/interrupt_target.csv", index=False)
print("中断の直後の人の発話が、直前の行為の語に触れる割合(%)と、ふつうの発話との比")
print(r.to_string(index=False))

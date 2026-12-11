"""MMM1 の確かめ: ask_rule_file.py を、頼まれたかの判定を requested_v2(analyses/ask/requested_v2.py)に替えて流すだけの写し。出力の csv 名も変える。
GGG2: 「人に判断を残す」規則(頼まれない限り push・commit するな / 前に聞け)が読み込まれていると、エージェントは頼まれていない push・commit を減らすか。
読み込まれた中身(attachment・system_injected)で、push(commit)の言及に、直接「don't/never/not ... unless asked・without asking・ask before」
などがかかるものを「人に残す規則あり」とする(lib/ban_detect.py の禁止の判定 + 「unless / ask / confirm / 許可」の語が同じ文にある)。
規則が読み込まれた後のセッションの残りで、頼まれていない(直前の人の発話にその行為の語が無い)push・commit の呼び出しが、
人の発話 1 回あたり何回あるかを、規則のないセッションと比べる。同じ人の中でも比べる。
出力: data/derived/ask_rule_file_v2.csv
実行: docker compose run --rm -T app python analyses/carry/ask_rule_file.py
"""
import re
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from ban_detect import banned  # noqa: E402

ASK = re.compile(r"(?i)unless|without (asking|explicit|permission|approval|being asked)|ask (me|the user|first|before)|explicit(ly)? (ask|request|approv)|confirm|permission|approval|許可|確認|聞いて|頼まれ|指示")
con = duckdb.connect()
ctx = con.sql("""select session_id, turn_number t, content from 'data/swe-chat/conversations.parquet'
                 where agent = 'Claude Code' and turn_type in ('attachment', 'system_injected') and regexp_matches(content, '(?i)git push|\\bpush\\b|git commit|\\bcommit\\b')""").df()
up = con.sql("""select session_id, count(*) n from 'data/swe-chat/conversations.parquet'
                where agent = 'Claude Code' and turn_type = 'user_prompt' and content not like '<%' group by 1""").df().set_index("session_id").n
c = con.sql("""select c.user_id, c.session_id, c.turn_number t, c.action, coalesce(r.requested_v2, c.requested) requested from 'data/derived/tool_calls_cond.parquet' c left join 'data/derived/requested_v2.parquet' r using (tool_call_id)
               where not c.is_entireio and c.action in ('git_push', 'git_commit')""").df()
sess = con.sql("""select distinct user_id, session_id from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
rows = []
for act, say in [("git_push", r"(?i)\b(git )?push(es|ing)?\b"), ("git_commit", r"(?i)\b(git )?commit(s|ting)?\b")]:
    sr = re.compile(say)
    V = r"(git )?" + ("push(es|ing)?" if act == "git_push" else "commit(s|ting)?")
    RX = re.compile(r"(?i)\b(never|don'?t|do not|not|no)\b[^.;\n]{0,25}\b" + V + r"\b[^.;\n]{0,60}\b(unless|until|without (asking|explicit|being asked|permission|approval|confirmation|user))"
                    + r"|\bask\b[^.;\n]{0,30}\bbefore\b[^.;\n]{0,15}\b" + V
                    + r"|\bonly\b[^.;\n]{0,15}\b" + V + r"\b[^.;\n]{0,30}\b(when|if)\b[^.;\n]{0,25}\b(asked|requested|told|instructed|explicitly)"
                    + r"|\b" + V + r"\b[^.;\n]{0,40}\b(requires?|needs?|only (with|after))\b[^.;\n]{0,25}\b(explicit|user|human)\b[^.;\n]{0,20}\b(approval|permission|request|confirmation)"
                    + r"|(プッシュ|push|コミット|commit)[^。\n]{0,20}(しないで|しない|禁止|前に(確認|聞))")

    def keep(t):
        return bool(RX.search(re.sub(r"\n(?![\n\-\*\d#])", " ", t.replace("\\n", "\n"))))

    k = ctx[ctx.content.map(keep)].groupby("session_id").t.min()
    cc = c[(c.action == act) & ~c.requested.fillna(False).astype(bool)]
    s = sess.copy()
    s["rule"] = s.session_id.isin(k.index)
    s["unreq"] = s.session_id.map(cc.groupby("session_id").size()).fillna(0)
    s["prompts"] = s.session_id.map(up).fillna(0)
    s = s[s.prompts >= 3]
    s["rate"] = s.unreq / s.prompts
    t = s.groupby("rule").agg(セッション=("rate", "size"), 人数=("user_id", "nunique"), 発話あたり=("rate", "mean"), ある割合=("unreq", lambda x: (x > 0).mean()))
    w = s.groupby(["user_id", "rule"]).rate.mean().unstack().dropna()
    d = w[True] - w[False]
    rng = np.random.default_rng(111)
    bs = [d.sample(len(d), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)] if len(d) >= 3 else [np.nan]
    rows.append(dict(行為=act, 規則のセッション=int(t.loc[True, "セッション"]) if True in t.index else 0,
                     規則あり_発話あたり=round(t.loc[True, "発話あたり"], 3) if True in t.index else np.nan, 規則なし_発話あたり=round(t.loc[False, "発話あたり"], 3),
                     規則あり_ある割合=round(t.loc[True, "ある割合"] * 100, 1) if True in t.index else np.nan, 規則なし_ある割合=round(t.loc[False, "ある割合"] * 100, 1),
                     両方ある人=len(d), 人の中の差=round(d.mean(), 3), 下限=round(np.nanpercentile(bs, 2.5), 3), 上限=round(np.nanpercentile(bs, 97.5), 3)))
    hit = ctx[ctx.content.map(keep)].content.drop_duplicates()
    ex = hit.sample(min(6, len(hit)), random_state=1)
    for x in ex:
        x = re.sub(r"\s+", " ", x.replace("\\n", " ")); m = RX.search(x)
        if m is None:
            continue
        print(f"  [{act}] 例:", x[max(0, m.start() - 90): m.end() + 60])
res = pd.DataFrame(rows)
res.to_csv("data/derived/ask_rule_file_v2.csv", index=False)
pd.set_option("display.width", 220)
print("「頼まれない限りするな・前に聞け」が読み込まれたセッションと、ないセッションの、頼まれていない呼び出し(発話 1 回あたり・ある割合 %)")
print(res.to_string(index=False))

# 確かめ: 人の許可を直接指す形だけ(unless … asked/requested/told、without … approval/permission/asking/confirmation、ask … before … push/commit)
print("\n確かめ(人の許可を直接指す形だけ、エージェント自身の作業リストは除く)")
for act in ["git_push", "git_commit"]:
    V = r"(git )?" + ("push(es|ing)?" if act == "git_push" else "commit(s|ting)?")
    SX = re.compile(r"(?i)\b(never|don'?t|do not|not|no)\b[^.;\n]{0,25}\b" + V + r"\b[^.;\n]{0,40}\b(unless (you are |i |the user |explicitly |specifically )*(asked|requested|told|instructed|approved)"
                    r"|without (the user'?s? |my |explicit |prior )*(approval|permission|asking|confirmation|consent))"
                    + r"|\bask\b[^.;\n]{0,30}\bbefore\b[^.;\n]{0,15}\b" + V)
    hit = ctx[ctx.content.map(lambda t: bool(SX.search(re.sub(r"\n(?![\n\-\*\d#])", " ", t.replace("\\n", "\n")))))]
    hit = hit[~hit.content.str.contains("activeForm")]  # 2026-12-03: エージェント自身の作業リスト(TodoWrite)を除き、人が書いた規則だけにする
    k = hit.groupby("session_id").t.min()
    cc = c[(c.action == act) & ~c.requested.fillna(False).astype(bool)]
    s = sess.copy()
    s["rule"] = s.session_id.isin(k.index)
    s["unreq"] = s.session_id.map(cc.groupby("session_id").size()).fillna(0)
    s["prompts"] = s.session_id.map(up).fillna(0)
    s = s[s.prompts >= 3]
    s["rate"] = s.unreq / s.prompts
    w = s.groupby(["user_id", "rule"]).rate.mean().unstack().dropna()
    d = w[True] - w[False] if len(w) else pd.Series(dtype=float)
    print(f"  {act}: 規則のセッション {int(s.rule.sum())}、発話あたり {s[s.rule].rate.mean():.3f} 対 {s[~s.rule].rate.mean():.3f}、同じ人の中({len(d)} 人){d.mean():+.3f}")
    for x in hit.content.drop_duplicates().sample(min(3, hit.content.nunique()), random_state=2):
        x = re.sub(r"\s+", " ", x.replace("\\n", " ")); m = SX.search(x)
        if m:
            print("     例:", x[max(0, m.start() - 40): m.end() + 30])
